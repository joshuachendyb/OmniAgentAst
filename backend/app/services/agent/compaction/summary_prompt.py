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
# 2026-12-11 小欧 - 整改: %%TAIL%% 须独占一行; L2 子项可整体缺省, 且至多归属唯一 L1 段(结构判定) — 小欧-2026-12-11
# 2026-12-14 小欧 - 模板加载公开化改名: get_summary_spec→load_summary_template_spec, SummaryPromptSpec→SummaryTemplateSpec, _load→_load_template_spec_from_file, _fallback_spec→_builtin_template_spec (名副其实, 逻辑不变)
"""compaction.summary_prompt — 摘要模板 — 小欧 2026-08-16 / 小健 2026-08-17

职责(单一职责): 承载「摘要固定结构模板」的兜底常量与文件加载器。
                不包含任何压缩/裁剪业务逻辑。
模板强制输出 Markdown 结构七段, 保留精确文件路径/命令/
      错误串/标识符, 用简短 bullet 不用长段落, 不提及压缩过程本身。
2026-11-01 小欧: 六段→七段(段名/顺序/描述 北京老陈亲定)。
2026-12-11 小欧: 模板正文外置到 promptassets/(txt 行规则), 代码常量降级为兜底源;
  段清单唯一真源 = 模板正文(SUMMARY_TEMPLATE/txt), 运行时由 _L1_RE 解析, summary.py 不再持有副本 — 小欧-2026-12-11
"""
# 2026-12-11 小欧 - 整改: L1 行须顶格(防描述行伪标题误认)、段名字符集放宽(字母数字空格下划线连字符)、未闭合注释块判无效回退(防注释原文进模板) — 小欧-2026-12-11
# 2026-12-12 小欧 - 三项: _load stat+读+解析全程锁内(原子读防撕裂缓存键); 段名量词改 * 允许单字符段名; 头部注释按深度配对剥离(嵌套注释不再首个闭合截断) — 小欧-2026-12-12
# 2026-12-15 小欧 - load_summary_template_spec 增 scene 参("start"/"loop"): loop 场景读 loop 键与 loop 缺省文件名, start 行为不变(final 压缩接线)
# 2026-12-12 小欧 - 主常量恢复 start 专属并与 start.txt 逐字同步; loop 未接入本文件（此前误同步 loop 内容已撤回） — 小欧-2026-12-12
# 2026-12-12 小欧 - 配置准备就绪但运行时不接入 loop: 设置双键与打包双文件仅作准备, 本文件仍只按 start 键加载 start 模板 — 小欧-2026-12-12
# 2026-12-12 小欧 - 整改: 历史记录行移出 docstring 归位为文件头注释; 模板缺失告警改同一路径只报一次(防配置 stale 时每次压缩刷屏, 回退行为不变) — 小欧-2026-12-12
# 2026-12-12 小欧 - 缺省模板精简: SUMMARY_TEMPLATE 改同段名的精简兜底版(不照抄 txt, 全局规则并入五条原则、段说明只留字段), 金样改守段名全等+常量短于 txt — 小欧-2026-12-12
# 2026-12-12 小欧 - 诊断日志补齐: 解析失败警告带具体原因(标记处数/重名段名/非法段名/子项宿主段), 成功加载打 info(路径+段清单), 回退内建点明原因, 路径解析与缓存命中打 debug — 小欧-2026-12-12
# 2026-12-15 小欧 - 整改: 新增 loop 精简兜底常量(与 loop.txt 同段同序), _builtin_template_spec 按场景分派 start/loop, 禁 loop 回退串 start 模板 — 小欧-2026-12-15
# 2026-12-15 小欧 - 注释清理: 删除编辑历史与注释中的文档号/章节号/问题编号/会审标记, 保留全部技术事实与历史条目, 最新一条置于板块最下 — 小欧-2026-12-15
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Pattern, Tuple

from app.config import get_config, resolve_prompt_asset
from app.logger import logger

SUMMARY_TEMPLATE_FILENAME = "compaction_summary_template_start.txt"  # start(任务开始前跨任务交接)模板缺省文件名 — 小欧 2026-12-12
SUMMARY_TEMPLATE_FILENAME_LOOP = "compaction_summary_template_loop.txt"  # loop(final 时任务内收尾)模板缺省文件名, 与设置缺省与打包双文件同名 — 小欧 2026-12-15
SUMMARY_TAIL_MARKER = "%%TAIL%%"

