# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-05 小欧 - 新建: 全局唯一文本编码判定, 消除固定字节采样截断与单字节编码兜底造成的静默乱码
# 2026-12-06 小欧 - 多次迭代: 签名层+评分层、候选单源解码、BOM/UTF16/混合编码场景覆盖
# 2026-12-07 小欧 - 重写判定核心: 证据分层(字节确定性>损坏率>文本可信度>编码先验), 取消散落启发式罚分;
#   解码出口统一归一 LF 并剥离 BOM; BOM 相对偏移补偿; 无 BOM UTF-16 与 CJK 歧义标 suspect。
"""text_encoding — 文本编码判定的唯一入口

纯逻辑模块: 输入字节, 输出 TextEncodingVerdict。不做文件 IO, 不依赖 chardet。
所有工具与服务判定文本编码必须调用本模块, 禁止各自实现采样试探。

证据分层(从强到弱), 排序键不可颠倒:
  1) 字节确定性证据: BOM 签名、NUL 位置、高字节配对形态;
  2) 解码损坏率: 替换符占非 ASCII 内容的比例, 少的优先;
  3) 文本可信度: 控制符/私用区/生僻字/跨语种族混杂/西文按 CJK 读;
  4) 编码先验: 仅用于平局裁决, 不得压过前三层。

不变量:
  I1 可疑/有损必须显性告警; I2 写入不猜编码;
  I3 读取不损内容(严格解码 + 替换符计数); I4 内部文本唯一 LF 形态、无 BOM;
  I5 BOM 只定编码不定内容可信, 严格解码失败回落评分层且内容不可信标 suspect; I6 判定与解码单源。
"""
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from app.logger import logger

DEFAULT_SAMPLE_BYTES = 64 * 1024
_SCORE_SAMPLE_CHARS = 8192

_UTF8_BOM = b"\xef\xbb\xbf"
_UTF32_LE_BOM = b"\xff\xfe\x00\x00"
_UTF32_BE_BOM = b"\x00\x00\xfe\xff"
_UTF16_LE_BOM = b"\xff\xfe"
_UTF16_BE_BOM = b"\xfe\xff"
_BOM_OFFSET = {"utf-8-sig": 3}  # 该编码的解码错误偏移相对去 BOM 后的正文

_CANDIDATE_ORDER = ("utf-8", "gb18030", "big5", "cp1252", "latin-1")
_PRIOR = {"utf-8": 0.10, "gb18030": 0.0, "big5": -0.12, "cp1252": -0.10, "latin-1": -0.28}
_FAMILY = {
    "utf-8": "utf", "utf-8-sig": "utf", "utf-16": "utf", "utf-32": "utf",
    "utf-16-le": "utf", "utf-16-be": "utf",
    "gb18030": "cjk", "big5": "cjk", "gbk": "cjk", "gb2312": "cjk",
    "cp1252": "latin", "latin-1": "latin",
}
_SCORE_FLOOR = 0.55
_SCORE_MARGIN = 0.06
_AMBIG_GAP = 0.15  # 跨编码族分差小于此值视为不可区分, 必须 suspect

_MIX_RANGES = ((0x3040, 0x30FF, "kana"), (0x3100, 0x312F, "bopomofo"), (0xAC00, 0xD7AF, "hangul"))
_RARE_RANGES = (
    (0x0370, 0x03FF, "greek"), (0x0400, 0x052F, "cyrillic"), (0x0530, 0x058F, "armenian"),
    (0x0590, 0x05FF, "hebrew"), (0x0600, 0x06FF, "arabic"), (0x0700, 0x074F, "syriac"),
    (0x0780, 0x07BF, "thaana"), (0x0900, 0x097F, "devanagari"), (0x0980, 0x09FF, "bengali"),
    (0x0A00, 0x0A7F, "gurmukhi"), (0x0A80, 0x0AFF, "gujarati"), (0x0B00, 0x0B7F, "oriya"),
    (0x0B80, 0x0BFF, "tamil"), (0x0C00, 0x0C7F, "telugu"), (0x0C80, 0x0CFF, "kannada"),
    (0x0D00, 0x0D7F, "malayalam"), (0x0D80, 0x0DFF, "sinhala"), (0x0E00, 0x0E7F, "thai"),
    (0x0E80, 0x0EFF, "lao"), (0x0F00, 0x0FFF, "tibetan"), (0x1000, 0x109F, "myanmar"),
    (0x10A0, 0x10FF, "georgian"), (0x1200, 0x137F, "ethiopic"), (0x1780, 0x17FF, "khmer"),
)


