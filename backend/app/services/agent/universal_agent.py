# -*- coding: utf-8 -*-
"""
UniversalAgent — 配置驱动的通用 Agent

Author: 小沈 - 2026-06-07
Updated: 小沈 - 2026-06-12 tool_calls原生消费,移除JSON roundtrip
Updated: 小沈 - 2026-06-17 拆分为llm_caller/tool_executor/tool_cache_manager
Updated: 小健 - 2026-06-18 删除 _categories_config_cache（DRY原则）

编辑历史:
  2026-07-14 小欧 TOOL_CACHE_TTL导入源由base_service改为app.constants(常量集中,非功能退化)
  2026-08-05 小欧 默认注入分类去SHELL: shell工具已迁入FUNDAMENTAL, SHELL分类仅剩which, 不再默认注入(需要时经searchtool动态注入)
  2026-08-12 小欧 A6: 工具加载从 BaseAgent.__init__ 移至本类(方案4.6.3步骤3); 导入 ToolLoader/ToolRetryEngine
  2026-09-22 小欧 - constants.py 配置化迁移：import TOOL_CACHE_TTL 改别名 + 类属性改读 tuning 配置
  2026-09-24 21:36:38 小欧 - 配置组改名 tuning.stream_task→tuning.live_front：TOOL_CACHE_TTL 读取键路径同步，
    缓存 TTL 语义/_D_TOOL_CACHE_TTL 默认值零改动 — 小欧-2026-09-24
   2026-11-18 商量 - _INITIAL_CATEGORIES 增 AGENT(question/schedule): 两工具是会话内交互能力,
     若仅靠 searchtool 动态注入, LLM 不主动搜就永远看不到, 工具等于没上线 — 商量-2026-11-18
   2026-11-27 小欧 - 增 excluded_tools(子智能体只读拒绝清单, 透传 ToolLoader) / track_task(透传 BaseAgent,
     子智能体不建独立任务记录), 并删 **kwargs: 显式形参替代静默吞参, 漏改即构造报 TypeError
   2026-11-28 小欧 - 增 allow_delegate / system_prompt_prefix 显式形参: 替代委托运行器的实例猴子补丁
     (sub_agent._allow_delegate=... / 覆盖 _get_system_prompt), 控制位与提示词前缀走构造期契约
    2026-11-29 小欧 - 形参改名 track_task→own_task_record（透传 BaseAgent，实义=是否为本 Agent 新建台账行），行为零变更
  2026-12-12 小欧 - ToolRetryEngine 构造透传 excluded_tools 为 denied_tools: 引擎据此区分"被禁工具"与"不存在"并给出可用替代 — 小欧-2026-12-12
"""
from typing import Any, Optional, Set

from app.config import get_config
from app.constants import TOOL_CACHE_TTL as _D_TOOL_CACHE_TTL
from app.logger import logger
from app.services.agent import BaseAgent
from app.services.agent.tool_cache_manager import patch_search_desc
from app.services.agent.tool_loader import ToolLoader
from app.services.prompts.system_prompts import PromptBuilder
from app.tools.tool_retry_engine import ToolRetryEngine
from app.tools.tool_types import ToolCategory
from app.utils.cache import TTLCache

# 【默认注入】(Omni 专有名词) — 小健 2026-06-18 / 小沈 2026-12-02
# Omni 工具注入两套策略(专有名词):
#   默认注入 = 启动即注入给 LLM 的分类(_INITIAL_CATEGORIES): FUNDAMENTAL/FILE/AGENT
#   候补注入 = 其余分类, 靠 searchtool 动态发现后由 auto_inject_from_search 按整类注入
# 注意：注册(register)和注入(inject)是不同概念：
# 1. 注册：在ToolRegistry中注册工具函数，所有工具都在启动时注册
# 2. 注入：将工具描述注入给LLM，只有注入的工具LLM才能看到和使用
_INITIAL_CATEGORIES: Set[ToolCategory] = {
    ToolCategory.FUNDAMENTAL,
    ToolCategory.FILE,
    ToolCategory.AGENT,  # 2026-11-18 商量: question/schedule 首次注入, 不依赖 searchtool 动态发现
}


class UniversalAgent(BaseAgent):
    """通用 Agent — 初始注入 FUNDAMENTAL+FILE+AGENT 3个分类给LLM，其余分类通过 searchtool 动态注入"""

    TOOL_CACHE_TTL = get_config().get("tuning.live_front.tool_cache_ttl", _D_TOOL_CACHE_TTL)  # 2026-09-24 小欧 组名 stream_task→live_front — 小欧-2026-09-24


    def __init__(
        self,
        llm_client: Any,
        task_id: str,
        max_steps: Optional[int] = None,
        initial_categories=None,
        excluded_tools=None,
        tool_names=None,
        own_task_record: bool = True,
        allow_delegate: bool = False,
        system_prompt_prefix: str = "",
    ):
        if not task_id:
            raise ValueError("task_id is required for operation tracking")


        if initial_categories is None:
            initial_categories = _INITIAL_CATEGORIES

        super().__init__(
            llm_client=llm_client,
            task_id=task_id,
            max_steps=max_steps,
            own_task_record=own_task_record,
        )

        # 2026-11-28 小欧 - 委托许可与提示词前缀改显式形参(替代实例猴子补丁): allow_delegate 供委托
        #   运行器读取判定嵌套放行; system_prompt_prefix 由 _get_system_prompt 统一拼接, 不再覆盖方法
        self.allow_delegate = allow_delegate
        self._system_prompt_prefix = system_prompt_prefix

        # 工具加载(A6, 方案4.6.3步骤3): 从 BaseAgent.__init__ 移入本类, 抽象基类不依赖工具注册表
        self._tool_loader = ToolLoader(self)
        # 2026-11-27 小欧 - excluded_tools: 子智能体只读拒绝清单, 装载/动态注入/可见性三处同源过滤
        self._tool_loader.init_tools(initial_categories=initial_categories,
                                     excluded_tools=excluded_tools,
                                     tool_names=tool_names)
        # denied=构造期排除集(子代理拒绝面): 引擎据此区分"被禁用"与"不存在"并给出可用替代 — 小欧 2026-12-11
        self._retry_engine = ToolRetryEngine(self._tools_dict, denied_tools=excluded_tools)

        self.prompts = PromptBuilder()
        self._tool_cache = TTLCache(ttl=self.TOOL_CACHE_TTL)

        self._patch_search_desc()

        logger.info(
            f"UniversalAgent initialized (task_id={task_id})"
        )

    def _get_system_prompt(self) -> str:
        if not hasattr(self, 'prompts') or not self.prompts:
            return "System: 通用助手"
        _full = self.prompts.build_full_system_prompt()
        # 子智能体 委托场景的前缀(角色/输出约束)在构造期注入, 此处统一拼接 — 小欧 2026-11-28
        _prefix = getattr(self, "_system_prompt_prefix", "")
        return f"{_prefix}\n\n{_full}" if _prefix else _full


    def _patch_search_desc(self):
        patch_search_desc(self)