# start 兜底常量(摘要生成原用途; 与 start.txt 同段名同顺序的精简版, 非逐字副本——txt 缺失/损坏时回退此版, 金样测试守段名与长度关系) — 小欧 2026-12-12
SUMMARY_TAIL_USER = "以下是需要整理成跨任务交接摘要的历史对话数据与[往次摘要]。请按 system 指定格式输出七段:首段台账划清任务边界,第二段详述最近任务,未决事项全部列入 Open Threads。"
SUMMARY_TEMPLATE = """你是跨任务历史整理助手。
根据**历史对话数据**与[往次摘要](如有,可能包含多个往期任务),产出供后续任务接手使用的交接摘要。

整理原则:
1. 按时间分任务边界,不同任务不混写;先 Earlier Tasks 台账,再详述最近任务。
2. 最近任务详述(第二段),余者只入台账;已结束任务只留目标+成果各一句。
3. 被推翻的结论删旧留新;未决事项写原任务+卡点+下一步(等用户的问题写原问句)。
4. 错误、命令、路径、数值保留原文。
5. 异段名往次摘要只取事实按本模板归位;同一事实只写一处,余处指向;无内容写 "(none)"。

铁规:严格按七段格式输出.
- Earlier Tasks: [最近任务之外的往期任务,每任务一行:标识(首句目标短语,勿编造编号)+目标+状态(已完成/已放弃/未决)+成果(放弃写原因,未决写已完成部分);未决指向 Open Threads]
- Most Recent Task:
  1. Goal and Status: [最近目标;状态三选一(已完成待确认/进行中被停/失败待续)+依据,判据=用户最后一句意图]
  2. Verified Outcomes: [有证据成果(测试通过/命令成功输出/用户确认):产出+验证方式+结论;无证据标注"未验证"]
  3. Stopped At: [停点:在做一步+已改未完文件/未完命令+最后错误原文;已完成写交付点]
  4. Continuity: [收尾三要素:结束归类(成功交付/失败/被取消/被取代/被停)+完成度(全部/部分/未实质开始)+后续可否推进及依据(只用历史内部信息);细节见前三项不展开]
- Open Threads:
  1. Remaining Work: [能推进未做的遗留:原任务+卡点+下一步;最近任务未完只在此展开,已结案不出现]
  2. Waiting on User: [等用户表态:保留原问句]
  3. Blocked: [缺外部条件无法推进:错误原文+阻塞点+等谁处理;限错误/资源/外部系统]
- Decisions and Preferences: [逐条一行以"决策:"/"偏好:"起头:仍有效的决策(注来源)/用户长期偏好与约束]
- Environment State: [现环境事实(工作区/分支/服务/数据),以最后确切状态为准,未确认标注依据来源]
- Relevant Files: [最近工作线相关文件:路径+状态(现行/已改/禁改及理由);存疑保留标"用途未定,勿删"]
- Do Not Repeat: [有失败证据的做法:一句话+原因+触发条件]"""

# loop 兜底常量(与 loop.txt 同段同序——loop 模板文件缺失/损坏时回退此版; 段名与 start 版分叉, 禁串用 start 常量) — 小欧 2026-12-15
SUMMARY_TAIL_USER_LOOP = "以下是本次新增的历史对话内容。请按 system 指定格式增量重写七段摘要(如有[往次摘要]须与之合并,未变化的段落原样承接,不得丢失其中信息;没有时直接按格式输出)。"
SUMMARY_TEMPLATE_LOOP = """你是专业的汇总分析助手。
根据**历史对话数据**与[往次摘要](如有)。

增量原则:
1. [往次摘要]与本次增量冲突时以增量为准,被推翻的结论直接删除或改写,不保留新旧两个版本;若往次摘要段名与本模板不同,只提取事实按本模板段落归位,不得沿用往次段名输出。
2. Next Actions 必须具体到可直接执行的动作(命令/文件/步骤),不得只写状态词。
3. 错误信息、命令、路径、数值保留原文,不得改写数字或意译错误。
4. 本轮没有进展的段落原样承接往次摘要,不得虚构新进展;已完成事项不得重复计入新进展。
5. 同一事实只在最合适的段落写全,其余段落用一句话指向该段,不得在多段重复抄写。
6. 任一段无内容写 "(none)"。

铁规:严格按照下面的格式顺序输出七段 Markdown 摘要.

- Goal: [本任务当前目标一到两句;目标变更时以最新为准]
- Plan and Decisions: [本任务计划与关键决策(影响后续步骤选择或难逆转的决策)、为什么]
- Key Facts: [只收任务内信息:约束、已证实事实与关键假设(假设标注未证)]
- Progress:
  1. Done: [累计已完成工作:往次摘要已有且仍成立的承接保留,本轮新增的并入,每项注明验证状态(证据指测试通过、命令成功输出或用户确认;无证据的标注"未验证")]
  2. Current Step: [正在执行的具体一步 + 已产生的中间产物是什么;不得只写状态词]
  3. Blocked: [阻塞点、失败命令原文;未知项只在会阻塞下一步时写此列,否则写 Key Facts]
- Next Actions: [按顺序列下一步可执行动作,每条一句话;全部完成待验收时写"等待用户验收"]
- Important Context: [只收任务外信息:环境现状(工作区、分支、服务状态)、待定依赖、未决问题]
- Relevant Files: [文件或目录路径:在本任务中的作用 + 状态(现行/已改动并注明是否已验证/勿动并注明理由)]"""