class TextEncodingVerdict(NamedTuple):
    """编码判定结果。suspect=判定不可靠; lossy=解码产生了替换符。"""
    encoding: str
    confidence: float
    suspect: bool
    reason: str = ""
    alternatives: Tuple[str, ...] = ()
    bom: bool = False
    lossy: bool = False


def _is_cjk(code: int) -> bool:
    return 0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF


def _rare_script(code: int) -> Optional[str]:
    for lo, hi, name in _RARE_RANGES:
        if lo <= code <= hi:
            return name
    return None


def _mix_script(code: int) -> Optional[str]:
    for lo, hi, name in _MIX_RANGES:
        if lo <= code <= hi:
            return name
    return None


def _normalize_newlines(text: str) -> str:
    """内部文本唯一形态: LF, 无 BOM — 小欧 2026-12-07"""
    # 只剥一个 BOM: 正文合法开头的 U+FEFF(零宽不换行空格)不得误删 — 三堂会审 P2 整改
    return text.replace("\r\n", "\n").replace("\r", "\n").removeprefix("\ufeff")


def _trim_partial_tail(data: bytes, encoding: str) -> bytes:
    """只回退采样尾部的不完整多字节序列; 相对偏移编码需补偿 BOM 长度。"""
    bom_off = _BOM_OFFSET.get(encoding, 0)
    for _ in range(3):
        try:
            data.decode(encoding)
            return data
        except LookupError:
            return data
        except UnicodeDecodeError as exc:
            if exc.start < len(data) - bom_off - 4:
                return data
            if "end" not in exc.reason and "truncat" not in exc.reason:
                return data
            if exc.start + 1 >= len(data) - bom_off:
                return data
            data = data[:exc.start + bom_off]
    return data


def _decode_candidate(data: bytes, encoding: str) -> Tuple[Optional[str], int]:
    body = _trim_partial_tail(data, encoding)
    try:
        return body.decode(encoding), 0
    except LookupError:
        return None, 0
    except UnicodeDecodeError:
        text = body.decode(encoding, errors="replace")
        return text, text.count("\ufffd")


def _decode_full(raw: bytes, encoding: str) -> Tuple[Optional[str], int]:
    """整块严格解码, 不裁剪尾部; 损坏以替换符计数上报。"""
    try:
        return raw.decode(encoding), 0
    except LookupError:
        return None, 0
    except UnicodeDecodeError:
        text = raw.decode(encoding, errors="replace")
        return text, text.count("\ufffd")


def decode_bytes(raw: bytes) -> Tuple[str, TextEncodingVerdict]:
    """唯一内容解码入口: 判定 + 严格解码 + 归一 LF + 剥离 BOM。"""
    if not raw:
        return "", TextEncodingVerdict("utf-8", 0.9, False, "空内容")
    verdict = resolve_text_encoding(raw)
    text, damaged = _decode_full(raw, verdict.encoding)
    if text is None:
        text, damaged = _decode_full(raw, "latin-1")
    if damaged:
        extra = f"含{damaged}处无法解码字节"
        reason = verdict.reason if extra in verdict.reason else "; ".join(
            p for p in (verdict.reason, extra) if p)
        verdict = verdict._replace(suspect=True, lossy=True, reason=reason)
    return _normalize_newlines(text), verdict


