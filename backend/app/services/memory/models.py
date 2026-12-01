# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 记忆系统一期数据类(MemoryBlock/Episode/SignatureMatch/InjectionResult),
#   字段口径对齐记忆数据结构; 只承载结构与序列化, 不含业务逻辑。
# 2026-11-30 小欧 - 整改: Episode 场景"例行复跑"改"唤醒续跑"
#   (来源值 system_resume 实义为后台唤醒续跑); MemoryBlock 增 source_refs 完整记录块内来源, 供注入观测。
# 2026-11-30 小欧 - 审计复核: ScoredItem 属二期检索预留, 无功能错误, 保留。
# 2026-11-30 小欧 - 二期落库: 新增 MemoryItem 数据类(对齐 memory_items 表结构), 供 store/retrieve 读写。
# 2026-11-30 小欧 - 删除无引用的 ScoredItem(检索直接产出 MemoryItem, 保留空壳违反 YAGNI)。
# 2026-11-30 小欧 - InjectionResult 增 source_refs, 供观测日志逐次记录注入来源。
# 2026-11-30 小欧 - 复核清理注释中的非技术标记。
# 2026-12-01 opencode - MemoryBlock 增 ref_kind 区分来源 id 空间(记忆条目id/任务id),
#   InjectionResult 增 source_task_ids; 注入观测只把记忆条目 id 计入 injected_ids, 任务 id 另立字段。
# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变), 注释与默认值同步。
"""记忆系统数据类（一期，零新表）。"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class MemoryBlock:
    """一个可注入记忆块：正文已渲染（含类型前缀与来源行）。"""
    scope: str          # global | project | session
    kind: str           # 注入块类型：semantic | preference | episodic | procedural（前两类落库，后两类实时派生）
    text: str           # 已渲染的注入正文
    source_ref: str = ""    # 首来源标识（单值读取用）
    source_refs: List[str] = field(default_factory=list)  # 块内全部来源标识（观测用）
    ref_kind: str = ""      # 来源 id 空间：task=chat_tasks.task_id，item=memory_items.mem_handle；必填，空=构造缺陷
    source_time: str = ""
    char_count: int = 0
    prefix: str = ""     # 首行前缀（超配额截断时保留）
    source_line: str = ""  # 来源行（超配额截断时保留）

    def __post_init__(self) -> None:
        if not self.char_count:
            self.char_count = len(self.text)


@dataclass
class Episode:
    """情景记忆条目（只读派生，不落库）。"""
    scenario: str       # 断点续跑 | 失败教训 | 决策溯源 | 唤醒续跑
    task_id: str
    summary: str = ""
    status: str = ""
    last_step: Optional[int] = None
    last_tool: str = ""
    error_message: str = ""
    user_input: str = ""
    created_at: str = ""
    detail: str = ""


@dataclass
class SignatureMatch:
    """命中任务签名的历史任务。"""
    task_id: str
    user_input: str
    created_at: str
    signature: str



@dataclass
class MemoryItem:
    """记忆条目（二期落库）：字段与 memory_items 表一一对应。"""
    mem_handle: str = ""
    scope: str = "global"     # global | project | session
    scope_ref: str = ""       # global 写空串；SQLite UNIQUE 不约束 NULL，禁止 NULL
    kind: str = "semantic"    # semantic | preference（落库只此两类；情景/步骤为实时派生不落库）
    subject: Optional[str] = None
    title: str = ""
    content: str = ""
    structured: str = "{}"
    source_type: str = "agent_inferred"  # user_stated | agent_inferred | tool_observed | doc_imported
    source_ref: str = ""
    confidence: float = 0.5
    importance: float = 0.5
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    recorded_at: str = ""
    superseded_by: Optional[str] = None
    status: str = "candidate"  # candidate | active | superseded | archived | rejected
    last_used_at: Optional[str] = None
    use_count: int = 0
    content_hash: str = ""


@dataclass
class InjectionResult:
    """一次记忆注入的产出口径。"""
    messages: List[Dict[str, Any]] = field(default_factory=list)
    chars_by_scope: Dict[str, int] = field(default_factory=dict)
    retrieval_ms: float = 0.0
    omitted: List[str] = field(default_factory=list)
    injected_ids: List[str] = field(default_factory=list)      # 仅记忆条目 id（memory_items.id）
    source_task_ids: List[str] = field(default_factory=list)   # 仅来源任务 id（chat_tasks.task_id）
    sources: List[Dict[str, Any]] = field(default_factory=list)
