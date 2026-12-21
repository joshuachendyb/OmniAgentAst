# -*- coding: utf-8 -*-
# 编辑历史: 2026-12-19 小欧 - 新建: 后台任务契约前端镜像的唯一生成器(北京老陈授权本次代码生成);
#   真源 backend/app/services/task/task_constant.py, 只写 bgTaskContract.generated.ts 一个文件,
#   --check 模式只比对不写(过期退码 1) — 小欧-2026-12-19
# 编辑历史: 2026-12-20 小欧 - 增 SECONDARY_RUNTIME_KEYS/SECONDARY_RESULT_KEYS 导出(二级主槽由 SECONDARY_SCHEMA 派生)
# 编辑历史: 2026-12-21 小欧 - 增 TERTIARY_RUNTIME_KEYS/TERTIARY_RESULT_KEYS 导出(三级主槽由 TERTIARY_SCHEMA 派生) — 小欧-2026-12-21
"""gen-bg-task-contract: 从后端真源常量生成前端契约镜像(单文件)。

用法(在 frontend/ 或任意目录):
    python frontend/scripts/gen-bg-task-contract.py          # 生成/更新
    python frontend/scripts/gen-bg-task-contract.py --check  # 只校验是否过期

生成物: frontend/src/services/api/bgTaskContract.generated.ts
真源:   backend/app/services/task/task_constant.py (直接按文件加载, 不触发 task 包 __init__ 重依赖)
"""
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "backend" / "app" / "services" / "task" / "task_constant.py"
OUT = REPO / "frontend" / "src" / "services" / "api" / "bgTaskContract.generated.ts"


def load_source():
    spec = importlib.util.spec_from_file_location("task_constant_gen", SRC)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ts_literal(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def render(tc) -> str:
    kinds = list(tc.KINDS)
    runtime = {k: sorted(tc.RUNTIME_PAYLOAD_KEYS[k]) for k in kinds if k in tc.RUNTIME_PAYLOAD_KEYS}
    display = {k: sorted(tc.RUNTIME_DISPLAY_KEYS[k]) for k in kinds if k in tc.RUNTIME_DISPLAY_KEYS}
    result = {k: sorted(tc.RESULT_PAYLOAD_KEYS[k]) for k in kinds if k in tc.RESULT_PAYLOAD_KEYS}
    result_default = {k: list(v) for k, v in tc.RESULT_DEFAULT_KEYS.items()}
    result_names = dict(sorted(tc.RESULT_DEFAULT_NAMES.items()))
    secondary_runtime = {k: sorted(tc.SECONDARY_RUNTIME_KEYS[k]) for k in kinds if k in tc.SECONDARY_RUNTIME_KEYS}
    secondary_result = {k: sorted(tc.SECONDARY_RESULT_KEYS[k]) for k in kinds if k in tc.SECONDARY_RESULT_KEYS}
    tertiary_runtime = {k: sorted(tc.TERTIARY_RUNTIME_KEYS[k]) for k in kinds if k in tc.TERTIARY_RUNTIME_KEYS}
    tertiary_result = {k: sorted(tc.TERTIARY_RESULT_KEYS[k]) for k in kinds if k in tc.TERTIARY_RESULT_KEYS}
    return f"""// 自动生成文件，禁止手改。
// 真源: backend/app/services/task/task_constant.py
// 生成: python frontend/scripts/gen-bg-task-contract.py   (--check 只校验)
// 消费: frontend/src/services/api/bgTaskContract.ts 运行期对账
export const KINDS = {ts_literal(kinds)} as const;

export const RUNTIME_KEYS = {ts_literal(runtime)} as const;

export const RUNTIME_DISPLAY_KEYS = {ts_literal(display)} as const;

export const SECONDARY_RUNTIME_KEYS = {ts_literal(secondary_runtime)} as const;

export const SECONDARY_RESULT_KEYS = {ts_literal(secondary_result)} as const;

export const TERTIARY_RUNTIME_KEYS = {ts_literal(tertiary_runtime)} as const;

export const TERTIARY_RESULT_KEYS = {ts_literal(tertiary_result)} as const;

export const RESULT_PAYLOAD_KEYS = {ts_literal(result)} as const;

export const RESULT_DEFAULT_KEYS = {ts_literal(result_default)} as const;

export const RESULT_DEFAULT_NAMES = {ts_literal(result_names)} as const;

export const PUBLIC_TASK_ITEM_KEYS = {ts_literal(list(tc.PUBLIC_TASK_ITEM_KEYS))} as const;
"""


def main() -> int:
    check = "--check" in sys.argv[1:]
    text = render(load_source())
    if check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print(f"[gen-bg-task-contract] 过期: {OUT.relative_to(REPO)} 与真源不一致, 请重跑生成")
            print("[gen-bg-task-contract] 依赖常量: KINDS/RUNTIME_PAYLOAD_KEYS/RUNTIME_DISPLAY_KEYS/"
                  "SECONDARY_RUNTIME_KEYS/SECONDARY_RESULT_KEYS/TERTIARY_RUNTIME_KEYS/TERTIARY_RESULT_KEYS/RESULT_PAYLOAD_KEYS/"
                  "RESULT_DEFAULT_KEYS/RESULT_DEFAULT_NAMES/PUBLIC_TASK_ITEM_KEYS"
                  " (见 task_constant.py 顶部生成依赖注释)")
            return 1
        print("[gen-bg-task-contract] 最新, 无差异")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"[gen-bg-task-contract] 已生成 {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
