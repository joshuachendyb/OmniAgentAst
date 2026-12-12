# -*- coding: utf-8 -*-
# 编辑历史:
#   2026-08-16 小欧 新增: 锚定摘要固定结构模板(借鉴 opencode SUMMARY_TEMPLATE)
#   2026-08-17 小健 对齐设计文档 14.9.4①: 模板六段固定结构, 供 C4 generate_anchored_summary/generate_chunked_summary 复用
# 2026-10-26 小沈 - 段名与顺序对齐 opencode: Critical Context→Important Details(改名), Progress 子项 Done→Completed, 删 Next Steps, 增 Summary(成功/失败情况); Goal/Key Decisions/Relevant Files 保留 — 小沈-2026-10-26
# 2026-10-27 小欧 - 文案统一: previousSummary 改为 [往次摘要], 与 summary.py 的 assistant 注入方式一致
# 2026-11-01 小欧 - 七段重构(北京老陈亲定段名与顺序): ①Goal→Previous Task Goal ②Key Decisions→Task Plan and Decisions
#   ③新增 Important Context 独立段 ④顺序定音: Previous Task Goal→Task Plan and Decisions→Important Details→Progress→Summary→Important Context→Relevant Files
#   (Context 处 Summary 收束与 Relevant Files 载体之间, Summary(收束过去)→Context(面向未来延续)→Files(延续所需载体) 续聊动线)
#   ⑤描述全英文重写(对齐 opencode 形态); 分工重切防两段串义: 决策理由("decisions and why")自 Details 挪入 Task Plan and Decisions,
#   "exact context needed to continue" 自 Details 挪入 Important Context; [往次摘要] 标签字面不译(summary.py 注入字面一致) — 小欧-2026-11-01
# 2026-11-01 小欧 - 头部指令段回退中文(北京老陈令): 角色句/铁规句保持原中文形态(10-07 实测100%命中载体, 仅六段→七段数量词联动),
#   各段字段描述维持英文定音不变; 末尾增量指令句同回退中文(与头部同属指令段, 不拆二态) — 小欧-2026-11-01
# 2026-12-11 小欧 - 外置: 模板正文迁至 promptassets/compaction_summary_template.txt, 本模块保留 SUMMARY_TEMPLATE 兜底常量;
#   新增 get_summary_spec() 行规则加载/校验/原子缓存(剥注释→%%TAIL%%切分→L1/L2解析→运行时正则), 校验失败回退内建 — 小欧-2026-12-11
# 2026-12-11 小欧 - 三堂会审整改: %%TAIL%% 须独占一行; L2 子项可整体缺省, 且至多归属唯一 L1 段(结构判定) — 小欧-2026-12-11
"""compaction.summary_prompt — C4 摘要模板 — 小欧 2026-08-16 / 小健 2026-08-17

职责(单一职责): 承载「锚定摘要固定结构模板」的兜底常量与文件加载器。
                不包含任何压缩/裁剪业务逻辑。
依据: [4] 14.9.4①(compaction.ts:43-78) —— 强制输出 Markdown 结构七段, 保留精确文件路径/命令/
      错误串/标识符, 用简短 bullet 不用长段落, 不提及压缩过程本身。
2026-11-01 小欧: 六段→七段(段名/顺序/描述 北京老陈亲定)。
2026-12-11 小欧: 模板正文外置到 promptassets/(txt 行规则), 代码常量降级为兜底源;
  段清单唯一真源 = 模板正文(SUMMARY_TEMPLATE/txt), 运行时由 _L1_RE 解析, summary.py 不再持有副本 — 小欧-2026-12-11
"""
# 2026-12-11 小欧 - 三堂会审整改: L1 行须顶格(防描述行伪标题误认)、段名字符集放宽(字母数字空格下划线连字符)、未闭合注释块判无效回退(防注释原文进模板) — 小欧-2026-12-11
# 2026-12-12 小欧 - 三项: _load stat+读+解析全程锁内(原子读防撕裂缓存键); 段名量词改 * 允许单字符段名; 头部注释按深度配对剥离(嵌套注释不再首个闭合截断) — 小欧-2026-12-12
# 2026-12-12 小欧 - 主常量恢复 start 专属并与 start.txt 逐字同步; loop 未接入本文件（此前误同步 loop 内容已撤回） — 小欧-2026-12-12
# 2026-12-12 小欧 - 配置准备就绪但运行时不接入 loop: 设置双键与打包双文件仅作准备, 本文件仍只按 start 键加载 start 模板 — 小欧-2026-12-12
# 2026-12-12 小欧 - 三堂会审整改: 历史记录行移出 docstring 归位为文件头注释; 模板缺失告警改同一路径只报一次(防配置 stale 时每次压缩刷屏, 回退行为不变) — 小欧-2026-12-12
# 2026-12-12 小欧 - 诊断日志补齐: 解析失败警告带具体原因(标记处数/重名段名/非法段名/子项宿主段), 成功加载打 info(路径+段清单), 回退内建点明原因, 路径解析与缓存命中打 debug — 小欧-2026-12-12
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Pattern, Tuple

