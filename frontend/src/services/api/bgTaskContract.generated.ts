// 自动生成文件，禁止手改。
// 真源: backend/app/services/task/task_constant.py
// 生成: python frontend/scripts/gen-bg-task-contract.py   (--check 只校验)
// 消费: frontend/src/services/api/bgTaskContract.ts 运行期对账
export const KINDS = [
  "chat",
  "shell",
  "delegate"
] as const;

export const RUNTIME_KEYS = {
  "shell": [
    "exit_code",
    "output_bytes",
    "sampled_lines",
    "tail",
    "truncated"
  ],
  "delegate": [
    "llm_call_count",
    "status"
  ]
} as const;

export const RUNTIME_DISPLAY_KEYS = {
  "shell": [
    "exit_code",
    "output_bytes",
    "sampled_lines",
    "tail"
  ],
  "delegate": [
    "llm_call_count"
  ]
} as const;

export const SECONDARY_RUNTIME_KEYS = {
  "delegate": [
    "current",
    "tool_calls",
    "tool_chain"
  ]
} as const;

export const SECONDARY_RESULT_KEYS = {
  "delegate": [
    "artifacts"
  ]
} as const;

export const TERTIARY_RUNTIME_KEYS = {
  "delegate": [
    "latest_step",
    "step_count"
  ]
} as const;

export const TERTIARY_RESULT_KEYS = {
  "delegate": [
    "final_summary",
    "step_count"
  ]
} as const;

export const RESULT_PAYLOAD_KEYS = {
  "chat": [
    "ref",
    "summary"
  ],
  "shell": [
    "detail",
    "duration",
    "exit_meaning",
    "output",
    "ref",
    "status",
    "summary"
  ],
  "delegate": [
    "error_type",
    "summary"
  ]
} as const;

export const RESULT_DEFAULT_KEYS = {
  "chat": [
    "ref",
    "summary"
  ],
  "shell": [
    "ref",
    "summary"
  ],
  "delegate": [
    "summary"
  ]
} as const;

export const RESULT_DEFAULT_NAMES = {
  "ref": "输出文件",
  "summary": "摘要"
} as const;

export const PUBLIC_TASK_ITEM_KEYS = [
  "task_id",
  "kind",
  "owner_task_id",
  "session_id",
  "label",
  "state",
  "reason",
  "started_at_iso",
  "finished_at_iso",
  "result",
  "secondary",
  "tertiary"
] as const;
