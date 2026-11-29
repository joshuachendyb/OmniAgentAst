# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-11-29 小欧 - 新建: 记忆系统一期数据类(MemoryBlock/Episode/SignatureMatch/InjectionResult),
#   字段口径对齐 [63] 7.1.2; 只承载结构与序列化, 不含业务逻辑。
# 2026-11-30 小欧 - 整改: Episode 场景"例行复跑"改"唤醒续跑"
#   (来源值 system_resume 实义为后台唤醒续跑); MemoryBlock 增 source_refs 完整记录块内来源, 供注入观测。
# 2026-11-30 小欧 - 审计复核: ScoredItem 属二期检索预留, 无功能错误, 保留。
"""记忆系统数据类（一期，零新表）。"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class MemoryBlock:
    """一个可注入记忆块：正文已渲染（含类型前缀与来源行）。"""
    scope: str          # global | project | session
    kind: str           # fact | preference | episode | procedure
    text: str           # 已渲染的注入正文
    source_ref: str = ""    # 首来源标识（单值读取用）
    source_refs: List[str] = field(default_factory=list)  # 块内全部来源标识（观测用）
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
class ScoredItem:
    """打分后的记忆条目（二期检索用，一期预留）。"""
    item_id: str
    score: float
    text: str = ""


@dataclass
class SignatureMatch:
    """命中任务签名的历史任务。"""
    task_id: str
    user_input: str
    created_at: str
    signature: str


@dataclass
class InjectionResult:
    """一次记忆注入的产出口径。"""
    messages: List[Dict[str, Any]] = field(default_factory=list)
    chars_by_scope: Dict[str, int] = field(default_factory=dict)
    retrieval_ms: float = 0.0
    omitted: List[str] = field(default_factory=list)
    injected_ids: List[str] = field(default_factory=list)
