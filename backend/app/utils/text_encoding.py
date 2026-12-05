# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-05 小欧 - 新建: 全局唯一文本编码判定, 消除固定字节采样截断与单字节编码兜底造成的静默乱码
# 2026-12-06 00:03 小欧 - 尾部截断判据收紧为 unexpected end of data: 开头非法字节不得当截断回退, 否则空前缀被误判为 utf-8
# 2026-12-06 小欧 - 真机12场景实测暴露10处漏洞后重写判据: GBK边界/UTF16无BOM/UTF32BOM/混合编码/BOM误判/空文件误报; 新增文件入口多读4字节避免采样切断多字节字符
"""text_encoding — 文本编码判定的唯一入口

纯逻辑模块: 输入字节, 输出 (encoding, confidence, suspect)。不做文件 IO, 不依赖 chardet。
所有工具与服务判定文本编码必须调用本模块, 禁止各自实现采样试探。
suspect=True 表示判定不可靠, 调用方必须把"内容可能乱码"显性告知用户, 不得静默返回。
"""

from pathlib import Path
from typing import NamedTuple

DEFAULT_SAMPLE_BYTES = 64 * 1024  # 编码判定采样上限 — 小欧-2026-12-05


class TextEncodingVerdict(NamedTuple):
    """编码判定结果 — suspect=True 时调用方必须显性告警 — 小欧 2026-12-05"""
    encoding: str
    confidence: float
    suspect: bool


_UTF8_BOM = b"\xef\xbb\xbf"
_UTF32_LE_BOM = b"\xff\xfe\x00\x00"
_UTF32_BE_BOM = b"\x00\x00\xfe\xff"
_UTF16_LE_BOM = b"\xff\xfe"
_UTF16_BE_BOM = b"\xfe\xff"


def _trim_partial_utf8(data: bytes) -> bytes:
    """回退采样尾部不完整的 UTF-8 序列 — 小欧 2026-12-05 / 2026-12-06"""
    try:
        data.decode("utf-8")
        return data
    except UnicodeDecodeError as exc:
        if exc.reason == "unexpected end of data" and len(data) - exc.start <= 3:
            return data[:exc.start]
        return data


def _utf8_seq_count(data: bytes) -> int:
    """统计合法 UTF-8 多字节序列数, 用于混合编码判定 — 小欧 2026-12-06"""
    i, n = 0, 0
    while i < len(data):
        b = data[i]
        if b < 0x80:
            i += 1
        elif 0xC2 <= b <= 0xDF and i + 1 < len(data) and 0x80 <= data[i + 1] <= 0xBF:
            n += 1
            i += 2
        elif (0xE0 <= b <= 0xEF and i + 2 < len(data)
              and 0x80 <= data[i + 1] <= 0xBF and 0x80 <= data[i + 2] <= 0xBF):
            n += 1
            i += 3
        elif (0xF0 <= b <= 0xF4 and i + 3 < len(data)
              and all(0x80 <= data[i + j] <= 0xBF for j in (1, 2, 3))):
            n += 1
            i += 4
        else:
            i += 1
    return n


def _utf16_shape(body: bytes) -> bool:
    """按双字节高位的 NUL 分布确认 UTF-16 形态 — 小欧 2026-12-06
    仅用 NUL 判据: ASCII 字母 0x61-0x7A 落在 CJK 高位区会让该判据误判 ASCII 文本"""
    if len(body) < 4:
        return False
    odd = body[1::2]
    return sum(1 for b in odd if b == 0) / len(odd) > 0.8


def _gbk_lead_ratio(data: bytes) -> float:
    """非 ASCII 字节中 GBK 汉字首字节(0xB0-0xF7)占比, 用于区分 GBK 与 UTF-16LE — 小欧 2026-12-06"""
    non_ascii = [b for b in data if b >= 0x80]
    if not non_ascii:
        return 0.0
    return sum(1 for b in non_ascii if 0xB0 <= b <= 0xF7) / len(non_ascii)


def resolve_text_encoding(data: bytes) -> TextEncodingVerdict:
    """按字节判定文本编码 — 全系统唯一判据

    顺序: 空 → UTF32 BOM → UTF8 BOM → UTF16 BOM(需形态确认) → UTF8 严格 →
    UTF8 序列密度(混合编码) → UTF16 无 BOM 形态 → GBK/GB18030(CJK 计数) → latin-1(可疑)。
    — 小欧 2026-12-05 / 2026-12-06
    """
    if not data:
        return TextEncodingVerdict("utf-8", 0.5, False)

    if data.startswith(_UTF32_LE_BOM) or data.startswith(_UTF32_BE_BOM):
        return TextEncodingVerdict("utf-32", 1.0, False)
    if data.startswith(_UTF8_BOM):
        return TextEncodingVerdict("utf-8-sig", 1.0, False)
    if data.startswith(_UTF16_LE_BOM) and _utf16_shape(data[2:]):
        return TextEncodingVerdict("utf-16", 1.0, False)
    if data.startswith(_UTF16_BE_BOM) and _utf16_shape(data[2:]):
        return TextEncodingVerdict("utf-16", 1.0, False)

    sample = _trim_partial_utf8(data)
    try:
        sample.decode("utf-8")
        return TextEncodingVerdict("utf-8", 0.95, False)
    except UnicodeDecodeError:
        pass

    # 混合编码: UTF-8 主体夹少量非 UTF-8 片段时, 按 UTF-8 读只丢片段, 按 GBK 读会全篇乱码
    if _utf8_seq_count(sample) >= 2:
        return TextEncodingVerdict("utf-8", 0.8, False)

    # 无 BOM 的 UTF-16 不做猜测: 与 GBK/ASCII 在字节层不可靠区分, 误判代价远大于漏判

    for enc in ("gbk", "gb18030"):
        try:
            text = data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        latin1_supp = sum(1 for c in text if "\u0080" <= c <= "\u00ff")
        if cjk > 0 and cjk > latin1_supp and _gbk_lead_ratio(data) > 0.5:
            return TextEncodingVerdict(enc, 0.85, False)
        break

    return TextEncodingVerdict("latin-1", 0.3, True)


def detect_file_encoding(path: Path) -> TextEncodingVerdict:
    """文件判定入口: 多读4字节, 避免固定采样把 GBK 首字节切成半个 UTF-8 序列 — 小欧 2026-12-06"""
    with path.open("rb") as fh:
        return resolve_text_encoding(fh.read(DEFAULT_SAMPLE_BYTES + 8))
