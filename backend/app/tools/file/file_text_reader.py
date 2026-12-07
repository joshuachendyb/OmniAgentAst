# -*- coding: utf-8 -*-
"""
file_text_reader — 文件文本读取公用函数(编码判定+解码+流式读+编码查询)

DRY: 从 write_text_file/read_text_file/edit_text_file 提取 — 小欧 2026-06-30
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
 2026-12-06 00:33 小欧 - 编码判定收敛到 app/utils/text_codec 单源: 采样边界回退完整 UTF-8 字符,
   单字节编码不得充当判定成功, 判定可疑经四元组上抛, 禁止静默返回乱码
 2026-12-06 00:52 小欧 - 判定改走 detect_encoding 文件入口; mojibake 检测删 has_cjk 前置; 替换符阈值放宽至20%
 2026-12-06 13:10 小欧 - 读取改为"判定一次 -> 严格解码一次": 删除按编码逐个试探+替换符阈值+mojibake
   三重补丁(病根: 试探顺序依赖, 同一文件不同入口结果不一致; 阈值把"判定正确但个别字节坏"整文件判失败);
   返回 ReadOutcome(内容/编码/错误/可疑/有损/原因), 可疑与有损分离; safe_read_lines 增 error 通道,
   供 grep 把"读不了的文件"显性列出而不是静默跳过; 解码统一走 text_encoding.decode_with_encoding 单源。
 2026-12-06 15:04 小欧 - 加一行读取日志(文件->编码/suspect/lossy): 判定模块本身没有路径,
   此路径日志与 text_encoding 的评分/判定日志配对, 供后续按文件追查判定结果。
"""

import asyncio
import os
from pathlib import Path
from typing import Any, Dict, Iterator, NamedTuple, Optional

from app.logger import logger
from app.utils.text_codec import (
    TextEncodingVerdict,
    decode_text_normalized,
    decode_with_encoding,
    detect_encoding,
)


class ReadOutcome(NamedTuple):
    """整文件读取结果 — 小欧 2026-12-06

    suspect: 编码判定不可靠, 调用方必须显性告知"内容可能乱码"。
    lossy:   解码产生了替换符(内容有损), 调用方必须显性告知。
    """
    content: Optional[str]
    encoding: Optional[str]
    error: Optional[str]
    suspect: bool
    lossy: bool = False
    reason: str = ""


class LinesOutcome(NamedTuple):
    """流式逐行读取结果 — 小欧 2026-12-06"""
    lines: Optional[Iterator[str]]
    verdict: Optional[TextEncodingVerdict]
    error: Optional[str] = None


def safe_read_lines(file_path: Path) -> LinesOutcome:
    """流式逐行读取, 编码判定走全局单源 — 小欧 2026-07-05 / 2026-12-06 增 error 通道

    error 非空表示文件读不了(权限/占用/编码不支持), 调用方必须显性列出, 不得静默跳过。
    判定可疑时仍按判定编码读取, 由调用方把可疑状态显性告知用户; 中途个别非法字节用替换符兜底。
    """
    try:
        verdict = detect_encoding(file_path)
    except OSError as exc:
        return LinesOutcome(None, None, f"{type(exc).__name__}: {exc}")

    # 立即打开以暴露权限/占用错误(文件对象的打开是惰性的, 放到生成器里会拖到首次迭代) — 小欧 2026-12-06
    try:
        handle = Path(file_path).open("r", encoding=verdict.encoding, errors="replace")
    except LookupError as exc:
        return LinesOutcome(None, verdict, f"编码不可用: {exc}")
    except OSError as exc:
        return LinesOutcome(None, verdict, f"{type(exc).__name__}: {exc}")

    def _stream() -> Iterator[str]:
        with handle:
            yield from handle

    return LinesOutcome(_stream(), verdict, None)


def get_file_encoding(file_path: str) -> Dict[str, Any]:
    """统一编码检测 — 返回 {"data": {"encoding","confidence","suspect","reason",...}} — 小欧 2026-06-30"""
    try:
        file_path = os.path.abspath(file_path)
        if not os.path.exists(file_path):
            return {"data": {"encoding": "utf-8", "confidence": 0.5, "suspect": True,
                             "reason": "文件不存在", "alternatives": [], "bom": False, "lossy": False}}
        verdict = detect_encoding(Path(file_path))
        return {"data": {
            "encoding": verdict.encoding,
            "confidence": verdict.confidence,
            "suspect": verdict.suspect,
            "reason": verdict.reason,
            "alternatives": list(verdict.alternatives),
            "bom": verdict.bom,
            "lossy": verdict.lossy,
        }}
    except OSError:
        logger.warning(f"[file_encoding] 文件访问失败: {file_path}")
        return {"data": {"encoding": "utf-8", "confidence": 0.5, "suspect": True,
                         "reason": "文件访问失败", "alternatives": [], "bom": False, "lossy": False}}


# ============================================================
# 统一编码读取 — 小欧 2026-08-09 (DRY 合并) / 2026-12-06 重写
# 病根(旧实现): 按候选编码逐个试探 + 替换符阈值 + mojibake 三重补丁,
#   同一文件在 read/edit/grep 走不同试探顺序会得到不同结果, 且"判定正确但个别字节坏"
#   会被整文件判失败。现改为: 判定一次 -> 按判定结果解码一次, 损坏如实上报 lossy。
# ============================================================

async def read_file_with_encodings(
    path: Path,
    preferred: Optional[str] = None,
    max_bytes: Optional[int] = None,
) -> ReadOutcome:
    """统一编码判定 + 读取 (content, encoding, error, suspect, lossy, reason) — 小欧 2026-08-09 / 2026-12-06

    - preferred 指定: 严格按用户编码解码(用户断言优先), 有替换符则 lossy 上报;
    - 未指定: 按全局单源判定结果解码, 判定可疑或内容有损均上报。
    """
    try:
        def _read_bytes() -> bytes:
            with open(path, "rb") as f:
                return f.read() if max_bytes is None else f.read(max_bytes)

        raw = await asyncio.to_thread(_read_bytes)
    except OSError as exc:
        return ReadOutcome(None, None, f"无法读取文件: {path}: {exc}", False)

    if preferred:
        text, damaged = decode_with_encoding(raw, preferred)
        if text is None:
            return ReadOutcome(None, None, f"不支持的编码: {preferred}", False)
        reason = f"按指定编码 {preferred} 解码" + (f"含{damaged}处无法解码字节" if damaged else "")
        return ReadOutcome(text, preferred, None, bool(damaged), bool(damaged), reason)

    text, verdict = decode_text_normalized(raw)
    # 追查用: 读取路径与 text_encoding 判定模块没有路径上下文, 在此补"文件 -> 结果"一行
    logger.debug(
        f"[file_encoding] 读取 {path} -> {verdict.encoding} "
        f"suspect={verdict.suspect} lossy={verdict.lossy}"
    )
    return ReadOutcome(text, verdict.encoding, None, verdict.suspect, verdict.lossy, verdict.reason)


__all__ = [
    "LinesOutcome",
    "ReadOutcome",
    "get_file_encoding",
    "read_file_with_encodings",
    "safe_read_lines",
]
