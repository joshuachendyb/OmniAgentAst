"""
file_encoding — 文件编码检测公用函数
DRY: 从write_text_file/read_text_file/edit_text_file提取 — 小欧 2026-06-30
      新增 safe_read_lines — 小沈 2026-07-05
      2026-08-09 - 小欧 - 新增 read_file_with_encodings(合并 read_text_file/edit_text_file 两份 _try_read_file_with_encodings
      私有实现为公共版, 统一替换符阈值+mojibake检查); _looks_like_mojibake 迁入本模块
      2026-10-21 - 小欧 - read_file_with_encodings 增 max_bytes（读前闸门，防 OOM）：
                  不给=全量读（既有行为不变）；给了=只读前 N 字节，不整文件进内存 — 小欧-2026-10-21
      2026-11-14 - 小欧 - safe_read_lines 流式化重构(8100 grep 假死事故同类处置):
                  编码探测改头部64KB采样(原chardet全量read_bytes超大文件OOM), 逐行yield内存O(行),
                  G级log可查; 整文件统一 errors='replace' 容错流式读取(采样strict验证编码后,
                  中途个别非法字节不抛UnicodeDecodeError, 否则整个grep搜索失败) — 小欧-2026-11-14
2026-11-15 小欧 - safe_read_lines 改迭代器形态: 逐行 yield(内存 O(行))替代整表返回,
  供 grep 大文件流式扫描, G级文件不再整份进内存 — 小欧-2026-11-15
2026-12-06 00:33 小欧 - 编码判定收敛到 app/utils/text_encoding 单源: 采样边界回退完整 UTF-8 字符,
  单字节编码不得充当判定成功, 判定可疑经四元组上抛, 禁止静默返回乱码
"""

import asyncio
import os
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Tuple

from app.logger import logger
from app.tools.tool_constants import READ_INER_CJK_SAMPLE  # 小欧 2026-08-09: mojibake检测迁入公共
from app.utils.text_encoding import DEFAULT_SAMPLE_BYTES, TextEncodingVerdict, resolve_text_encoding


def safe_read_lines(file_path: Path) -> Optional[Tuple[Iterator[str], TextEncodingVerdict]]:
    """流式逐行读取, 编码判定走全局单源, 返回 (行迭代器, 判定结果)

    判定可疑(suspect=True)时仍按判定编码读取, 由调用方把可疑状态显性告知用户,
    不再静默返回乱码。整文件 errors='replace' 只兜底中途个别非法字节。
    """
    try:
        with file_path.open("rb") as fb:
            verdict = resolve_text_encoding(fb.read(DEFAULT_SAMPLE_BYTES))
    except OSError:
        return None

    def _stream() -> Iterator[str]:
        with file_path.open("r", encoding=verdict.encoding, errors="replace") as f:
            yield from f

    return _stream(), verdict


def get_file_encoding(file_path: str) -> Dict[str, Any]:
    """统一编码检测 — 返回 {"data": {"encoding", "confidence", "suspect"}} — 小欧 2026-06-30"""
    try:
        file_path = os.path.abspath(file_path)
        if not os.path.exists(file_path):
            return {"data": {"encoding": "utf-8", "confidence": 0.5, "suspect": True}}
        with open(file_path, "rb") as f:
            verdict = resolve_text_encoding(f.read(DEFAULT_SAMPLE_BYTES))
        return {"data": {
            "encoding": verdict.encoding,
            "confidence": verdict.confidence,
            "suspect": verdict.suspect,
        }}
    except OSError:
        logger.warning(f"[file_encoding] 文件访问失败: {file_path}")
        return {"data": {"encoding": "utf-8", "confidence": 0.5, "suspect": True}}


