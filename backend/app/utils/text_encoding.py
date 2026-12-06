# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-05 小欧 - 新建: 全局唯一文本编码判定, 消除固定字节采样截断与单字节编码兜底造成的静默乱码
# 2026-12-06 00:03 小欧 - 尾部截断判据收紧为 unexpected end of data: 开头非法字节不得当截断回退, 否则空前缀被误判为 utf-8
# 2026-12-06 小欧 - 真机12场景实测暴露10处漏洞后重写判据: GBK边界/UTF16无BOM/UTF32BOM/混合编码/BOM误判/空文件误报; 新增文件入口多读4字节避免采样切断多字节字符
# 2026-12-06 12:20 小欧 - 判据由"顺序 if + 依据补丁"重构为"签名层 + 候选评分层":
#   绝对序列计数(_utf8_seq_count>=2)会把整篇 GBK 判成 utf-8(316/316 实测), 改为
#   "每个候选编码实际解码后的文本可信度"排序: 控制符/替换符/私用区/多语种混杂/
#   西文重音符成对/CJK 孤立 各自扣分, 再叠加编码先验, 取最高分;
#   BOM 为确定性签名, 命中即定案(不再被启发式否决); 可疑(suspect)与有损(lossy)解耦,
#   判定不出高置信候选时才 suspect, 内容损坏由 lossy 单独表达; 新增 decode_bytes 单源解码入口。
# 2026-12-06 14:05 小欧 - 正常场景覆盖测试暴露的4处漏洞:
#   ① 纯 ASCII 捷径没排除 NUL, 无 BOM UTF-16LE 纯英文被判 utf-8, 读出满屏 \x00;
#   ② Big5 被 GB18030 解成"汉字+假名"仍得 0.99 分, 静默乱码(新增假名/注音/韩文混入扣分);
#   ③ BOM 只验"能解码"不验"内容可信", BOM+别编码追加的混编文件按声明解出乱码且不告警;
#   ④ 解码走采样裁剪, 真实文件尾部残缺字节被静默丢弃(不报 lossy), 改整块严格解码。
# 2026-12-06 小欧 - 修复合法日文 BOM 文件被误标可疑: _plausibility 的"汉字+假名/韩文混入"罚分
#   原先对 utf 家族也生效, 导致汉字+假名混排的日文(utf-8-sig/utf-16 带 BOM)plausibility=0、误报可疑;
#   该罚分只针对 legacy CJK 候选(gb18030/big5)的 Big5↔GBK 互读, 对已由 BOM 确认的 utf 内容不适用。
# 2026-12-06 小欧 - 修复 reason 重复堆叠"含N处无法解码字节": decode_bytes 整块解码的损坏量
#   与判定层已经写入的损坏文案重复; 判定层已标 lossy 时不再二次追加。
# 2026-12-06 15:04 小欧 - 加编码匹配关键点日志(只记异常/决策点, 正常路径不打): BOM不可信/BOM解码失败回落/
#   无候选可解码兜底/候选评分Top3+差值/最终判定; 文件入口(detect_file_encoding)与读取路径另补一行
#   "文件->结果", 使日志能按文件追查; 不逐候选打日志, 避免读文件/搜索时刷屏。
"""text_encoding — 文本编码判定的唯一入口

纯逻辑模块: 输入字节, 输出 TextEncodingVerdict。不做文件 IO, 不依赖 chardet。
所有工具与服务判定文本编码必须调用本模块, 禁止各自实现采样试探。

判据结构:
  1) 签名层: BOM 是确定性信号, 命中且能严格解码即定案;
  2) 候选层: utf-8 / gb18030 / big5 / cp1252 / latin-1, 有 NUL 位置证据时加入 UTF-16;
     候选允许"带替换符解码", 由替换符比例扣分(混合编码/局部损坏不再整文件判失败);
  3) 评分层: 解码后文本的可信度(控制符、替换符、私用区、多语种混杂、西文重音符成对、CJK 孤立)
     + 编码先验, 取最高分;
  4) 判定层: 最高分过低或与次高分过近 -> suspect=True 表示"判定不出", 调用方必须显性告警;
     内容有损由 lossy=True 表达, 与 suspect 解耦(判定正确但个别字节坏 ≠ 判定不可靠)。

不变量:
  I1 可疑/有损必须显性告警; I2 写入不猜编码(由调用方 fail-closed);
  I3 读取不损内容; I5 BOM 优先; I6 判定与解码单源(本模块)。
"""

