# -*- coding: utf-8 -*-
"""subagent_config — 子智能体配置数据类 + SubagentRegistry

小欧 2026-11-27 初版：字段、构造即校验、拒绝清单、注册表与内置 3 Agent
小欧 2026-11-28 按 TDD 落码：补四类字段类型显式校验（禁止 int()/float() 隐式强转、
tool_categories 只收 ToolCategory 集合、track_task 只收 bool），避免类型容错导致的静默失效；
同轮修正 agent_id 为全串匹配，拒绝结尾换行
小欧 2026-11-28 修正 manifest 外部输入容错：分类形状非法回落默认集合，描述非字符串直接拒绝，
提示词非字符串回落空串，消除 str() 把 null/数字变成假描述与假提示词
小欧 2026-11-28 增 tool_names 精确放行白名单：manifest 可声明具名工具，构造期类型显式校验（禁止 str 拆单字符静默失效），装载与可见性同源收窄
小欧 2026-11-28 修正 manifest 隐式强转：去掉 int()/float()，原值交 __post_init__ 统一校验，非法输入由外层跳过而非洗白成合法值
小欧 2026-11-28 收紧可选字段校验：system_prompt/output_instruction 必须为字符串或 None；model 为 ModelRef 结构或 None
小欧 2026-11-28 新增可选 api_key（repr 隐藏，不进入 manifest 插件装载）；端点由 model: ModelRef 承载
小欧 2026-11-28 manifest 的 model(provider+model) 与 provider/api_base 合并进 ModelRef；仍不装载 api_key、track_task、allow_delegate
小欧 2026-11-28 委托工具描述改为 agent_register 静态字符串：可用 agent 列表由 LLM 侧 schema 描述引导；
build_delegate_tool_description 随之删除
小欧 2026-11-29 补内置 4 Agent 的 system_prompt：公共前缀 + 各角色定位，修正此前内置 Agent system role 空串
2026-11-29 精简公共前缀：删废话句；子智能体只用自身 prompt，不拼主 Agent 通用 prompt
小欧 2026-11-29 对齐 Agent Skills frontmatter：加 license/compatibility/metadata/allowed-tools/permissions 字段；name≤64、description≤1024；未知字段 warning
小欧 2026-11-29 只读类业界插件兼容：md 容忍 BOM/开头空行；插件白名单经 normalize_name_set 归一(PascalCase 业界工具名→注册名)
小欧 2026-11-29 4 内置 Agent 的 description/system_prompt 改从 SubagentTools.md 读取，代码仅留最小兜底（单一真源在文件）
小欧 2026-11-29 配置字段 description 改名 capability（与 subagent 工具入参 description 区分）；插件 manifest 的 description 仍按业界标准读入映射到 capability
小欧 2026-11-29 tool_categories/allow_delegate/permissions/model/timeout_s/output_instruction 纳入 SubagentTools.md 配置；内置与补注册统一从文件读完整配置
小欧 2026-11-29 删除 api_key 字段：凭据决议全在主系统与运行期（跨 provider 取目标 provider 配置、同 provider 继承父），子智能体配置无入口设置，属死字段
小欧 2026-11-29 删除 license/compatibility/metadata 死字段：仅构造期校验无任何消费点；插件 frontmatter 的这三项保留在 _known 不告警但不落 config
小欧 2026-11-29 system_base/default_output_template 文本挪到 SubagentTools.md 的 defaults；代码常量保留为兜底，文件优先
小欧 2026-11-29 文案单一真源整改：删代码两文案常量，公共前缀只在 defaults.system_base 一处、各类型 system_prompt 只写专属部分由 _config_from_file 拼接；文件缺失返回空串不造假兜底
小欧 2026-11-29 配置校验收口：_config_from_file 严格校验不静默吞错（allow_delegate 非 bool/permissions 非 list 直接抛）；内置与补注册统一走 _register_from_file_safe 的 try/except，单类型非法不牵连全局
小欧 2026-11-29 注释勘误：上两条中"代码常量保留为兜底/文件缺失返回空串"为中间态，最终已删两文案常量、system_base/output_template 缺失返回空串、capability 缺失回落 agent_id 标识符
小欧 2026-11-29 清理 4 内置 capability 代码兜底（与文件重复），缺失回落 agent_id；system_prompt 拼接加换行分隔
小欧 2026-12-02 - timeout_s 缺省改 3600（1小时），校验上限 5..7200，SubagentTools.md 四类型同步
小欧 2026-12-02 - 上一条的文件同步已撤销：SubagentTools.md 删全部 timeout_s，墙钟真源外移设置项 agent.subagent_timeout_s；dataclass/manifest 仍保留 timeout_s 作回落值
小欧 2026-12-02 - 整改：explore 按只读代码库探索定位精简兜底工具分类为 fundamental，与 SubagentTools.md 同步
小欧 2026-12-06 08:57 - 全局整改: 术语残留空格(子智能体 后空格)统一清理

小欧 2026-12-20 - 新增 BUILTIN_AGENT_NAMES 内置类型中文显示名(台账 label「类型」值中文化, 未知/自定义类型回落 agent_id 原样)

"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml

from app.db.models.chat_models import ModelRef
from app.logger import logger
from app.tools.tool_types import ToolCategory
from app.tools.tools_alias_mapper import normalize_name_set

# 全串匹配：不带首尾锚点，交给 fullmatch 判定；$ 会放过结尾换行，故不用
# 对齐 Agent Skills name 规范：小写字母开头 + 小写/数字/连字符/下划线，≤64 — 小欧 2026-11-29
_ID_RE = re.compile(r"[a-z][a-z0-9_-]{0,63}")

# 内置 4 个子智能体类型（单一真源：注册与 SubagentTools.md 校验共用）— 小欧 2026-11-29
BUILTIN_AGENT_IDS = ("general", "explore", "reviewer", "kb_analyst")

# 内置类型中文显示名(台账 label「类型」条目值用中文短名, 未知/自定义类型回落 agent_id 原样) — 小欧 2026-12-20
#   取各类型 capability 句首定位词, 与 SubagentTools.md 同义不另造概念
BUILTIN_AGENT_NAMES = {
    "general": "通用子代理",
    "explore": "探索收集",
    "reviewer": "只读审查",
    "kb_analyst": "知识库分析",
}
assert set(BUILTIN_AGENT_NAMES) == set(BUILTIN_AGENT_IDS), "BUILTIN_AGENT_NAMES 键集须与 BUILTIN_AGENT_IDS 守恒(漏配名只回落 slug, 导入期大声失败) — 小欧 2026-12-20"

# 文案单一真源：公共 system 前缀与默认输出模板都在 SubagentTools.md 的 defaults 各定义一次 — 小欧 2026-11-29
#   代码不保留任何文案常量（文件缺失返回空串 + baseline 告警，不造假兜底文案）
def _system_base() -> str:
    """公共 system 前缀：唯一真源在 SubagentTools.md defaults.system_base，缺失返回空串 — 小欧 2026-11-29"""
    from app.tools.agent.subagent_baseline import load_shared_text

    return load_shared_text("system_base", "")


def _default_output_template() -> str:
    """默认输出模板：唯一真源在 SubagentTools.md defaults.default_output_template，缺失返回空串 — 小欧 2026-11-29"""
    from app.tools.agent.subagent_baseline import load_shared_text

    return load_shared_text("default_output_template", "")


@dataclass
class SubagentConfig:
    """子智能体配置 — 定义一个可委托的 Agent 实例的全部参数"""
    agent_id: str                          # 唯一标识，如 "explore" / "reviewer" / "kb_analyst"
    capability: str                        # 能力说明（给 LLM 看，帮助主 Agent 选择委托目标）；与 subagent 工具入参 description 区分 — 小欧 2026-11-29
    system_prompt: str = ""                # 子智能体的 system prompt
    tool_categories: Set[ToolCategory] = field(default_factory=lambda: {ToolCategory.FUNDAMENTAL})
    tool_names: Set[str] = field(default_factory=set)  # 精确放行白名单；空集=按分类+拒绝清单（不收窄）
    allow_delegate: bool = False              # 是否允许子智能体再委托（深度上限由 1 放宽到 2）
    output_instruction: Optional[str] = None  # 输出约束（自由文本；None=默认完整报告模板）
    # 声明式权限 ruleset：[{action, resource, effect}]，构造期把工具名级 deny/allow 并入排除/白名单 — 小欧 2026-11-29
    permissions: List[Dict[str, str]] = field(default_factory=list)
    model: Optional[ModelRef] = None       # 模型身份唯一载体(provider+model+api_base?+display_name?)，含跨 provider 端点；None=继承父 Agent 会话/全局模型；禁裸 provider/api_base 散字段
    timeout_s: float = 3600.0              # 墙钟超时（秒，缺省 1 小时），由守卫协程强制执行（子智能体不设步数上限）— 小欧 2026-12-02
    own_task_record: bool = False          # 是否为本 Agent 在 tasks 台账建行（子过程默认不建）— 小欧 2026-11-29 由 track_task 改名

    def __post_init__(self) -> None:
        """构造即校验 — 非法配置在注册/委托之前失败，不留到运行期"""
        if not isinstance(self.agent_id, str) or not _ID_RE.fullmatch(self.agent_id):
            raise ValueError(f"agent_id 非法: {self.agent_id!r}（要求小写字母开头，[a-z0-9_]）")
        if not isinstance(self.capability, str) or not self.capability.strip():
            raise ValueError(f"agent_id={self.agent_id}: capability 不能为空（LLM 靠它路由）")
        # 小欧 2026-11-28 - 可选字符串字段构造期收口，避免运行期字符串拼接/模型构造失败
        if not isinstance(self.system_prompt, str):
            raise TypeError(f"agent_id={self.agent_id}: system_prompt 必须为字符串，收到 {type(self.system_prompt).__name__}")
        if self.output_instruction is not None and not isinstance(self.output_instruction, str):
            raise TypeError(f"agent_id={self.agent_id}: output_instruction 必须为字符串或 None，收到 {type(self.output_instruction).__name__}")
        if self.capability and len(self.capability) > 1024:
            raise ValueError(f"agent_id={self.agent_id}: capability 超长({len(self.capability)}>1024)")
        if not isinstance(self.permissions, list):
            raise TypeError(f"agent_id={self.agent_id}: permissions 须为 list")
        for _rule in self.permissions:
            if not isinstance(_rule, dict) or not all(k in _rule for k in ("action", "resource", "effect")):
                raise ValueError(f"agent_id={self.agent_id}: permissions 每条须含 action/resource/effect")
            if _rule["effect"] not in ("allow", "deny", "ask"):
                raise ValueError(f"agent_id={self.agent_id}: permissions.effect 非法: {_rule['effect']}")
        if self.model is not None and not isinstance(self.model, ModelRef):
            raise TypeError(f"agent_id={self.agent_id}: model 必须为 ModelRef(provider+model) 或 None，收到 {type(self.model).__name__}")
        # 类型显式：bool 是 int 子类，必须单独排除；禁止 int()/float() 隐式强转（隐式强转会让非法类型静默通过）
        if not isinstance(self.timeout_s, (int, float)) or isinstance(self.timeout_s, bool):
            raise TypeError(f"agent_id={self.agent_id}: timeout_s 必须为数值，收到 {type(self.timeout_s).__name__}")
        if not 5 <= self.timeout_s <= 7200:
            raise ValueError(f"agent_id={self.agent_id}: timeout_s={self.timeout_s} 越界（5..7200）")
        if not isinstance(self.tool_categories, (set, frozenset)):
            raise TypeError(f"agent_id={self.agent_id}: tool_categories 必须为集合，收到 {type(self.tool_categories).__name__}")
        if not all(isinstance(c, ToolCategory) for c in self.tool_categories):
            raise TypeError(f"agent_id={self.agent_id}: tool_categories 成员必须为 ToolCategory")
        if not self.tool_categories:
            raise ValueError(f"agent_id={self.agent_id}: tool_categories 不能为空")
        self.tool_categories = set(self.tool_categories)   # 拷贝成独立集合，防调用方共享可变对象
        if not isinstance(self.tool_names, (set, frozenset)):
            raise TypeError(f"agent_id={self.agent_id}: tool_names 必须为集合，收到 {type(self.tool_names).__name__}")
        if not all(isinstance(n, str) for n in self.tool_names):
            raise TypeError(f"agent_id={self.agent_id}: tool_names 成员必须为字符串")
        self.tool_names = set(self.tool_names)             # 拷贝成独立集合，别名归一下游 ToolLoader 统一处理
        if not isinstance(self.allow_delegate, bool):
            raise TypeError(f"agent_id={self.agent_id}: allow_delegate 必须为 bool，收到 {type(self.allow_delegate).__name__}")
        if not isinstance(self.own_task_record, bool):
            raise TypeError(f"agent_id={self.agent_id}: own_task_record 必须为 bool，收到 {type(self.own_task_record).__name__}")

    def effective_categories(self) -> Set[ToolCategory]:
        """实际生效的分类 — 拒绝分类（来自 SubagentTools.md）在配置层先扣一遍（运行期还有工具元数据校验兜底）"""
        from app.tools.agent.subagent_baseline import load_baseline
        _deny_cats, _, _ = load_baseline()
        return set(self.tool_categories) - _deny_cats


def _manifest_model(data: Dict[str, Any]) -> Optional[ModelRef]:
    """manifest 模型字段归一：model(dict/str) 与顶层 provider/api_base 合并进唯一载体 ModelRef。
    provider 必填（来自 model.provider 或顶层 provider），缺 model 且给了 provider 视为非法（跨 provider 必须显式模型）— 小欧 2026-11-28"""
    raw = data.get("model")
    provider = data.get("provider")
    api_base = data.get("api_base")
    if isinstance(raw, dict):
        _p = raw.get("provider") or provider or ""
        _m = raw.get("model") or ""
        if not _p or not _m:
            raise ValueError("manifest model 须含 provider+model")
        return ModelRef(provider=_p, model=_m, api_base=raw.get("api_base") or api_base or None)
    if isinstance(raw, str) and raw:
        if not provider:
            raise ValueError("manifest model 为字符串时须同时给 provider")
        return ModelRef(provider=provider, model=raw, api_base=api_base or None)
    if provider:
        raise ValueError("manifest 指定 provider 但缺 model（跨 provider 须显式模型）")
    return None


def _collect_resource_files(def_path: str) -> str:
    """扫描插件目录的 scripts/references/assets，生成资源清单文本 — 小欧 2026-11-29
    渐进披露：只列文件清单进 system prompt，不读内容；子智能体需要时用自己的只读工具读取。
    用绝对路径（子智能体的工作目录不是插件目录，相对路径读不到）；子智能体只读，scripts 只能参考不能执行。
    单个目录扫描失败只记 warning 返回空串，不阻塞插件加载。
    """
    try:
        plugin_dir = Path(def_path).parent
        parts: List[str] = []
        for subdir in ("scripts", "references", "assets"):
            d = plugin_dir / subdir
            if not d.is_dir():
                continue
            files = sorted(p for p in d.rglob("*") if p.is_file())
            if not files:
                continue
            listed = "\n".join(f"- {p.resolve()}" for p in files)
            parts.append(f"[{subdir}] 本 Agent 附带以下文件（绝对路径），需要时可用读取工具查看：\n{listed}")
        return "\n\n".join(parts)
    except Exception as e:
        logger.warning(f"[SubagentRegistry] 扫描插件资源文件失败({def_path}): {e}")
        return ""


class SubagentRegistry:
    """SubagentConfig 注册表 — 管理所有可委托的子智能体配置"""

    def __init__(self):
        self._configs: Dict[str, SubagentConfig] = {}

    def register(self, config: SubagentConfig, *, replace: bool = False) -> None:
        """注册一个 SubagentConfig — 重名默认报错（插件覆盖同名 Agent 必须显式 replace=True）"""
        if config.agent_id in self._configs and not replace:
            raise ValueError(f"agent_id 已存在: {config.agent_id}（覆盖需 replace=True）")
        self._configs[config.agent_id] = config

    def unregister(self, agent_id: str) -> bool:
        """注销一个 Agent — 插件卸载/热重载用；不存在的 id 返回 False"""
        return self._configs.pop(agent_id, None) is not None

    def get(self, agent_id: str) -> Optional[SubagentConfig]:
        """按 agent_id 获取配置"""
        return self._configs.get(agent_id)

    def list_configs(self) -> List[SubagentConfig]:
        """列出全部配置 — 供工具描述动态生成（新增 Agent 不需要改描述代码）"""
        return list(self._configs.values())

    def list_available(self) -> List[str]:
        """列出所有可用 agent_id（供 LLM 看）"""
        return list(self._configs.keys())

    @staticmethod
    def _config_from_data(data: Any, path: str) -> Optional[SubagentConfig]:
        """把插件定义 dict（json manifest 或 md frontmatter+正文归一后）构造成 config — 小欧 2026-11-29"""
        try:
            if not isinstance(data, dict):
                raise ValueError("插件定义顶层必须是对象")
            raw_categories = data.get("tool_categories", ["fundamental"])
            if not isinstance(raw_categories, (list, tuple, set)):
                logger.warning(f"[SubagentRegistry] 工具分类形状非法，回落 fundamental({path})")
                raw_categories = ["fundamental"]
            categories: Set[ToolCategory] = set()
            for name in raw_categories:
                try:
                    categories.add(ToolCategory(str(name)))
                except ValueError:
                    logger.warning(f"[SubagentRegistry] 未知工具分类 {name!r}，跳过")
            # 未知字段 warning：不静默忽略插件作者声明的字段 — 小欧 2026-11-29
            _known = {
                "name", "description", "system_prompt", "tool_categories", "tool_names",
                "allowed-tools", "allowed_tools", "output_instruction", "model", "provider",
                "api_base", "timeout_s", "permissions", "allow_delegate",
                # 以下三项是 Agent Skills 规范元信息：业界插件常带，保留在 _known 不告警，
                #   但不落入 SubagentConfig（无消费点，存而不用）— 小欧 2026-11-29
                "license", "compatibility", "metadata",
            }
            for _k in data:
                if _k not in _known:
                    logger.warning(f"[SubagentRegistry] 插件定义含未知字段 {_k!r}，已忽略({path})")
            raw_names = data.get("tool_names", [])
            # allowed-tools（Agent Skills 规范，空格分隔）并入 tool_names — 小欧 2026-11-29
            _allowed = data.get("allowed-tools") or data.get("allowed_tools")
            if isinstance(_allowed, str):
                raw_names = list(raw_names) + _allowed.split()
            elif isinstance(_allowed, (list, tuple, set)):
                raw_names = list(raw_names) + list(_allowed)
            if not isinstance(raw_names, (list, tuple, set)):
                logger.warning(f"[SubagentRegistry] tool_names 形状非法，回落空集({path})")
                raw_names = []
            # 白名单归一：外界 skill 的 PascalCase 工具名(Read/Grep/Glob)→注册名 — 小欧 2026-11-29
            tool_names = normalize_name_set({str(n) for n in raw_names}, "tool_names")
            # 插件 manifest/SKILL.md 的 description 是业界标准字段（外部契约不变），读入映射到内部 capability — 小欧 2026-11-29
            description = data.get("description", "")
            if not isinstance(description, str):
                raise ValueError(f"description 须为字符串，收到 {type(description).__name__}")
            system_prompt = data.get("system_prompt", "")
            if not isinstance(system_prompt, str):
                logger.warning(f"[SubagentRegistry] system_prompt 形状非法，回落空串({path})")
                system_prompt = ""
            # 两种格式统一注入资源清单（scripts/references/assets 绝对路径）— 小欧 2026-11-29
            _resources = _collect_resource_files(path)
            if _resources:
                system_prompt = f"{system_prompt}\n\n{_resources}" if system_prompt else _resources
            return SubagentConfig(
                agent_id=str(data["name"]),
                capability=description,   # 外部 description → 内部 capability
                system_prompt=system_prompt,
                tool_categories=categories or {ToolCategory.FUNDAMENTAL},
                tool_names=tool_names,
                output_instruction=data.get("output_instruction"),
                permissions=data.get("permissions", []),
                # 模型身份单一载体：model(provider+model) 与散落 provider/api_base 合并进 ModelRef；
                #   provider 必填来自 model.provider 或顶层 provider；不读取 api_key，避免插件夹带凭据
                model=_manifest_model(data),
                # 零隐式强转：类型校验单点在 __post_init__，非法定义由外层跳过+warning
                timeout_s=data.get("timeout_s", 3600.0),
                own_task_record=False,   # 插件不得自开台账
            )
        except Exception as e:     # 缺 name / 类型错 / 校验不过 → 跳过该插件
            logger.warning(f"[SubagentRegistry] 插件定义不合法已跳过({path}): {e}")
            return None

    def _register_config(self, config: Optional[SubagentConfig]) -> Optional[SubagentConfig]:
        """注册构造好的 config，重名冲突跳过 — 小欧 2026-11-29"""
        if config is None:
            return None
        try:
            self.register(config)
        except ValueError as e:
            logger.warning(f"[SubagentRegistry] 与已有 Agent 冲突已跳过({config.agent_id}): {e}")
            return None
        return config

    def load_from_manifest(self, path: str) -> Optional[SubagentConfig]:
        """从插件 manifest.json 加载 — 任何不合法都返回 None 并 warning，不抛"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            logger.warning(f"[SubagentRegistry] 读取 manifest 失败({path}): {e}")
            return None
        return self._register_config(self._config_from_data(data, path))

    def load_from_markdown(self, path: str, agent_id: str) -> Optional[SubagentConfig]:
        """从 md+YAML frontmatter 加载（业界 Agent Skills / OpenCode agent 格式）— 小欧 2026-11-29
        frontmatter 字段映射到 SubagentConfig；Markdown 正文作为 system_prompt。
        """
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except Exception as e:
            logger.warning(f"[SubagentRegistry] 读取 agent md 失败({path}): {e}")
            return None
        # 兼容业界 md 的 UTF-8 BOM 与开头空行：去掉后再判 frontmatter 首行 — 小欧 2026-11-29
        text = text.lstrip("\ufeff").lstrip()
        # frontmatter：首行 --- 到下一个 --- 之间
        if not text.startswith("---"):
            logger.warning(f"[SubagentRegistry] agent md 缺 frontmatter({path})，跳过")
            return None
        end = text.find("\n---", 3)
        if end == -1:
            logger.warning(f"[SubagentRegistry] agent md frontmatter 未闭合({path})，跳过")
            return None
        try:
            meta = yaml.safe_load(text[3:end]) or {}
        except Exception as e:
            logger.warning(f"[SubagentRegistry] agent md frontmatter 解析失败({path}): {e}")
            return None
        if not isinstance(meta, dict):
            logger.warning(f"[SubagentRegistry] agent md frontmatter 须为对象({path})，跳过")
            return None
        body = text[end + 4:].strip()
        data = dict(meta)   # yaml frontmatter 字段直接作为插件定义（name 以目录名为准）
        if "name" in meta and str(meta["name"]) != agent_id:
            logger.warning(
                f"[SubagentRegistry] agent md 的 name({meta['name']!r})与目录名({agent_id!r})不一致，以目录名为准({path})"
            )
        data["name"] = agent_id
        data["system_prompt"] = body or meta.get("system_prompt", "")
        return self._register_config(self._config_from_data(data, path))