from app.config import get_config, resolve_prompt_asset
from app.logger import logger

SUMMARY_TEMPLATE_FILENAME = "compaction_summary_template_start.txt"  # 本文件只管 start(任务开始前跨任务交接); loop 仅配置与打包就绪, 运行时未接入 — 小欧 2026-12-12
SUMMARY_TAIL_MARKER = "%%TAIL%%"

# start 兜底常量(锚定摘要原用途, 与 promptassets/compaction_summary_template_start.txt 正文逐字一致, 金样测试守同步) — 小欧 2026-12-12
SUMMARY_TAIL_USER = "以下是需要整理成跨任务交接摘要的历史对话数据与[往次摘要]。请按 system 指定格式输出七段:首段台账划清任务边界,第二段详述最近任务,未决事项全部列入 Open Threads。"
SUMMARY_TEMPLATE = """你是跨任务历史整理助手。
根据**历史对话数据**与[往次摘要](如有,可能包含多个往期任务),产出供后续任务接手使用的交接摘要。

整理原则:
1. 按时间识别任务边界,逐个往期任务单独交代,不得把不同任务的目标与进度混写;先写 Earlier Tasks 台账划清边界,再详述最近任务。
2. 最近的一个任务单独详述(见第二段四个部分),不得压缩成台账一行;其余往期任务只入 Earlier Tasks 台账。
3. 已结束的往期任务只留结论:目标一句话、成果一句话,不保留过程细节。
4. 同一事实被后续表述推翻时只保留最新结论,过期版本直接删除,不并列新旧版本。
5. 未决事项必须显式交接:原任务、卡在哪一步、下一步可执行动作,缺一不可(Waiting on User 类写明所等的用户问题本身,不编造动作)。
6. 错误信息、命令、路径、数值保留原文,不得改写。
7. 若输入含[往次摘要]且其段名与本模板不同,只提取其中事实按本模板段落归位,不得沿用往次段名输出。
8. 同一事实只在最合适的段落写全,其余段落用一句话指向该段,不得在多段重复抄写。

铁规:严格按照下面的格式顺序输出七段 Markdown 摘要.
- Earlier Tasks: [最近任务之外的往期任务逐个一行:任务标识(该任务首句目标的短语复述,不得编造编号) + 目标 + 状态(已完成/已放弃/未决) + 成果结论(已放弃的写放弃原因,未决的写已完成部分);未决任务同时指向 Open Threads；无则 "(none)"]
- Most Recent Task:
  1. Goal and Status: [最近任务目标一到两句;状态三选一并说明依据——已完成待确认(成果已交付、用户尚未验收)、进行中被停(未完成且无新指令)、失败待续(报错中断);判据以用户最后一句意图为准]
  2. Verified Outcomes: [只收有证据的成果:产出、验证方式、验证结论(证据指测试通过、命令成功输出或用户确认);只有自述完成无证据的,标注"未验证"并写明缺何种证据；无则 "(none)"]
  3. Stopped At: [最后停留点:正在做的一步、已改未完的文件或未执行完的命令、最后一条错误原文;任务已完整结束时写最终交付点一句；无则 "(none)"]
  4. Continuity: [最近任务的开放程度判断一句话(已完结/仍有未完部分、后续可继续推进)+ 一句依据,依据只限历史内部信息(任务是否被用户明确验收、是否留有未完成步骤),不得假定即将开始的任务内容;成果、文件与决策细节不在本部分展开,分别见 Verified Outcomes、Relevant Files、Decisions and Preferences；无最近任务时写 "(none)"]
- Open Threads:
  1. Remaining Work: [只收未决遗留(最近任务未完成的部分只在此展开,已结案任务不得出现):原任务(标识定义同 Earlier Tasks) + 卡点 + 下一步可执行动作；无则 "(none)"]
  2. Waiting on User: [只收等用户表态的问题:保留原问句;非用户因素的阻塞不放此列；无则 "(none)"]
  3. Blocked: [只收无法推进、缺外部条件的阻塞:错误原文 + 阻塞点 + 等谁处理;仅限错误、资源、外部系统三类非用户因素；无则 "(none)"]
- Decisions and Preferences: [逐条一行,每条以"决策:"或"偏好:"起头,不要混句:决策只收跨任务仍有效的(注明来源任务,只保留最新版本,被替代的直接删除不留演变史;仅属于某个已结案任务的删除);偏好只收用户长期偏好与约束；无则 "(none)"]
- Environment State: [当前环境事实(工作区、分支、服务运行状态、数据状态),以历史中最后出现的确切状态为准,无法确认现状的标注依据来源(哪条消息或命令输出);已变化的历史状态删除,与后续任务无关的环境细节删除；无则 "(none)"]
- Relevant Files: [与最近任务工作线相关的文件:路径 + 当前状态(现行/已改动/禁止改动并注明理由);拿不准是否有用的保留并标注"用途未定,勿删";已结案且确定不再相关的删除；无则 "(none)"]
- Do Not Repeat: [已被证实无效或被推翻的做法一句话 + 原因 + 触发条件(防后续任务在相同条件下重走弯路);不以即将开始的任务为筛选依据,收录所有有失败证据的做法；无则 "(none)"]"""