from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from app.logger import logger  # 2026-12-06 小欧: 编码匹配关键点日志

DEFAULT_SAMPLE_BYTES = 64 * 1024  # 编码判定采样上限 — 小欧-2026-12-05
_SCORE_SAMPLE_CHARS = 8192        # 评分只看头部+尾部各 4K 字符, 控制大文件判定开销 — 小欧-2026-12-06


class TextEncodingVerdict(NamedTuple):
    """编码判定结果 — 小欧 2026-12-05 / 2026-12-06 增 reason/alternatives/bom/lossy

    suspect=True: 判定不可靠, 调用方必须显性告知"内容可能乱码"。
    lossy=True:   按 encoding 解码会产生替换符, 调用方必须显性告知"内容有损"。
    """
    encoding: str
    confidence: float
    suspect: bool
    reason: str = ""
    alternatives: Tuple[str, ...] = ()
    bom: bool = False
    lossy: bool = False


_UTF8_BOM = b"\xef\xbb\xbf"
_UTF32_LE_BOM = b"\xff\xfe\x00\x00"
_UTF32_BE_BOM = b"\x00\x00\xfe\xff"
_UTF16_LE_BOM = b"\xff\xfe"
_UTF16_BE_BOM = b"\xfe\xff"

# 候选编码与先验分: utf-8 结构约束最强(合法序列 = 强证据), 单字节编码是最后手段 — 小欧 2026-12-06
_CANDIDATE_ORDER = ("utf-8", "gb18030", "big5", "cp1252", "latin-1")
_PRIOR = {
    "utf-8": 0.10,
    "gb18030": 0.00,
    "big5": -0.10,
    "cp1252": -0.10,
    "latin-1": -0.28,
    "utf-16-le": 0.00,
    "utf-16-be": 0.00,
}
_FAMILY = {
    "utf-8": "utf", "utf-8-sig": "utf", "utf-16": "utf", "utf-16-le": "utf",
    "utf-16-be": "utf", "utf-32": "utf",
    "gb18030": "cjk", "gbk": "cjk", "gb2312": "cjk", "big5": "cjk",
    "cp1252": "latin", "latin-1": "latin",
}
_SCORE_FLOOR = 0.55   # 最高分低于此值: 没有任何候选像正常文本
_SCORE_MARGIN = 0.06  # 最高分与次高分差距小于此值: 候选不可区分


# ═══════════════════════════════════════════════════════════
# 解码: 采样尾部截断只回退"不完整序列", 其余损坏交给替换符计数
# ═══════════════════════════════════════════════════════════

def _trim_partial_tail(data: bytes, encoding: str) -> bytes:
    """回退采样尾部不完整的多字节序列 — 小欧 2026-12-05 / 2026-12-06

    只有错误位置落在末尾 4 字节内且原因是"数据不完整"才裁剪, 否则原样返回
    (开头/中段的非法字节属于真实损坏, 不得当成截断吞掉)。
    """
    for _ in range(3):
        try:
            data.decode(encoding)
            return data
        except LookupError:
            return data
        except UnicodeDecodeError as exc:
            if exc.start < len(data) - 4:
                return data
            if "end" not in exc.reason and "truncat" not in exc.reason:
                return data
            # 小欧 2026-12-06 - 仅"头字节+续字节齐全在尾部"判定为真截断才裁剪;
            # 孤立头字节(如 latin-1 高字节被误读作 utf-8 头)不构成截断, 不吞字节,
            # 必须走损坏上报(替换符/告警), 禁止静默丢弃 — 读不损坏(I3)红线
            if exc.start + 1 >= len(data):
                return data
            data = data[:exc.start]
    return data


def _decode_candidate(data: bytes, encoding: str) -> Tuple[Optional[str], int]:
    """候选解码: 返回 (文本, 替换符数量); 编码不可用时文本为 None — 小欧 2026-12-06"""
    body = _trim_partial_tail(data, encoding)
    try:
        return body.decode(encoding), 0
    except LookupError:
        return None, 0
    except UnicodeDecodeError:
        text = body.decode(encoding, errors="replace")
        return text, text.count("\ufffd")