def decode_with_encoding(raw: bytes, encoding: str,
                         normalize: bool = True) -> Tuple[Optional[str], int]:
    """按用户指定编码严格解码; 默认归一内部形态, 落盘对比场景可关。"""
    text, damaged = _decode_full(raw, encoding)
    if text is not None and normalize:
        text = _normalize_newlines(text)
    return text, damaged


def _text_features(text: str) -> Dict[str, Any]:
    if len(text) > _SCORE_SAMPLE_CHARS:
        half = _SCORE_SAMPLE_CHARS // 2
        sample = text[:half] + text[-half:]
    else:
        sample = text
    n = len(sample)
    empty = {"n": 0, "ctrl": 0.0, "repl": 0.0, "repl_count": 0, "pua": 0.0,
             "cjk": 0.0, "isolated_cjk": 0.0, "rare": 0.0, "scripts": 0,
             "long_paired": 0.0, "nonascii_real": 0, "ascii": 0.0, "mix": 0.0}
    if n == 0:
        return empty

    c0 = c1 = repl = pua = rare = mix = 0
    nonascii = long_paired = ascii_count = 0
    scripts = set()
    i = 0
    while i < n:
        code = ord(sample[i])
        if code < 0x80:
            if code < 0x20 and sample[i] not in "\t\n\r\f":
                c0 += 1
            elif code == 0x7F:
                c1 += 1
            else:
                ascii_count += 1
            i += 1
            continue
        j = i
        while j < n and ord(sample[j]) >= 0x80:
            j += 1
        run = j - i
        nonascii += run
        if run >= 4:
            long_paired += run
        for k in range(i, j):
            c = ord(sample[k])
            if c == 0xFFFD:
                repl += 1
            elif 0x80 <= c <= 0x9F:
                c1 += 1
            elif 0xE000 <= c <= 0xF8FF or 0xF0000 <= c <= 0x10FFFD:
                pua += 1
            else:
                name = _rare_script(c)
                if name:
                    rare += 1
                    scripts.add(name)
                else:
                    neighbor = _mix_script(c)
                    if neighbor:
                        mix += 1
                        scripts.add(neighbor)
        i = j

    cjk_flags = [_is_cjk(ord(ch)) for ch in sample]
    cjk = sum(cjk_flags)
    cjk_run = sum(1 for idx, flag in enumerate(cjk_flags)
                  if flag and ((idx > 0 and cjk_flags[idx - 1]) or (idx + 1 < n and cjk_flags[idx + 1])))
    return {
        "n": n, "ctrl": (c0 + c1) / n, "repl": repl / n, "repl_count": repl,
        "pua": pua / n, "cjk": cjk / n,
        "isolated_cjk": (1.0 - cjk_run / cjk) if cjk else 0.0,
        "rare": rare / n, "scripts": len(scripts), "mix": mix / n,
        "long_paired": (long_paired / nonascii) if nonascii else 0.0,
        "nonascii_real": nonascii - repl, "ascii": ascii_count / n,
    }


def _plausibility(feat: Dict[str, Any], encoding: str) -> float:
    """文本可信度: 只表达证据, 不含损坏率(损坏率由排序键统一处理)。"""
    family = _FAMILY.get(encoding, "utf")
    q = 1.0
    q -= 14.0 * feat["ctrl"]
    q -= 5.0 * feat["pua"]
    if feat["scripts"] >= 2:
        q -= 8.0 * feat["rare"]
    if feat["cjk"] > 0.05 and (feat["rare"] or feat["mix"]):
        if family == "cjk":
            q -= 10.0 * (feat["rare"] + feat["mix"])
        else:
            q -= 10.0 * feat["rare"]
    if family == "cjk":
        # 西文按 GBK 读的字节证据: 高字节后紧跟 ASCII。真中文高字节成对, 不罚。
        if feat.get("high_ascii_ratio", 0.0) > 0.30:
            q -= 6.0 * feat["isolated_cjk"] * (1.0 - min(feat["cjk"] / 0.30, 1.0))
    elif family == "latin":
        q -= 6.0 * feat["long_paired"]
        q -= 4.0 * feat["cjk"]
    return q


