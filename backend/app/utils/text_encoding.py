# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-05 小欧 - 新建: 全局唯一文本编码判定, 消除固定字节采样截断与单字节编码兜底造成的静默乱码
# 2026-12-06 00:03 小欧 - 尾部截断判据收紧为 unexpected end of data: 开头非法字节不得当截断回退, 否则空前缀被误判为 utf-8
"""text_encoding — 文本编码判定的唯一入口

纯逻辑模块: 输入字节, 输出 (encoding, confidence, suspect)。不做文件 IO, 不依赖 chardet。
所有工具与服务判定文本编码必须调用本模块, 禁止各自实现采样试探。
suspect=True 表示判定不可靠, 调用方必须把"内容可能乱码"显性告知用户, 不得静默返回。
"""

from typing import NamedTuple

DEFAULT_SAMPLE_BYTES = 64 * 1024  # 编码判定采样上限: 与文件大小无关, 边界回退由判定算法承担 — 小欧-2026-12-05


class TextEncodingVerdict(NamedTuple):
    """编码判定结果 — suspect=True 时调用方必须显性告警 — 小欧 2026-12-05"""
    encoding: str
    confidence: float
    suspect: bool


_UTF8_BOM = b"\xef\xbb\xbf"
_UTF16_LE_BOM = b"\xff\xfe"
_UTF16_BE_BOM = b"\xfe\xff"


def _trim_partial_utf8(data: bytes) -> bytes:
    """回退采样尾部的不完整 UTF-8 序列, 避免固定字节截断把多字节字符切成两半 — 小欧 2026-12-05"""
    try:
        data.decode("utf-8")
        return data
    except UnicodeDecodeError as exc:
        if exc.reason == "unexpected end of data" and len(data) - exc.start <= 3:
            return data[:exc.start]
        return data


def resolve_text_encoding(data: bytes) -> TextEncodingVerdict:
    """按字节判定文本编码 — 全系统唯一判据

    顺序: BOM → UTF-8(严格) → GBK/GB18030(CJK 计数确认) → latin-1(可疑兜底)。
    latin-1 能解码任意字节, 永远不能当作"判定成功", 故一律带 suspect=True 返回。
    — 小欧 2026-12-05
    """
    if not data:
        return TextEncodingVerdict("utf-8", 0.5, True)
    if data.startswith(_UTF8_BOM):
        return TextEncodingVerdict("utf-8-sig", 1.0, False)
    if data.startswith(_UTF16_LE_BOM):
        return TextEncodingVerdict("utf-16-le", 1.0, False)
    if data.startswith(_UTF16_BE_BOM):
        return TextEncodingVerdict("utf-16-be", 1.0, False)

    sample = _trim_partial_utf8(data)
    try:
        sample.decode("utf-8")
        return TextEncodingVerdict("utf-8", 0.95, False)
    except UnicodeDecodeError:
        pass

    for enc in ("gbk", "gb18030"):
        try:
            text = data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        latin1_supp = sum(1 for c in text if "\u0080" <= c <= "\u00ff")
        if cjk > 0 and cjk >= latin1_supp:
            return TextEncodingVerdict(enc, 0.85, False)
        break

    return TextEncodingVerdict("latin-1", 0.3, True)
