# opencli 适配器是否需要 callTextForTask 的评估说明 - 小欧 - 2026-12-15

> 文档名称：[27]opencli适配器是否需要callTextForTask的评估说明-小欧-2026-12-15
> 编写人：小欧
> 创建时间：2026-12-15 18:13:49
> 文档性质：评估说明（回答"opencli 是否应补 callTextForTask"以及"现状与新增哪种不违反 10 大规范"）

## 一、背景与问题

纯文本任务（如压缩摘要）统一经 `call_llm_text_task` 发起。opencli 网关的 Responses 原生模型（`muse-*`、`subq-savant-*`）的端点不是 Chat Completions，而是 `/responses`。由此提出两个问题：

1. `OpenCliAdapter` 未覆写 `callTextForTask` 钩子，具体是什么含义？
2. 若给 opencli 补一个 `callTextForTask`，能否"不再走下面那条绕一大圈的通用链"，从而更简单？两种写法哪种不违反代码 10 大规范？

## 二、callTextForTask 机制说明

### 2.1 钩子的定义与语义

`callTextForTask` 定义在适配基类 `ProviderAdapter`（`backend/app/llm/adapters/base.py:88-95`），是一个"纯文本任务定制调用约定"钩子，默认实现：

```
async def callTextForTask(client, messages) -> Optional[str]:
    return None
```

返回值的语义是二分的：

- 返回 `str`：适配器**接管**本次纯文本调用，由它按本 provider 的约定发起并返回正文；
- 返回 `None`：适配器**不接管**，调用方走通用路径。

### 2.2 分发过程

`call_llm_text_task`（`backend/app/services/agent/llm_call.py:495`）开头的分发逻辑（`:511-521`）：

1. 由任务模型快照解析 provider，取到对应适配器实例；
2. 调 `_adapter.callTextForTask(_lc, feed)`；
3. 返回值非 `None` 则直接采用；为 `None` 则往下走 `call_llm_with_fallback` 通用链。

`OpenCliAdapter`（`backend/app/llm/adapters/opencli.py`）全文未覆写该方法，故命中基类默认，返回 `None`，即"不接管、走通用路径"。这就是"没覆写 → 返回 None → 不接管"的准确含义。

### 2.3 关键澄清：钩子不是"绕过绕圈"，而是"换调用参数形态"的旁路

以 zen 的真实实现为参照（`backend/app/llm/adapters/opencodeZen.py:194-228`），其 `callTextForTask` 内部调用的是 `client.request(messages=..., tools=GATE_STUBS)`，仍走 BaseAIService → client_sdk → `_adapt_request`。连接池、超时、端点选择、Responses 响应解析全部复用既有机制，钩子本身只做一件事：**塞一对假 bash/read 工具以通过门禁第③条**。

也就是说，`callTextForTask` 解决的从来不是"协议差异"，而是"通用路径的调用参数形态不对"这类**调用约定差异**。

## 三、zen 为何必须有它

zen 免费层门禁要求请求体 `tools` 同时含 `bash` 与 `read`。而纯文本任务 `openai_tools=None`，请求体没有 `tools`，直接触发 403。FC 主循环不受影响，是因为它经 `get_openai_tools()` 走别名映射，对外名恰为 `bash`/`read`；摘要路径整条映射链被绕过。

所以 zen 必须有一个旁路，用带工具参数形态的调用补上第③条。其余三条（UA、session 头、`stream:true`）分别由客户端构造期的静态头与 `ensure_gate_body` 保证，钩子只碰这一条差异。

结论：**zen 写钩子成立，是因为它确有"调用约定差异"；且它写法克制——只调 `client.request`，不重写协议栈。**

## 四、opencli 的实际差异是"协议差异"，已被 adapter 自动兜住

opencli 网关没有 zen 那类"tools 必须含 bash/read"的门禁。它与通用路径的差异只在协议层，且已由以下三处自动、透明处理：