def _decode_full(raw: bytes, encoding: str) -> Tuple[Optional[str], int]:
    """整块严格解码, 不回退尾部不完整序列 — 小欧 2026-12-06

    `_trim_partial_tail` 只用于"判定采样"避免把切断的多字节字符当成损坏;
    真正解码用户数据时不裁剪: 被裁掉的字节就是丢失内容, 必须计入替换符并
    由 lossy 显性上报(否则截断/混编文件会被静默吞掉尾部字节)。
    """
    try:
        return raw.decode(encoding), 0
    except LookupError:
        return None, 0
    except UnicodeDecodeError:
        text = raw.decode(encoding, errors="replace")
        return text, text.count("\ufffd")


def decode_bytes(raw: bytes) -> Tuple[str, TextEncodingVerdict]:
    """按判定结果解码字节 — 全局单源解码入口 — 小欧 2026-12-06

    解码产生替换符时把 lossy/suspect 置位, 调用方必须据此显性告警。
    """
    if not raw:
        return "", TextEncodingVerdict("utf-8", 0.9, False, "空内容")
    verdict = resolve_text_encoding(raw)
    text, damaged = _decode_full(raw, verdict.encoding)
    if text is None:
        text, damaged = _decode_full(raw, "latin-1")
    if damaged:
        # resolve_text_encoding 判定层已报告采样内的损坏并写入"含N处无法解码字节";
        # 此处是整块严格解码的损坏量。判定层已标 lossy 时不重复追加, 只覆盖
        # "尾部超出采样范围才坏"的场景 — 小欧 2026-12-06
        if verdict.lossy:
            verdict = verdict._replace(suspect=True, lossy=True)
        else:
            reason = "; ".join(p for p in (verdict.reason, f"含{damaged}处无法解码字节") if p)
            verdict = verdict._replace(suspect=True, lossy=True, reason=reason)
    return text, verdict


def decode_with_encoding(raw: bytes, encoding: str) -> Tuple[Optional[str], int]:
    """按指定编码解码 — 小欧 2026-12-06

    返回 (文本, 替换符数量); 编码名称不可用时文本为 None。
    供"用户显式指定编码"的读取路径使用, 与自动判定共用同一解码实现。
    """
    return _decode_full(raw, encoding)


# ═══════════════════════════════════════════════════════════
# 签名层: BOM
# ═══════════════════════════════════════════════════════════

def _signature_verdict(data: bytes) -> Optional[TextEncodingVerdict]:
    """BOM 签名定案 — 小欧 2026-12-06

    BOM 是确定性的编码声明, 优先于任何启发式; 但必须能严格解码(去掉尾部不完整序列),
    否则说明只是"恰好以 BOM 字节开头"的损坏/二进制数据, 交回候选评分层。
    """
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
        # 关键点: 有 BOM 但按声明解不动(只是恰好以 BOM 字节开头的损坏/二进制), 回落评分层
        logger.debug(f"[text_encoding] BOM签名 {enc} 但严格解码失败, 回落候选评分")
        return None
    # BOM 只定"编码", 不定"内容可信": 混编/错位文件(BOM + 别的编码追加)按声明能解出,
    # 但解出的文本是乱码, 必须显性标可疑而不是静默返回 — 小欧 2026-12-06
    if _plausibility(_text_features(text), enc) < 0.5:
        # 关键点: BOM 命中但内容不可信(混编/错位), 最终会标可疑
        logger.debug(f"[text_encoding] BOM签名命中 {enc}, 但内容不可信(疑似混编/错位), 标可疑")
        return TextEncodingVerdict(enc, 0.5, True,
                                   f"{enc.upper()} BOM 签名, 但解码内容不可信(疑似混编/错位)", (), True)
    return TextEncodingVerdict(enc, 1.0, False, f"{enc.upper()} BOM 签名", (), True)


# ═══════════════════════════════════════════════════════════
# 评分层: 解码文本可信度
# ═══════════════════════════════════════════════════════════

def _is_cjk(code: int) -> bool:
    return 0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF


def _rare_script(code: int) -> Optional[str]:
    """生僻/非西文语种区段: 正常文档不会随机混用 — 小欧 2026-12-06"""
    for lo, hi, name in _RARE_RANGES:
        if lo <= code <= hi:
            return name
    return None