# 行首规则: L1 = "- <段名>:"; L2 = 两空格以上 + "[n] <子项>:" — 小欧 2026-12-11
_L1_RE = re.compile(r'^-\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*:', re.MULTILINE)  # 2026-12-12 小欧 - 量词改 * 允许单字符段名
_L2_RE = re.compile(r'^\s{2,}\[\d+\]\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*:', re.MULTILINE)
_L1_NAME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9 _-]*$')


@dataclass(frozen=True)
class SummaryTemplateSpec:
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


def _builtin_template_spec(*, loop: bool) -> SummaryTemplateSpec:
    # keyword-only scene 参: loop=True 回退 loop 内建常量, False 回退 start 内建常量(段清单由正文派生单一真源) — 小欧-2026-12-15
    _template, _tail = (SUMMARY_TEMPLATE_LOOP, SUMMARY_TAIL_USER_LOOP) if loop else (SUMMARY_TEMPLATE, SUMMARY_TAIL_USER)
    sections = tuple(m.group(1).strip() for m in _L1_RE.finditer(_template))
    return SummaryTemplateSpec(
        template=_template,
        tail_user=_tail,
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


def _parse_template(text: str, path: str) -> Optional[SummaryTemplateSpec]:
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
    return SummaryTemplateSpec(
        template=template,
        tail_user=tail_user,
        sections=sections,
        section_re=_build_section_re(sections),
    )


_CACHE_LOCK = threading.Lock()
_CACHE: dict = {}  # 路径 -> ((mtime_ns, size), spec): 按路径分槽(配置改指路径互不覆盖) — 小欧 2026-12-12
_WARNED_MISSING: set = set()  # 已报过缺失告警的路径(同一路径只报一次, 防配置 stale 时每次压缩刷屏) — 小欧 2026-12-12


def _load_template_spec_from_file(path: str, *, loop: bool) -> SummaryTemplateSpec:
    """按 (路径, mtime_ns, size) 缓存; 内容变更整体重建后原子替换 — 小欧 2026-12-11"""
    # 2026-12-12 小欧 - stat+读+解析+存全程锁内(原子读): 杜绝锁外 stat 与锁外 read 撕裂窗口(旧 key 配新内容); 缓存按路径字典分槽 — 小欧-2026-12-12
    with _CACHE_LOCK:
        try:
            st = Path(path).stat()
        except OSError:
            if path not in _WARNED_MISSING:
                _WARNED_MISSING.add(path)
                logger.warning(f"[summary_prompt] 模板文件缺失, 回退内建: {path}")
            return _builtin_template_spec(loop=loop)
        key = (st.st_mtime_ns, st.st_size)
        cached = _CACHE.get(path)
        if cached is not None and cached[0] == key:
            logger.debug(f"[summary_prompt] 模板缓存命中: {path}")
            return cached[1]
        try:
            text = Path(path).read_text(encoding="utf-8-sig")  # 严格 UTF-8, 不做 GBK 猜测
        except (OSError, UnicodeDecodeError) as e:
            logger.warning(f"[summary_prompt] 模板读取/解码失败, 回退内建: {path}: {e}")
            return _builtin_template_spec(loop=loop)
        spec = _parse_template(text, path)
        if spec is None:
            logger.warning(f"[summary_prompt] 模板校验未过, 已回退内建兜底模板(具体原因见上一条解析警告): {path}")
            return _builtin_template_spec(loop=loop)
        logger.info(f"[summary_prompt] 模板已从文件加载: {path} sections={list(spec.sections)}")
        _CACHE[path] = (key, spec)
        return spec


def load_summary_template_spec(*, loop: bool) -> SummaryTemplateSpec:
    """加载并校验压缩摘要模板(按 mtime 热更新, 校验失败回退同场景内建常量) — 小欧 2026-12-11; 2026-12-15 改 loop 必填关键字参(禁缺省防串模板)"""
    # 2026-12-15 小欧 - loop 只接受 bool: True 读 loop 键/loop 缺省名, False 读 start 键/start 缺省名(行为不变); 非布尔当场拒绝防静默串模板
    if not isinstance(loop, bool):
        raise ValueError(f"未知摘要模板场景: loop={loop!r}(只许 True/False)")
    _key = ("tuning.compaction.summary_template_filename_loop" if loop
            else "tuning.compaction.summary_template_filename_start")
    _default = SUMMARY_TEMPLATE_FILENAME_LOOP if loop else SUMMARY_TEMPLATE_FILENAME
    filename = None
    try:
        filename = get_config().get(_key)
    except Exception as e:  # 配置异常不得中断压缩主链
        logger.warning(f"[summary_prompt] 读取模板配置失败, 用默认文件名: {e}")
    path = resolve_prompt_asset(filename, _default)
    logger.debug(f"[summary_prompt] 模板路径解析: 配置值={filename!r} -> {path}")
    return _load_template_spec_from_file(path, loop=loop)
