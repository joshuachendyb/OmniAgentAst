# -*- coding: utf-8 -*-
# 2026-12-11 小欧 - 文件迁入 promptassets/ 固定目录: _resolve_path 优先新解析点, 根目录旧位置仅作迁移回退并告警 — 小欧-2026-12-11
# 2026-12-11 小欧 - 三堂会审整改: 删除根目录旧位置回退链(迁移结束), 文件只认 promptassets/, 缺失仍 fail-closed 空清单 — 小欧-2026-12-11
# 2026-12-12 小欧 - 解码防御: 四处读取改 utf-8-sig 且捕获 UnicodeError(BOM 不再静默空清单, GBK 不再击穿注册期) — 小欧-2026-12-12
# 2026-12-12 小欧 - deny 侧收口: 基线不可读/解码失败/无 frontmatter 时 allow 仍空但保留硬编码最小禁令, 分类/具名禁令不再同步清空(fail-open) — 小欧-2026-12-12
# 2026-12-12 小欧 - 配置键随设置页归组迁移: tuning.subagent.baseline_filename → tool_subagent_baseline_filename(系统组工具小节), 旧键废弃 — 小欧-2026-12-12
"""subagent_baseline — 读取子智能体边界文件 SubagentTools.md（YAML frontmatter），按子智能体 类型解析工具边界 — 小欧 2026-11-29

定位: 代码根 `promptassets/`(固定目录) — 小欧 2026-12-11
模式照 project_context.py（get_code_root 定位 + 大小写不敏感）；解析用 yaml.safe_load 读 frontmatter，稳定可靠。
frontmatter 结构：defaults(共享禁止清单) + types(每类型 allow_tools)。代码内仅保留最小禁令兜底名单。
文件正常时三份清单全来自文件；不可读/解码失败/无 frontmatter 时 allow 返回空清单(fail-closed)，deny 保留硬编码最小禁令(防 fail-open) — 小欧 2026-12-12
"""
from typing import Dict, Set, Tuple

import yaml

from app.config import get_config, resolve_prompt_asset
from app.logger import logger
from app.tools.agent.subagent_config import BUILTIN_AGENT_IDS
from app.tools.tool_types import ToolCategory

BASELINE_FILE = "SubagentTools.md"

# 硬编码最小禁令: 与 promptassets/SubagentTools.md defaults 同步, 仅基线不可读/不可解码/无 frontmatter 时启用 — 小欧 2026-12-12
_MINIMAL_DENY_CATEGORIES = frozenset({
    ToolCategory.AGENT, ToolCategory.SYSTEM, ToolCategory.MEDIA,
    ToolCategory.WIN_REGISTRY, ToolCategory.DESKTOP, ToolCategory.TIMER,
})
_MINIMAL_DENY_TOOLS = frozenset({"question", "schedule", "subagent"})


def _resolve_path() -> str:
    """promptassets/(固定目录)内定位边界文件; 缺失由 load_baseline 按空清单 fail-closed — 小欧 2026-11-29 / 2026-12-11"""
    try:
        filename = get_config().get("tool_subagent_baseline_filename")  # 2026-12-12 小欧 - 设置项迁入系统组工具小节改名, 旧键 tuning.subagent.baseline_filename 废弃 — 小欧-2026-12-12
    except Exception as e:  # 配置异常不得改变授权口径, 回退默认文件名
        logger.warning(f"[subagent_baseline] 读取 tool_subagent_baseline_filename 配置失败, 用默认文件名: {e}")
        filename = None
    return resolve_prompt_asset(filename, BASELINE_FILE)


def _parse_frontmatter(text: str) -> dict:
    """解析首行 --- 到下一个 --- 之间的 YAML frontmatter — 小欧 2026-11-29"""
    text = text.lstrip("\ufeff")  # 2026-12-12 小欧 - 双保险: 直读路径之外的 BOM 文本在此剥离, 不得静默空清单
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    try:
        meta = yaml.safe_load(text[3:end]) or {}
    except Exception as e:
        logger.warning(f"[subagent_baseline] frontmatter YAML 解析失败: {e}")
        return {}
    return meta if isinstance(meta, dict) else {}


def _as_str_set(value) -> Set[str]:
    """字段 → 字符串集合（兼容 list/str）— 小欧 2026-11-29"""
    if isinstance(value, (list, tuple, set)):
        return {str(v) for v in value}
    if isinstance(value, str):
        return {s.strip() for s in value.split(",") if s.strip()}
    return set()


# load_baseline 返回：(deny_categories, deny_tools, allow_map[agent_id] -> Set[str])
Baseline = Tuple[Set[ToolCategory], Set[str], Dict[str, Set[str]]]


def _minimal_deny_baseline() -> Baseline:
    """基线加载失败时兜底: allow 全空(fail-closed), deny 保留最小禁令防 fail-open; 返回新集合防调用方污染常量 — 小欧 2026-12-12"""
    return (set(_MINIMAL_DENY_CATEGORIES), set(_MINIMAL_DENY_TOOLS), {})