# 行首规则: L1 = "- <段名>:"; L2 = 两空格以上 + "[n] <子项>:" — 小欧 2026-12-11
_L1_RE = re.compile(r'^-\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*:', re.MULTILINE)  # 2026-12-12 小欧 - 量词改 * 允许单字符段名
_L2_RE = re.compile(r'^\s{2,}\[\d+\]\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*:', re.MULTILINE)
_L1_NAME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9 _-]*$')


@dataclass(frozen=True)
class SummaryPromptSpec:
    """一次加载的模板快照(正文/尾句/段清单/段正则 同一对象原子替换) — 小欧 2026-12-11"""
    template: str
    tail_user: str
    sections: Tuple[str, ...]
    section_re: Pattern[str]


def _build_section_re(sections: Tuple[str, ...]) -> Pattern[str]:
    """按解析出的段清单运行时构建段标记正则(容忍 ##/段名:/**段名:**) — 小欧 2026-12-11"""
    return re.compile(
        r'(?:^|\n)\s*'
        r'(?:#{1,6}\s+|-\s+)?'
        r'\**\s*'
        r'(' + '|'.join(re.escape(s) for s in sections) + r')'
        r'\s*\**\s*'
        r'(?=[:]|\n|$)',
        re.IGNORECASE,
    )


def _fallback_spec() -> SummaryPromptSpec:
    # 段清单由模板正文派生(单一真源), 不另维护手抄常量 — 小欧-2026-12-11
    sections = tuple(m.group(1).strip() for m in _L1_RE.finditer(SUMMARY_TEMPLATE))
    return SummaryPromptSpec(
        template=SUMMARY_TEMPLATE,
        tail_user=SUMMARY_TAIL_USER,
        sections=sections,
        section_re=_build_section_re(sections),
    )


def _strip_leading_comment(text: str) -> str:
    """丢弃文件最前的 <!-- --> 注释块(可跨行)及其后空行 — 小欧 2026-12-11"""
    s = text.lstrip("\ufeff \t\r\n")
    while s.startswith("<!--"):  # 2026-12-12 小欧 - 深度计数剥离: 嵌套注释按配对结束, 不再在首个 --> 截断
        depth = 0
        i = 0
        closed = False
        while i < len(s):
            if s.startswith("<!--", i):
                depth += 1
                i += 4
            elif s.startswith("-->", i):
                depth -= 1
                i += 3
                if depth == 0:
                    closed = True
                    break
            else:
                i += 1
        if not closed:
            return ""   # 未闭合注释块判无效: 调用方回退内建, 防注释原文混入模板
        s = s[i:].lstrip()
    return s