def _utf16_candidates(data: bytes) -> List[str]:
    """无 BOM UTF-16 只在足够长的样本 + NUL 位置证据下加入候选。"""
    if b"\x00" not in data or len(data) < 8:
        return []
    body = data[:8192]
    pairs = len(body) // 2
    if pairs < 4:
        return []
    odd = sum(1 for i in range(1, pairs * 2, 2) if body[i] == 0) / pairs
    even = sum(1 for i in range(0, pairs * 2, 2) if body[i] == 0) / pairs
    found = []
    if odd > 0.30 and even < 0.10:
        found.append("utf-16-le")
    if even > 0.30 and odd < 0.10:
        found.append("utf-16-be")
    return found


def _byte_evidence(data: bytes, encoding: str, feat: Dict[str, Any]) -> None:
    """字节层证据注入特征表: 高字节后紧跟 ASCII 的比例。"""
    if _FAMILY.get(encoding) != "cjk":
        return
    high = sum(1 for x in data if x >= 0x80)
    high_ascii = sum(1 for i in range(len(data) - 1) if data[i] >= 0x80 and data[i + 1] < 0x80)
    feat["high_ascii_ratio"] = (high_ascii / high) if high else 0.0


def _score_candidates(data: bytes) -> List[Tuple[float, str, int, Dict[str, Any]]]:
    names = list(_utf16_candidates(data)) + list(_CANDIDATE_ORDER)
    scored = []
    for enc in names:
        text, damaged = _decode_candidate(data, enc)
        if text is None:
            continue
        feat = _text_features(text)
        _byte_evidence(data, enc, feat)
        damage_base = feat["nonascii_real"] + feat["repl_count"]
        damage_ratio = feat["repl_count"] / damage_base if damage_base else 0.0
        # 损坏率与可信度同尺度相加, 先验只作平局裁决; 不钳制, 否则两个都归零时
        # 损坏量差异消失, "合法重音字符"会被全替换符的 utf-8 候选抢走 — 小欧 2026-12-07
        plaus = _plausibility(feat, enc) - 3.0 * damage_ratio
        scored.append((plaus + _PRIOR.get(enc, 0.0), enc, damaged, feat))
    order = {enc: idx for idx, enc in enumerate(names)}
    scored.sort(key=lambda item: (-item[0], order.get(item[1], 99)))
    return scored


def _signature_verdict(data: bytes) -> Optional[TextEncodingVerdict]:
    """BOM 签名定案; 严格解码失败时回落评分层, 内容不可信时返回 suspect 不静默通过。"""
    if data.startswith(_UTF32_LE_BOM) or data.startswith(_UTF32_BE_BOM):
        enc = "utf-32"
    elif data.startswith(_UTF8_BOM):
        enc = "utf-8-sig"
    elif data.startswith(_UTF16_LE_BOM) or data.startswith(_UTF16_BE_BOM):
        enc = "utf-16"
    else:
        return None
    body = _trim_partial_tail(data, enc)
    try:
        text = body.decode(enc)
    except (UnicodeDecodeError, LookupError):
        logger.debug(f"[text_encoding] BOM签名 {enc} 严格解码失败, 回落候选评分层")
        return None
    feat = _text_features(text)
    plaus = _plausibility(feat, enc)
    reason = ""
    # BOM 声明 utf 却解出纯假名/韩文(无汉字) -> 典型 BOM+异编码错位
    if _FAMILY.get(enc) == "utf" and feat["mix"] > 0.2 and feat["cjk"] < 0.02:
        plaus = 0.0
        reason = f"{enc.upper()} BOM 声明与内容不符: 假名/韩文无汉字"
    if plaus < 0.5:
        return TextEncodingVerdict(enc, 0.5, True,
                                   reason or f"{enc.upper()} BOM 签名但内容不可信", (), True)
    return TextEncodingVerdict(enc, 1.0, False, f"{enc.upper()} BOM 签名", (), True)