def _mix_script(code: int) -> Optional[str]:
    """CJK 邻近语种(假名/注音/韩文): 中文字节被按另一 CJK 编码解读时的典型产物 — 小欧 2026-12-06"""
    for lo, hi, name in _MIX_RANGES:
        if lo <= code <= hi:
            return name
    return None


_MIX_RANGES = (
    (0x3040, 0x30FF, "kana"),
    (0x3100, 0x312F, "bopomofo"),
    (0xAC00, 0xD7AF, "hangul"),
)


_RARE_RANGES = (
    (0x0370, 0x03FF, "greek"),
    (0x0400, 0x052F, "cyrillic"),
    (0x0530, 0x058F, "armenian"),
    (0x0590, 0x05FF, "hebrew"),
    (0x0600, 0x06FF, "arabic"),
    (0x0700, 0x074F, "syriac"),
    (0x0780, 0x07BF, "thaana"),
    (0x0900, 0x097F, "devanagari"),
    (0x0980, 0x09FF, "bengali"),
    (0x0A00, 0x0A7F, "gurmukhi"),
    (0x0A80, 0x0AFF, "gujarati"),
    (0x0B00, 0x0B7F, "oriya"),
    (0x0B80, 0x0BFF, "tamil"),
    (0x0C00, 0x0C7F, "telugu"),
    (0x0C80, 0x0CFF, "kannada"),
    (0x0D00, 0x0D7F, "malayalam"),
    (0x0D80, 0x0DFF, "sinhala"),
    (0x0E00, 0x0E7F, "thai"),
    (0x0E80, 0x0EFF, "lao"),
    (0x0F00, 0x0FFF, "tibetan"),
    (0x1000, 0x109F, "myanmar"),
    (0x10A0, 0x10FF, "georgian"),
    (0x1200, 0x137F, "ethiopic"),
    (0x1780, 0x17FF, "khmer"),
)


def _text_features(text: str) -> Dict[str, Any]:
    """统计解码文本的可信度特征(比例) — 小欧 2026-12-06"""
    if len(text) > _SCORE_SAMPLE_CHARS:
        half = _SCORE_SAMPLE_CHARS // 2
        sample = text[:half] + text[-half:]
    else:
        sample = text
    n = len(sample)
    if n == 0:
        return {"n": 0, "ctrl": 0.0, "repl": 0.0, "repl_count": 0, "pua": 0.0,
                "cjk": 0.0, "isolated_cjk": 0.0, "rare": 0.0, "scripts": 0,
                "long_paired": 0.0, "nonascii_real": 0, "ascii": 0.0, "mix": 0.0}

    c0 = c1 = repl = pua = rare = mix = 0
    nonascii = 0
    long_paired = 0
    ascii_count = 0
    scripts = set()
    i = 0
    while i < n:
        code = ord(sample[i])
        if code < 0x80:
            if code < 0x20:
                if sample[i] not in "\t\n\r\f":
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
        if run >= 4:  # 连续 ≥4 个非 ASCII: 双字节编码(CJK/GBK) 的形态, 单字节西文不会这样
            long_paired += run
        for k in range(i, j):
            code = ord(sample[k])
            if code == 0xFFFD:
                repl += 1
            elif 0x80 <= code <= 0x9F:
                c1 += 1
            elif 0xE000 <= code <= 0xF8FF or 0xF0000 <= code <= 0x10FFFD:
                pua += 1
            else:
                name = _rare_script(code)
                if name:
                    rare += 1
                    scripts.add(name)
                else:
                    neighbor = _mix_script(code)
                    if neighbor:
                        mix += 1
                        scripts.add(neighbor)
        i = j

    cjk_flags = [_is_cjk(ord(ch)) for ch in sample]
    cjk = sum(cjk_flags)
    cjk_run = 0
    for idx, flag in enumerate(cjk_flags):
        if flag and ((idx > 0 and cjk_flags[idx - 1]) or (idx + 1 < n and cjk_flags[idx + 1])):
            cjk_run += 1

    return {
        "n": n,
        "ctrl": (c0 + c1) / n,
        "repl": repl / n,
        "repl_count": repl,
        "pua": pua / n,
        "cjk": cjk / n,
        "isolated_cjk": (1.0 - cjk_run / cjk) if cjk else 0.0,
        "rare": rare / n,
        "scripts": len(scripts),
        "mix": mix / n,
        "long_paired": (long_paired / nonascii) if nonascii else 0.0,
        "nonascii_real": nonascii - repl,
        "ascii": ascii_count / n,
    }