def _parse_template(text: str, path: str) -> Optional[SummaryPromptSpec]:
    """按 txt 行规则解析模板; 任一结构校验失败返回 None(调用方回退内建) — 小欧 2026-12-11"""
    body = _strip_leading_comment(text.replace("\r\n", "\n").replace("\r", "\n"))
    if not body.strip():
        logger.warning(f"[summary_prompt] 模板正文为空, 回退内建: {path}")
        return None
    lines = body.split("\n")
    marker_rows = [i for i, ln in enumerate(lines) if ln.strip() == SUMMARY_TAIL_MARKER]
    if len(marker_rows) != 1:
        logger.warning(f"[summary_prompt] {SUMMARY_TAIL_MARKER} 应恰有1处独占行, 实际{len(marker_rows)}处(0=缺失或未独占行, >1=重复), 回退内建: {path}")
        return None
    cut = marker_rows[0]
    template = "\n".join(lines[:cut]).strip()
    tail_user = "\n".join(lines[cut + 1:]).strip()
    if not template:
        logger.warning(f"[summary_prompt] 模板正文为空, 回退内建: {path}")
        return None
    if not tail_user:
        logger.warning(f"[summary_prompt] 收尾指令为空, 回退内建: {path}")
        return None
    l1 = list(_L1_RE.finditer(template))
    sections = tuple(m.group(1).strip() for m in l1)
    if not sections:
        logger.warning(f"[summary_prompt] 模板无 L1 段名行, 回退内建: {path}")
        return None
    if len({s.lower() for s in sections}) != len(sections):
        logger.warning(f"[summary_prompt] 模板段名重复: {sorted({s.lower() for s in sections if [x.lower() for x in sections].count(s.lower()) > 1})}, 回退内建: {path}")
        return None
    bad_names = [s for s in sections if not _L1_NAME_RE.match(s)]
    if bad_names:
        logger.warning(f"[summary_prompt] 模板段名非法(仅限字母/数字/空格/下划线/连字符且须字母开头): {bad_names}, 回退内建: {path}")
        return None
    l2 = list(_L2_RE.finditer(template))
    l2_names = [m.group(1).strip() for m in l2]
    if len({s.lower() for s in l2_names}) != len(l2_names):
        logger.warning(f"[summary_prompt] 模板 L2 子项重复: {sorted({s.lower() for s in l2_names if [x.lower() for x in l2_names].count(s.lower()) > 1})}, 回退内建: {path}")
        return None
    owners = set()
    for m in l2:
        prior = [x.start() for x in l1 if x.start() < m.start()]
        if not prior:
            logger.warning(f"[summary_prompt] 模板 L2 子项未挂在 L1 下, 回退内建: {path}")
            return None
        owners.add(max(prior))
    if len(owners) > 1:
        logger.warning(f"[summary_prompt] 模板 L2 子项分散在 {len(owners)} 个段下(只许挂一个段), 宿主段: {[sections[[m.start() for m in l1].index(o)] for o in sorted(owners)]}, 回退内建: {path}")
        return None
    return SummaryPromptSpec(
        template=template,
        tail_user=tail_user,
        sections=sections,
        section_re=_build_section_re(sections),
    )


_CACHE_LOCK = threading.Lock()
_CACHE: dict = {}  # 路径 -> ((mtime_ns, size), spec): 按路径分槽(配置改指路径互不覆盖) — 小欧 2026-12-12
_WARNED_MISSING: set = set()  # 已报过缺失告警的路径(同一路径只报一次, 防配置 stale 时每次压缩刷屏) — 小欧 2026-12-12


def _load(path: str) -> SummaryPromptSpec:
    """按 (路径, mtime_ns, size) 缓存; 内容变更整体重建后原子替换 — 小欧 2026-12-11"""
    # 2026-12-12 小欧 - stat+读+解析+存全程锁内(原子读): 杜绝锁外 stat 与锁外 read 撕裂窗口(旧 key 配新内容); 缓存按路径字典分槽 — 小欧-2026-12-12
    with _CACHE_LOCK:
        try:
            st = Path(path).stat()
        except OSError:
            if path not in _WARNED_MISSING:
                _WARNED_MISSING.add(path)
                logger.warning(f"[summary_prompt] 模板文件缺失, 回退内建: {path}")
            return _fallback_spec()
        key = (st.st_mtime_ns, st.st_size)
        cached = _CACHE.get(path)
        if cached is not None and cached[0] == key:
            logger.debug(f"[summary_prompt] 模板缓存命中: {path}")
            return cached[1]
        try:
            text = Path(path).read_text(encoding="utf-8-sig")  # 严格 UTF-8, 不做 GBK 猜测
        except (OSError, UnicodeDecodeError) as e:
            logger.warning(f"[summary_prompt] 模板读取/解码失败, 回退内建: {path}: {e}")
            return _fallback_spec()
        spec = _parse_template(text, path)
        if spec is None:
            logger.warning(f"[summary_prompt] 模板校验未过, 已回退内建兜底模板(具体原因见上一条解析警告): {path}")
            return _fallback_spec()
        logger.info(f"[summary_prompt] 模板已从文件加载: {path} sections={list(spec.sections)}")
        _CACHE[path] = (key, spec)
        return spec


def get_summary_spec() -> SummaryPromptSpec:
    """加载并校验压缩摘要模板(按 mtime 热更新, 校验失败回退内建常量) — 小欧 2026-12-11"""
    # 2026-12-12 小欧 - 只读 start 配置键(设置已备 loop 键但运行时未接入, 不得在此引用 loop 模板) — 小欧-2026-12-12
    filename = None
    try:
        filename = get_config().get("tuning.compaction.summary_template_filename_start")
    except Exception as e:  # 配置异常不得中断压缩主链
        logger.warning(f"[summary_prompt] 读取模板配置失败, 用默认文件名: {e}")
    path = resolve_prompt_asset(filename, SUMMARY_TEMPLATE_FILENAME)
    logger.debug(f"[summary_prompt] 模板路径解析: 配置值={filename!r} -> {path}")
    return _load(path)