def resolve_text_encoding(data: bytes) -> TextEncodingVerdict:
    if not data:
        return TextEncodingVerdict("utf-8", 0.9, False, "空文件")

    signed = _signature_verdict(data)
    if signed is not None:
        return signed
    # BOM 字节在开头但声明解不动: 不是纯 ASCII 尾随(可能是 'ÿþ' 文本)时按损坏文件处理 — 小欧 2026-12-07
    bom_len = 3 if data.startswith(_UTF8_BOM) else (2 if data.startswith((_UTF16_LE_BOM, _UTF16_BE_BOM)) else 0)
    bom_broken = bom_len > 0 and any(b >= 0x80 for b in data[bom_len:])

    if not data.strip(b"\x00"):
        return TextEncodingVerdict("utf-8", 0.5, True, "文件为全 NUL 字节, 疑似二进制")

    if b"\x00" not in data and all(b < 0x80 for b in data):
        return TextEncodingVerdict("utf-8", 0.99, False, "纯 ASCII")

    scored = _score_candidates(data)
    if not scored:
        return TextEncodingVerdict("latin-1", 0.1, True, "没有任何候选编码可解码")

    best_score, best_enc, best_damaged, best_feat = scored[0]
    if bom_broken:
        best_enc, best_damaged = "utf-8", 1
    second = scored[1] if len(scored) > 1 else None
    gap = best_score - second[0] if second else best_score
    reasons: List[str] = []
    suspect = False
    if best_score < _SCORE_FLOOR:
        suspect = True
        reasons.append("没有可信的编码候选")
    if second is not None and gap < _SCORE_MARGIN:
        suspect = True
        reasons.append(f"候选 {best_enc}/{second[1]} 得分接近, 无法确定")
    if best_damaged:
        suspect = True
        reasons.append(f"含{best_damaged}处无法解码字节")
    # 双字节 CJK 与单字节西文分差过小 = 字节流本身不可区分, 不许挑一个静默通过;
    # utf 家族有 UTF-8 结构证据, 不适用此规则。
    if (second and gap < _AMBIG_GAP
            and _FAMILY.get(best_enc) == "cjk" and _FAMILY.get(second[1]) == "latin"):
        suspect = True
        reasons.append(f"跨编码族 {best_enc}/{second[1]} 不可区分")
    # 无 BOM UTF-16 与 CJK 双字节同形: 字节流本身无法区分, 一律可疑
    if len(data) % 2 == 0 and b"\x00" not in data and _FAMILY.get(best_enc) == "cjk":
        for uenc in ("utf-16-le", "utf-16-be"):
            try:
                utext = data.decode(uenc)
            except UnicodeDecodeError:
                continue
            ufeat = _text_features(utext)
            if ufeat["cjk"] > 0.4 and ufeat["repl_count"] == 0 and _plausibility(ufeat, uenc) > 0.8:
                suspect = True
                reasons.append("无BOM UTF-16 与 CJK 双字节编码不可区分")
                break

    alternatives = tuple(f"{enc}({score:.2f})" for score, enc, _dmg, _f in scored[1:4])
    confidence = round(max(0.05, min(0.99, best_score)), 2)
    logger.debug(f"[text_encoding] 判定 {best_enc} conf={confidence} suspect={suspect} "
                 f"gap={gap:.2f} alternatives={alternatives}")
    return TextEncodingVerdict(best_enc, confidence, suspect, "; ".join(reasons),
                               alternatives, False, bool(best_damaged))

def detect_file_encoding(path: Path) -> TextEncodingVerdict:
    with Path(path).open("rb") as fh:
        verdict = resolve_text_encoding(fh.read(DEFAULT_SAMPLE_BYTES + 8))
    logger.debug(f"[text_encoding] 文件 {path} -> {verdict.encoding} conf={verdict.confidence} "
                 f"suspect={verdict.suspect} lossy={verdict.lossy}")
    return verdict
__all__ = [
    "DEFAULT_SAMPLE_BYTES", "TextEncodingVerdict", "decode_bytes",
    "decode_with_encoding", "detect_file_encoding", "resolve_text_encoding",
]