def _plausibility(feat: Dict[str, Any], encoding: str) -> float:
    """按候选编码所属语种族给解码文本打分(0..1) — 小欧 2026-12-06"""
    family = _FAMILY.get(encoding, "utf")
    q = 1.0
    q -= 14.0 * feat["ctrl"]   # 控制符: 正常文本几乎为 0
    q -= 5.0 * feat["pua"]     # 私用区: GBK↔UTF-8 互读的典型产物
    # 损坏比例以"非 ASCII 内容"为分母: 纯 ASCII 部分不可能损坏, 用总长作分母会掩盖
    # "中文注释全部损坏"这类局部但实质的损坏 — 小欧 2026-12-06
    damage_base = feat["nonascii_real"] + feat["repl_count"]
    if damage_base:
        q -= 6.0 * feat["repl_count"] / damage_base
    if feat["scripts"] >= 2:   # 多种生僻语种混杂 = 字节被按错误编码解读
        q -= 8.0 * feat["rare"]
    # 中文正文里混入假名/注音/韩文, 或混入希腊/西里尔等语种: CJK 双字节编码互读(Big5↔GBK)
    # 的典型形态。按比例扣分, 长文里偶引外文(比例极低)不受影响 — 小欧 2026-12-06
    if feat["cjk"] > 0.05 and (feat["rare"] or feat["mix"]):
        if family == "cjk":
            # legacy CJK 互读: 汉字被按另一 CJK 编码读出的假名/注音/韩文 + 生僻语种, 都是乱码信号
            q -= 10.0 * (feat["rare"] + feat["mix"])
        else:
            # utf 内容(无 BOM 时已由结构/评分确认): 假名/注音/韩文是合法文字(日文/韩文), 不得因此
            # 误判; 只有混入希腊/西里尔等生僻语种才是"BOM+别编码追加"的垃圾信号 — 修复合法日文
            # 带 BOM 被误标可疑(实测 plausibility=0) — 小欧 2026-12-06
            q -= 10.0 * feat["rare"]
    if family == "cjk":
        # 西文被按 CJK 读: 少量 CJK 且彼此孤立; 真中文 CJK 成串
        q -= 6.0 * feat["isolated_cjk"] * (1.0 - min(feat["cjk"] / 0.30, 1.0))
    elif family == "latin":
        # 单字节西文的重音符是孤立的; 长串连续非 ASCII = 双字节编码被按单字节读
        q -= 6.0 * feat["long_paired"]
        q -= 4.0 * feat["cjk"]
    return max(0.0, min(1.0, q))


def _utf16_candidates(data: bytes) -> List[str]:
    """无 BOM UTF-16 只在 NUL 位置给出确定性证据时才做候选 — 小欧 2026-12-06

    PowerShell 重定向写出的 UTF-16LE 无 BOM; 纯中文无 BOM 的 UTF-16 与 GBK 字节层
    不可靠区分, 不做猜测(避免误判代价)。
    """
    if b"\x00" not in data or len(data) < 4:
        return []
    body = data[:8192]
    pairs = len(body) // 2
    if pairs == 0:
        return []
    odd_nul = sum(1 for i in range(1, pairs * 2, 2) if body[i] == 0) / pairs
    even_nul = sum(1 for i in range(0, pairs * 2, 2) if body[i] == 0) / pairs
    found = []
    if odd_nul > 0.30 and even_nul < 0.10:
        found.append("utf-16-le")
    if even_nul > 0.30 and odd_nul < 0.10:
        found.append("utf-16-be")
    return found


def _score_candidates(data: bytes) -> List[Tuple[float, str, int, Dict[str, Any]]]:
    """候选编码逐个解码打分, 降序返回 (总分, 编码, 替换符数, 特征) — 小欧 2026-12-06"""
    # 无 BOM UTF-16 由 NUL 位置给出确定性证据(如 PowerShell > 重定向写 UTF-16LE 无 BOM);
    # 证据确定的候选优先于模糊候选(CJK 通用编码), 避免打平后靠顺序误判 — 小欧 2026-12-06
    names = list(_utf16_candidates(data)) + list(_CANDIDATE_ORDER)
    scored: List[Tuple[float, str, int, Dict[str, Any]]] = []
    for enc in names:
        text, damaged = _decode_candidate(data, enc)
        if text is None:
            continue
        feat = _text_features(text)
        score = _plausibility(feat, enc) + _PRIOR.get(enc, 0.0)
        scored.append((score, enc, damaged, feat))
    order = {enc: idx for idx, enc in enumerate(names)}
    scored.sort(key=lambda item: (-item[0], order.get(item[1], 99)))
    return scored


