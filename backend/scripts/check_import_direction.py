# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-20 小欧 - 新建: 依赖方向门禁(只减不增白名单) — agent 层禁直连 chat 编排/存储层,
#   task 层禁直连 agent 内核; 存量豁免逐条登记, 新增违规即失败。纯标准库 AST 扫描, 零新依赖。
"""
check_import_direction — 跨层依赖方向门禁

规则(方向单向):
  - app/services/agent/** 不得 import app.services.chat.*(除白名单)
  - app/services/task/** 不得 import app.services.agent.*(除白名单)
白名单只减不增: 存量豁免逐条登记在 ALLOWLIST; 修复一条删一条, 禁新增条目。
运行: python scripts/check_import_direction.py(退出码 0=通过, 1=有新增违规)
"""
import ast
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent

# (相对 services 的文件路径, 被导入模块) — 存量豁免, 只减不增
ALLOWLIST = {
    # agent→chat: 历史取数单源与 Journal sink(生产链路已注入的共享口, 非编排依赖)
    ("agent/agent_runner.py", "app.services.chat.history_loader"),
    ("agent/agent_runner.py", "app.services.chat.stream_event_journal"),
    ("agent/compaction/final_summary.py", "app.services.chat.history_loader"),
    # agent→chat: 子代理收尾直连存储与通知(既有债务, 待收尾轮次迁 db_ops 后删除)
    ("agent/subagent_runner.py", "app.services.chat.storage"),
    ("agent/subagent_runner.py", "app.services.chat.background_notifier"),
    # task→agent: 状态表与步骤对象的既有单源引用
    ("task/task_registry.py", "app.services.agent.steps"),
    ("task/task_runtime.py", "app.services.agent.status_table"),
}

ZONES = [
    ("agent", "app.services.chat."),
    ("task", "app.services.agent."),
]


def imports_of(py: Path):
    tree = ast.parse(py.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            yield node.module
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name


def main() -> int:
    services = BACKEND / "app" / "services"
    violations = []
    for zone, forbidden in ZONES:
        for py in sorted((services / zone).rglob("*.py")):
            rel = py.relative_to(services).as_posix()
            for mod in imports_of(py):
                if mod.startswith(forbidden) and (rel, mod) not in ALLOWLIST:
                    violations.append(f"{rel} -> {mod}")
    if violations:
        print("[FAIL] 新增跨层依赖违规(白名单只减不增, 新增条目须先迁层):")
        for v in violations:
            print(f"  {v}")
        return 1
    print(f"[OK] 依赖方向门禁通过(豁免 {len(ALLOWLIST)} 条存量, 只减不增)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
