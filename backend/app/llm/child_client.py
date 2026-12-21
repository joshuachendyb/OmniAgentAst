# -*- coding: utf-8 -*-
# 编辑历史: 2026-12-21 小欧 - 新建: 自 subagent_runner 提升为公用(北京老陈问询"可共享"), 所有权判定与子客户端派生收口一处。
# 2026-12-21 小欧 - 裸 LLMClient 派生分支补挂 context_length(env 已解析窗口): 此前裸 client 无此属性, 子智能体侧 getattr 取空恒用默认窗口 — 小欧 2026-12-21
"""child_client - 派生独立 LLM 客户端(生命周期与父解耦)的唯一公用口。

消费方: subagent_runner(后台委托必须独占, 前台同回合可共享父池); 未来任何后台模式
(定时委托/后台工作流/嵌套后台)复用 needs_own_llm_client 判据与 derive_child_llm_client
构造, 不各自复制判定与池策略。
"""
from typing import Any


def _parent_http_client(parent_llm) -> Any:
    """取父 Agent 的底层 httpx 连接池(供同回合子 client 复用)。

    生产父 agent.llm_client 是 BaseAIService(无 .client, 池在 _shared_client,
    惰性建池走 ensure_client_pool); 探针场景可能是裸 LLMClient(有 .client)。
    两处同源, 按可用属性取, 避免跨层摸私有。
    """
    direct = getattr(parent_llm, "client", None)
    if direct is not None:
        return direct
    ensure = getattr(parent_llm, "ensure_client_pool", None)
    if callable(ensure):
        return ensure()
    return getattr(parent_llm, "_shared_client", None)


def needs_own_llm_client(*, background: bool, cross_endpoint: bool,
                         model_differs: bool) -> bool:
    """客户端所有权判定单一真源: 生命周期可长于父的后台消费者恒独占, 前台跨端点/换模型亦独占, 否则共享父客户端。

    background(后台执行体)= 可能在父任务收尾后才继续跑, 复用父 LLMClient 会被父的无条件 close 关死
    (实测 2026-12-21 delegate 因 "client has been closed" 失败); 未来任何后台模式同法传
    background=True 即获得独立生命周期。前台子任务在父回合内运行, 共享父客户端是安全的。
    """
    return background or cross_endpoint or model_differs


def derive_child_llm_client(parent_llm, model_ref: Any, env: dict, *,
                            share_parent_pool: bool):
    """派生独立 LLM 客户端: 优先父 BaseAIService.snapshot()。

    子智能体的 llm_call 按 StreamChunk 消费（llm_call.py 直读 chunk.stream_error），裸 LLMClient
    产原始 SSE 字符串，驱动 Agent 必崩（'str' object has no attribute 'stream_error'）——实测
    同 provider 换 model 即失败。snapshot 保 StreamChunk 语义、参数继承与 close 三分支（共享池
    close 为 no-op），与会话模型覆盖(resolver.resolve_session_client)同一路径。
    share_parent_pool: True 复用父连接池(生命周期同父); False 独占新池(生命周期自持, 由调用方
    finally close 归还) —— 判据见 needs_own_llm_client, 后台消费者必须 False。
    父为裸 LLMClient（探针场景）时才退回 create_llm_client。
    """
    shared_client = _parent_http_client(parent_llm) if share_parent_pool else None
    snapshot = getattr(parent_llm, "snapshot", None)
    if callable(snapshot):
        return snapshot(model_ref, shared_client=shared_client, inherit_missing=False, **env)
    from app.llm.client_sdk import create_llm_client
    _bare = create_llm_client(llm_model=model_ref, api_key=env["api_key"], shared_client=shared_client)
    _bare.context_length = env.get("context_length")  # 裸 LLMClient 无窗口属性, 挂 env 已解析值供子智能体裁剪赋值读 — 小欧 2026-12-21
    return _bare


__all__ = ["needs_own_llm_client", "derive_child_llm_client"]