# ═══════════════════════════════════════════════════════════
# 判定入口
# ═══════════════════════════════════════════════════════════

def resolve_text_encoding(data: bytes) -> TextEncodingVerdict:
    """按字节判定文本编码 — 全系统唯一判据 — 小欧 2026-12-05 / 2026-12-06 重写为评分制"""
    if not data:
        return TextEncodingVerdict("utf-8", 0.9, False, "空文件")

    signed = _signature_verdict(data)
    if signed is not None:
        return signed

    if not data.strip(b"\x00"):
        return TextEncodingVerdict("utf-8", 0.5, True, "文件为全 NUL 字节, 疑似二进制")

    # 纯 ASCII: 所有候选结果一致, 直接定案(也避免短文本被评分噪声带偏)
    # 例外: 含 NUL 的"纯 ASCII"是 UTF-16/二进制形态, 必须交给候选评分(否则 UTF-16LE
    # 纯英文被当成 utf-8 读出满屏 \x00) — 小欧 2026-12-06
    if b"\x00" not in data and all(b < 0x80 for b in data):
        return TextEncodingVerdict("utf-8", 0.99, False, "纯 ASCII")

    scored = _score_candidates(data)
    if not scored:
        # 关键点: 所有候选(含 latin-1)都不可解码, 只能兜底并标可疑
        logger.debug(f"[text_encoding] 采样 {len(data)}B, 无候选可解码, 兜底 latin-1(suspect)")
        return TextEncodingVerdict("latin-1", 0.1, True, "没有任何候选编码可解码")

    best_score, best_enc, best_damaged, best_feat = scored[0]
    second = scored[1] if len(scored) > 1 else None
    gap = best_score - second[0] if second else best_score

    # 关键点: 候选评分排名与冠亚军差值(差值< MARGIN 即无法确定)
    top = ", ".join(f"{enc}={score:.2f}" for score, enc, _dmg, _f in scored[:3])
    logger.debug(f"[text_encoding] 采样 {len(data)}B, 候选评分 {top}, 差值 {gap:.2f}")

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

    alternatives = tuple(
        f"{enc}({score:.2f})" for score, enc, _dmg, _f in scored[1:4]
    )
    confidence = round(max(0.05, min(0.99, best_score)), 2)
    verdict = TextEncodingVerdict(
        encoding=best_enc,
        confidence=confidence,
        suspect=suspect,
        reason="; ".join(reasons),
        alternatives=alternatives,
        bom=False,
        lossy=bool(best_damaged),
    )
    # 关键点: 最终判定(编码/置信度/可疑/有损/原因), 排障时一条即够
    logger.debug(
        f"[text_encoding] 判定 {verdict.encoding} conf={verdict.confidence} "
        f"suspect={verdict.suspect} lossy={verdict.lossy} reason={verdict.reason or '无'}"
    )
    return verdict


def detect_file_encoding(path: Path) -> TextEncodingVerdict:
    """文件判定入口: 多读 8 字节, 避免固定采样把多字节字符切成半个序列 — 小欧 2026-12-06"""
    with Path(path).open("rb") as fh:
        verdict = resolve_text_encoding(fh.read(DEFAULT_SAMPLE_BYTES + 8))
    # 追查用: 把"文件路径 -> 判定结果"钉在一行, 否则上面的评分日志对不上是哪个文件
    logger.debug(
        f"[text_encoding] 文件 {path} -> {verdict.encoding} conf={verdict.confidence} "
        f"suspect={verdict.suspect} lossy={verdict.lossy}"
    )
    return verdict


__all__ = [
    "DEFAULT_SAMPLE_BYTES",
    "TextEncodingVerdict",
    "decode_bytes",
    "decode_with_encoding",
    "detect_file_encoding",
    "resolve_text_encoding",
]