# ============================================================
# 统一编码回退读取 — 小欧 2026-08-09 (DRY 合并)
# 病根: read_text_file 与 edit_text_file 各有一份 _try_read_file_with_encodings,
#       行为不一致(edit对preferred也做替换符检查, read对preferred直接返回)。
# 合并为公共 read_file_with_encodings(取"增强"语义): 所有编码统一替换符阈值检查 + mojibake 检测,
# 调用契约扩展为四元组 (content, used_encoding, error, suspect), 调用方须同步解包 — 小欧-2026-12-06
# ============================================================

_REPLACEMENT_CHAR_MIN_COUNT = 3
_REPLACEMENT_CHAR_RATIO = 0.03


def _looks_like_mojibake(content: str, file_path: str = "") -> bool:
    """检测内容是否可能是编码错误造成的乱码 — 小欧 2026-06-30 (2026-08-09 迁入公共 file_encoding)
    GBK字节被误读为UTF-8时，内容中CJK字符极少、Latin-1补充字符极多
    北京老陈 2026-06-30: 文件路径或内容中无中文时不检测，避免误判法文/德文"""
    if not content or len(content) < 10:
        return False
    has_cjk = any('\u4e00' <= c <= '\u9fff' for c in file_path)
    has_cjk = has_cjk or any('\u4e00' <= c <= '\u9fff' for c in content[:READ_INER_CJK_SAMPLE])
    if not has_cjk:
        return False
    total = len(content)
    cjk = sum(1 for c in content if '\u4e00' <= c <= '\u9fff')
    latin1_supp = sum(1 for c in content if '\u0080' <= c <= '\u00ff')
    if cjk / total < 0.05 and latin1_supp / total > 0.30:
        return True
    return False


async def read_file_with_encodings(
    path: Path,
    preferred: Optional[str] = None,
    max_bytes: Optional[int] = None,
) -> Tuple[Optional[str], Optional[str], Optional[str], bool]:
    """统一编码检测 + 同步文件读取 (content, used_encoding, error, suspect) — 小欧 2026-08-09 — 小欧 2026-12-06 四元组返回可疑标记

    - 候选: preferred 指定→优先尝; 否则编码判定单源结果优先 + 常见中文编码
    - 每个编码统一做替换符阈值检测(>=3个且>3%) + mojibake 检测, 不达标回退下一编码
    - suspect=True 时调用方必须把"内容可能乱码"显性告知用户, 不得静默返回

    2026-10-21 小欧 - max_bytes: **读前闸门**（防 OOM）。不给 = 全量读；
    给了 = 只读前 max_bytes 字节, 尾部半个多字节字符用替换符兜底。
    """
    suspect = False
    try:
        if preferred:
            encodings_to_try = [preferred]
        else:
            auto = get_file_encoding(str(path))
            suspect = bool(auto.get("data", {}).get("suspect"))
            encodings_to_try = []
            if auto and auto.get("data", {}).get("encoding"):
                encodings_to_try.append(auto["data"]["encoding"])
        fallbacks = ["utf-8", "gbk", "gb2312", "utf-8-sig"]
        for enc in fallbacks:
            if enc not in encodings_to_try:
                encodings_to_try.append(enc)
        for enc in encodings_to_try:
            if enc is None:
                continue
            try:
                def _read(e=enc):
                    if max_bytes is None:
                        with open(path, 'r', encoding=e, errors='replace') as f:
                            return f.read()
                    with open(path, 'rb') as fb:
                        raw = fb.read(max_bytes)
                    return raw.decode(e, errors='replace')
                content = await asyncio.to_thread(_read)

                if '\ufffd' in content:
                    _repl_count = content.count('\ufffd')
                    if _repl_count >= _REPLACEMENT_CHAR_MIN_COUNT and _repl_count > len(content) * _REPLACEMENT_CHAR_RATIO:
                        content = None
                        continue
                if _looks_like_mojibake(content, str(path)):
                    continue
                return content, enc, None, suspect
            except Exception:
                continue
        return None, None, f"无法读取文件: {path},已尝试编码: {encodings_to_try}", suspect
    except Exception as e:
        return None, None, str(e), suspect