# 全局单例（测试用 reset_subagent_registry 复位，避免用例之间串态）
_agent_registry: Optional[SubagentRegistry] = None

def get_subagent_registry() -> SubagentRegistry:
    global _agent_registry
    if _agent_registry is None:
        _agent_registry = SubagentRegistry()
        _register_builtin_subagents(_agent_registry)
        # SubagentTools.md 的 types 里未在注册表里的类型补注册为默认 Agent — 小欧 2026-11-29
        # 让"只在文件加 types 一行"就真正可用（否则 run_delegate 报未知 agent、LLM 也看不到）
        from app.tools.agent.subagent_baseline import load_baseline  # 惰性 import 避免模块级循环
        _, _, _allow_map = load_baseline()
        for _aid in _allow_map:
            if _agent_registry.get(_aid) is None:
                _register_from_file_safe(
                    _agent_registry, _aid,
                    capability=f"{_aid}（来自 SubagentTools.md 的自定义类型）",
                    system_prompt="",
                    tool_categories={ToolCategory.FUNDAMENTAL},
                )
    return _agent_registry


def reset_subagent_registry() -> None:
    """丢弃单例（连同已加载插件配置）— 仅供测试与插件热重载使用"""
    global _agent_registry
    _agent_registry = None


def _config_from_file(agent_id: str, *, capability: str, system_prompt: str,
                      tool_categories: Set[ToolCategory]) -> SubagentConfig:
    """从 SubagentTools.md 读该类型的完整配置构造 config，缺省回落传入的最小兜底 — 小欧 2026-11-29
    内置与补注册共用此单一构造路径，避免两处字段口径漂移。文本文件字段：capability/system_prompt/
    tool_categories/allow_tools/timeout_s/output_instruction/allow_delegate/permissions/model。
    """
    from app.tools.agent.subagent_baseline import load_type_config  # 惰性 import 避免模块级循环

    cfg = load_type_config(agent_id)

    def _text(key: str, fallback: str) -> str:
        v = cfg.get(key)
        return v.strip() if isinstance(v, str) and v.strip() else fallback

    # 工具分类：文件配置优先；非法分类跳过，未知值 warning
    cats_raw = cfg.get("tool_categories")
    cats = set(tool_categories)
    if isinstance(cats_raw, (list, tuple, set)) and cats_raw:
        parsed = set()
        for name in cats_raw:
            try:
                parsed.add(ToolCategory(str(name)))
            except ValueError:
                logger.warning(f"[SubagentConfig] 类型 {agent_id!r} 未知工具分类 {name!r}，跳过")
        if parsed:
            cats = parsed
    # 具名工具白名单（allow_tools）：文件配置，归一到注册名
    names_raw = cfg.get("allow_tools", [])
    tool_names = normalize_name_set(
        {str(n) for n in names_raw} if isinstance(names_raw, (list, tuple, set)) else set(),
        "allow_tools",
    )
    # 模型：文件 model 字段（{provider, model}）经 _manifest_model 归一；缺字段=None 继承父模型
    model = None
    if "model" in cfg or "provider" in cfg:
        model = _manifest_model(cfg)
    # system_prompt：文件只写角色专属部分，公共前缀在 defaults.system_base 一处 — 小欧 2026-11-29
    #   拼接 = 公共前缀 + 专属；两者任一为空不影响另一段（文件缺失时专属为空则为纯公共前缀）
    _role = _text("system_prompt", system_prompt)
    _base = _system_base()
    # 公共前缀与角色之间加换行分隔（原文件两行即分行），避免拼成"...报告！你是XX"紧贴 — 小欧 2026-11-29
    full_system_prompt = (_base + "\n" + _role) if (_base and _role) else (_base or _role)
    # 严格解析：非法形状直接抛，由调用方 try/except 决定跳过（fail-closed），不静默吞 — 小欧 2026-11-29
    allow_delegate = cfg.get("allow_delegate", False)
    if not isinstance(allow_delegate, bool):
        raise TypeError(f"类型 {agent_id!r} allow_delegate 须为 bool，收到 {type(allow_delegate).__name__}")
    permissions = cfg.get("permissions", [])
    if not isinstance(permissions, list):
        raise TypeError(f"类型 {agent_id!r} permissions 须为 list，收到 {type(permissions).__name__}")
    # capability 缺失时回落 agent_id（真实标识符，非编造的能力文案）；LLM 至少能看到类型名 — 小欧 2026-11-29
    return SubagentConfig(
        agent_id=agent_id,
        capability=_text("capability", capability or agent_id),
        system_prompt=full_system_prompt,
        tool_categories=cats,
        tool_names=tool_names,
        allow_delegate=allow_delegate,
        output_instruction=cfg.get("output_instruction"),
        permissions=permissions,
        model=model,
        timeout_s=cfg.get("timeout_s", 3600.0),
    )