def load_baseline() -> Baseline:
    """返回 (deny_categories, deny_tools, allow_map) — 正常时全部来自文件; 失败时 allow 空 + 最小 deny 兜底 — 小欧 2026-11-29 / 2026-12-12"""
    try:
        path = _resolve_path()
    except Exception as e:  # 路径解析异常与读写异常同口径收敛到最小禁令兜底, 不得穿透委托链 — 小欧 2026-12-12
        logger.warning(f"[subagent_baseline] {BASELINE_FILE} 路径解析失败: {e}，按最小禁令兜底处理")
        return _minimal_deny_baseline()
    try:
        with open(path, "r", encoding="utf-8-sig") as f:  # 2026-12-12 小欧 - utf-8-sig 兼容 BOM, 防静默空清单
            text = f.read()
    except UnicodeError as e:  # 解码错误非 OSError 子类, 须单独捕获并记明路径与异常, 不得与文件不存在混报 — 小欧 2026-12-12
        logger.warning(f"[subagent_baseline] {BASELINE_FILE} 解码失败({path}, encoding=utf-8-sig): {e}，按最小禁令兜底处理")
        return _minimal_deny_baseline()
    except OSError as e:
        logger.warning(f"[subagent_baseline] {BASELINE_FILE} 不可读({path}): {e}，按最小禁令兜底处理")
        return _minimal_deny_baseline()

    meta = _parse_frontmatter(text)
    if not meta:
        logger.warning(f"[subagent_baseline] {BASELINE_FILE} 无有效 frontmatter，按最小禁令兜底处理")
        return _minimal_deny_baseline()

    defaults = meta.get("defaults") or {}
    if not isinstance(defaults, dict):
        defaults = {}
    cats: Set[ToolCategory] = set()
    for name in _as_str_set(defaults.get("deny_categories")):
        try:
            cats.add(ToolCategory(str(name)))
        except ValueError:
            logger.warning(f"[subagent_baseline] 未知工具分类 {name!r}，跳过")
    deny_tools = _as_str_set(defaults.get("deny_tools"))

    allow_map: Dict[str, Set[str]] = {}
    types_section = meta.get("types") or {}
    if isinstance(types_section, dict):
        for agent_id, spec in types_section.items():
            if isinstance(spec, dict) and "allow_tools" in spec:
                allow_map[str(agent_id)] = _as_str_set(spec["allow_tools"])

    # 校验：4 个内置类型必须在文件里保留；缺失则 warning 并补空清单（fail-closed）— 小欧 2026-11-29
    for _builtin in BUILTIN_AGENT_IDS:
        if _builtin not in allow_map:
            logger.warning(
                f"[subagent_baseline] {BASELINE_FILE} 缺少内置类型 {_builtin!r} 的 allow_tools，"
                f"该类型按空清单处理（仅靠 action_kind=read）；请补回该类型配置"
            )
            allow_map[_builtin] = set()

    logger.info(f"[subagent_baseline] 从 {BASELINE_FILE} 加载: {len(cats)} 禁止分类, "
                f"{len(deny_tools)} 禁止工具, {len(allow_map)} 个类型放行清单")
    return cats, deny_tools, allow_map


def load_type_config(agent_id: str) -> dict:
    """返回某类型的完整配置（description/system_prompt/timeout_s/output_instruction/allow_tools）— 小欧 2026-11-29
    供补注册 SubagentConfig 用；缺省字段返回空 dict（调用方走 dataclass 默认值）。
    """
    path = _resolve_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as f:  # 2026-12-12 小欧 - utf-8-sig 兼容 BOM, 防静默空清单
            text = f.read()
    except (OSError, UnicodeError):  # 2026-12-12 小欧 - 解码错误非 OSError 子类, 须显式捕获走 fail-closed 空清单
        return {}
    meta = _parse_frontmatter(text)
    types_section = meta.get("types") or {}
    if not isinstance(types_section, dict):
        return {}
    spec = types_section.get(agent_id)
    if not isinstance(spec, dict):
        return {}
    result = dict(spec)
    if "allow_tools" in spec:
        result["allow_tools"] = _as_str_set(spec["allow_tools"])
    return result


def load_shared_text(key: str, fallback: str) -> str:
    """读 defaults 下的共享文本字段（system_base / default_output_template）；文件优先，缺省/非法回落实参 fallback — 小欧 2026-11-29
    文案单一真源：调用方传空串即表示"文件缺失不造假兜底"。"""
    path = _resolve_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as f:  # 2026-12-12 小欧 - utf-8-sig 兼容 BOM, 防静默空清单
            text = f.read()
    except (OSError, UnicodeError):  # 2026-12-12 小欧 - 解码错误非 OSError 子类, 须显式捕获走 fail-closed 空清单
        return fallback
    meta = _parse_frontmatter(text)
    defaults = meta.get("defaults") or {}
    if not isinstance(defaults, dict):
        return fallback
    value = defaults.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else fallback


def load_deny_agents() -> Set[str]:
    """读 defaults.deny_agents：禁止被委托的 Agent id 集合 — 小欧 2026-12-02
    独立委托权限，与子智能体 工具权限 ruleset 解耦；文件缺失/非法按空集合处理。"""
    path = _resolve_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as f:  # 2026-12-12 小欧 - utf-8-sig 兼容 BOM, 防静默空清单
            text = f.read()
    except (OSError, UnicodeError):  # 2026-12-12 小欧 - 解码错误非 OSError 子类, 须显式捕获走 fail-closed 空清单
        return set()
    meta = _parse_frontmatter(text)
    defaults = meta.get("defaults") or {}
    if not isinstance(defaults, dict):
        return set()
    return _as_str_set(defaults.get("deny_agents"))


__all__ = ["load_baseline", "load_type_config", "load_shared_text", "load_deny_agents", "BASELINE_FILE"]