1. `OpenCliAdapter.endpoint_for`（`opencli.py:217-219`）：`muse-*`、`subq-savant-*` 前缀命中返回 `/responses`，其余 `/chat/completions`；
2. `OpenCliAdapter.to_responses_body`（`opencli.py:222`）：把 Chat 请求体完整转换为 Responses `input`；
3. `client_sdk._adapt_request`（`backend/app/llm/client_sdk.py:507-521`）：协议判定单点，`_is_responses = _endpoint.endswith("/responses")`，命中即调 `to_responses_body`；流式响应侧再由 `_responses_completed_eval` / `_fold_emit_delta`（`client_sdk.py:717-757`）折叠为 Chat 形帧，上层解析链一字不改。

这三处与 `callTextForTask` 无任何关系。opencli 不存在"调用约定差异"，因此**没有必须写钩子的理由**。

## 五、两条路径的层数与能力对比

| 路径 | 经过的层与能力 |
|---|---|
| 现状（opencli 不覆写，走通用链） | `call_llm_text_task` → `call_llm_with_fallback`（L1/L2 重试 + FC 降级）→ `call_llm_stream`（D 态限速冷却 + 取消信号 + 流解析）→ `client_sdk.request_stream`（超时 + 连接池 + 协议判定 + Responses 折叠）→ `_adapt_request` |
| 若 opencli 学 zen 写钩子 | `call_llm_text_task` → `callTextForTask` → `client.request`（非流式）→ `_adapt_request` |

后者函数调用层数更少，但少掉的层不是废层，而是 **L1/L2 重试、FC 降级、D 态限速冷却、取消信号、流式处理**——zen 注释亦明言"本方法只调一次，不写重试"（`opencodeZen.py:212`）。即：以**丢掉健壮性**换取"调用层数少"。

## 六、规范评估：现状合规，硬加反而违规

### 6.1 现状（不覆写）符合 10 大规范

- **DRY**：协议差异只写在 adapter 的 `endpoint_for`/`to_responses_body`/`ensure_gate_body`，网络与重试只在 `llm_call` + `client_sdk`，各一处。
- **SRP**：纯文本入口、重试降级、流解析、协议转换各司其职。
- **OCP**：muse/subq 新版本仅需改 `_RESPONSES_NATIVE_PREFIXES` 常量（`opencli.py:25`）。
- **KISS-DIRECT**：调用方完全协议无关，一行 `call_llm_text_task` 取正文。

### 6.2 给 opencli 硬加 callTextForTask 反而违反

- **DRY**：要拿全量正文，钩子内需自行处理 Responses 非流式响应解析——`_responses_completed_eval`/`_fold_emit_delta` 那套状态机要么重写、要么再调 `request`，等于把协议栈折腾第二遍。
- **YAGNI**：opencli 不存在"缺 tools 过不了门禁"的需求，为不存在的问题加旁路。
- **KISS-DIRECT 的反面**：看似"钩子一把梭很直"，实则多维护一条与主链并行的请求路径，任何 Responses 补丁都要改两处——假直、真绕。
- **禁止 backward**：主链与摘要两套发起方式并行，新旧混杂。
- **退化**：摘要这类可能撞限流的场景，恰好丢掉 L2 重试与取消，属功能退化。

## 七、结论与将来触发条件

**结论：opencli 不需要、也不应新增 `callTextForTask`。** 现状（不覆写 → 基类返回 `None` → 走通用链）是最省、最稳、最符合 DRY/SRP/KISS 的做法；opencli 只有协议差异，而协议差异已被 adapter 三个钩子与 `_adapt_request` 单点自动兜住。

**唯一需要补钩子的情形**：将来某 opencli 模型要求纯文本调用必须携带特定 body 形态（类似 zen 的门禁），才写钩子；且写法照 zen——只调 `client.request`、不重写协议栈。

---

编写人：小欧　2026-12-15 18:13:49