def _register_from_file_safe(registry: SubagentRegistry, agent_id: str, *, capability: str,
                             system_prompt: str, tool_categories: Set[ToolCategory]) -> None:
    """单一注册保护点：单类型配置非法只告警并跳过，不牵连其它类型（含内置）— 小欧 2026-11-29
    内置与补注册共用，杜绝一处有 try/except、另一处漏掉导致全局崩溃。
    """
    try:
        registry.register(_config_from_file(
            agent_id, capability=capability, system_prompt=system_prompt,
            tool_categories=tool_categories,
        ))
    except (ValueError, TypeError) as e:
        logger.warning(f"[SubagentConfig] 类型 {agent_id!r} 配置非法，跳过注册: {e}")


def _register_builtin_subagents(registry: SubagentRegistry) -> None:
    """内置 Agent 注册（4 个内置子智能体：general 兜底排首位，其次三个专精类型）
    capability/system_prompt/tool_categories 单一真源在项目根 SubagentTools.md；代码只留最小兜底，文件缺失不崩 — 小欧 2026-11-29
    """
    # 兜底子智能体：承接 explore/reviewer/kb_analyst 三个专精类型之外的所有未归类子任务
    # 4 内置统一从 SubagentTools.md 读完整配置，代码只留最小兜底（文件缺失不崩）— 小欧 2026-11-29
    _register_from_file_safe(registry, "general",
        capability="",   # 文案单一真源在文件；缺失由 _config_from_file 回落 agent_id 标识符，代码不留能力文案
        system_prompt="",   # 角色文本在文件；此处兜底留空，公共前缀由 _config_from_file 统一拼
        tool_categories={
            ToolCategory.FILE, ToolCategory.FUNDAMENTAL, ToolCategory.NETWORK,
            ToolCategory.DOCUMENT, ToolCategory.DATAANALYSIS,
        },
    )
    _register_from_file_safe(registry, "explore",
        capability="",
        system_prompt="",
        tool_categories={ToolCategory.FUNDAMENTAL},
    )
    _register_from_file_safe(registry, "reviewer",
        capability="",
        system_prompt="",
        tool_categories={ToolCategory.FUNDAMENTAL, ToolCategory.FILE},
    )
    _register_from_file_safe(registry, "kb_analyst",
        capability="",
        system_prompt="",
        tool_categories={ToolCategory.FUNDAMENTAL, ToolCategory.FILE},
    )


def build_subagent_messages(
    config: SubagentConfig,
    prompt: str,
    description: str,
    context: Optional[Dict[str, Any]],
) -> Tuple[str, str]:
    """一处组装子智能体的两路消息 — 小欧 2026-11-29
    system = 子智能体brief(config.system_prompt) + prompt 参数(执行规范) + 输出要求
    user   = description(做什么) + context
    参数按原始值执行，不截断；仅 context 键数超限记 warning
    """
    # --- system：brief + prompt 参数 + 输出要求 ---
    _output = config.output_instruction or _default_output_template()
    _system = (config.system_prompt or "") + "\n\n## 执行规范\n" + prompt + "\n\n## 输出要求\n" + _output

    # --- user：description + context ---
    parts: List[str] = []
    if description:
        parts.append(f"# 任务描述\n{description}")
    if context:
        # 键数告警在 _normalize_params 已做（会进 llm_data 告知 LLM），此处只拼文本不重复告警
        lines = [f"- {k}: {v}" for k, v in context.items()]
        parts.append("## 附加上下文\n" + "\n".join(lines))
    return _system, "\n\n".join(parts)

