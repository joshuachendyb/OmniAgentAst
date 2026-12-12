# -*- coding: utf-8 -*-
"""Check configuration keys against registry, template, real config, and `.get` reads.

编辑历史:
  2026-12-11 小欧 - 新建: 配置键三方对账(registry/模板/真实配置/.get 读取) — 小欧-2026-12-11
  2026-12-11 小欧 - 三堂会审整改: 消除自证循环(别名接收者追踪+动态键前缀检查+解析失败计失败+
    真实配置缺键降为告警+tool_lists 常量漂移校验+不引私有函数) — 小欧-2026-12-11
  2026-12-12 小欧 - 默认值三方比对(registry vs 模板)+refs 子键字面量扫查+别名不动点追踪+冻结态模板路径订正 — 小欧-2026-12-12
"""
from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_code_root, get_config_path, get_frozen_dir  # noqa: E402
from app.services.model.config_helpers import read_yaml_config  # noqa: E402
from app.services.settings.settings_registry import REGISTRY_INDEX  # noqa: E402
from app.tools.tool_constants import (  # noqa: E402
    DELETE_PATH_TOOLS,
    DUAL_PATH_TOOLS,
    READ_PATH_TOOLS,
    WRITE_PATH_TOOLS,
)

# 整节读取(按子键消费)不逐键登记 — 小欧-2026-12-11
GET_EXEMPTIONS: Dict[str, str] = {
    "ai": "provider section; dynamic provider keys are not individually registered",
    "media": "media section; registered child keys are checked separately",
    "tuning.refs": "refs section; registered ratios are checked separately",
}

# 默认值可合法不一致(模板占位/部署端口), 逐键注明(2026-12-12 小欧) — 其余键 registry 默认必须与模板字面量一致
DEFAULT_DIFF_EXEMPTIONS: Dict[str, str] = {
    "security.hitl.shell_readonly_prefixes": "template ships empty placeholder; real config supplies the prefix list",
    "network.cors_origins": "template ships deployment port 2000; registry default is the vite dev port 5173",
}

# 键可合法缺席于模板(值由运行时注入/常量真源供给), 逐键注明 — 小欧-2026-12-11
TEMPLATE_EXEMPTIONS: Dict[str, str] = {
    "ai.model_ref": "model service injects current model when no static template value exists",
    "config_path": "runtime readonly value injected by settings service",
    "version": "runtime readonly value injected by settings service",
    "paths.database": "runtime readonly value injected by settings service",
    "paths.download": "runtime readonly value injected by settings service",
    "paths.logs": "runtime readonly value injected by settings service",
    "paths.omniagent_md": "runtime readonly value injected by settings service",
    "paths.project_root": "runtime readonly value injected by settings service",
    "paths.record_conv": "runtime readonly value injected by settings service",
    "paths.record_tool": "runtime readonly value injected by settings service",
    # 以下为三堂会审整改定案: 模板故意不落字面量, 避免与常量真源双写漂移(2026-12-11 小欧)
    "media.video_inline_limit_mb": "default follows attachment-size source constant, not hardcoded in template",
    "media.audio_inline_limit_mb": "default follows attachment-size source constant, not hardcoded in template",
    "media.public_image_upload_url": "default from app.constants, template keeps commented example",
    "media.public_image_proxy": "default from app.constants, template keeps commented example",
    "security.hitl.tool_lists.read": "readonly display from tool_constants, intentionally absent from template",
    "security.hitl.tool_lists.write": "readonly display from tool_constants, intentionally absent from template",
    "security.hitl.tool_lists.delete": "readonly display from tool_constants, intentionally absent from template",
    "security.hitl.tool_lists.dual": "readonly display from tool_constants, intentionally absent from template",
}

REMOVED_CONFIG_KEYS = {
    "agent.max_concurrent_tasks",
    "tuning.agent.plugins_dir",
    "tuning.concurrency.shell_max_background",
}

# 局部变量别名追踪: 变量名/属性名 -> 接收者种类 — 小欧-2026-12-11
RECEIVER_FACTORIES: Dict[str, str] = {
    "get_config": "config",
    "media_config": "media",
    "_media_config": "media",
    "_get_cfg": "ai",
}

TOOL_LIST_SOURCES: Dict[str, Any] = {
    "security.hitl.tool_lists.read": READ_PATH_TOOLS,
    "security.hitl.tool_lists.write": WRITE_PATH_TOOLS,
    "security.hitl.tool_lists.delete": DELETE_PATH_TOOLS,
    "security.hitl.tool_lists.dual": DUAL_PATH_TOOLS,
}


@dataclass(frozen=True)
class GetCall:
    path: Path
    line: int
    key: str  # 动态 f-string 键时为字面量前缀(以 . 结尾)
    kind: str  # config | media | ai
    dynamic: bool = False


def _flatten_config(data: Any, prefix: str = "") -> Dict[str, Any]:
    flat: Dict[str, Any] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            name = str(key)
            path = f"{prefix}.{name}" if prefix else name
            flat.update(_flatten_config(value, path))
    else:
        flat[prefix] = data
    return flat


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    loaded = read_yaml_config(path)
    return loaded if isinstance(loaded, dict) else {}


def _unparse(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _factory_kind(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Name):
            return RECEIVER_FACTORIES.get(node.func.id)
        if isinstance(node.func, ast.Attribute):
            return RECEIVER_FACTORIES.get(node.func.attr)
    return None


def _collect_aliases(tree: ast.AST) -> Dict[str, str]:
    # 2026-12-12 小欧 - 不动点追踪: 别名链(a=b 别名接收者)迭代到稳定, 不再只追一层
    aliases: Dict[str, str] = {}
    for _pass in range(8):
        changed = False
        for node in ast.walk(tree):
            targets: List[ast.AST] = []
            value: Optional[ast.AST] = None
            if isinstance(node, ast.Assign):
                targets = list(node.targets)
                value = node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets = [node.target]
                value = node.value
            if value is None:
                continue
            kind = _factory_kind(value) or aliases.get(_unparse(value))
            if kind is None:
                continue
            for target in targets:
                name = _unparse(target)
                if name and aliases.get(name) != kind:
                    aliases[name] = kind
                    changed = True
        if not changed:
            break
    return aliases


def _receiver_kind(receiver: ast.AST, aliases: Dict[str, str]) -> Optional[str]:
    kind = _factory_kind(receiver)
    if kind is not None:
        return kind
    return aliases.get(_unparse(receiver))


def _literal_prefix(node: ast.AST) -> Optional[str]:
    """f-string 动态键取字面量前缀(首个格式化段之前) — 小欧-2026-12-11"""
    if not isinstance(node, ast.JoinedStr):
        return None
    parts: List[str] = []
    for value in node.values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            parts.append(value.value)
        else:
            break
    prefix = "".join(parts)
    return prefix or None


def scan_get_calls(app_dir: Path) -> tuple[List[GetCall], List[str]]:
    calls: List[GetCall] = []
    errors: List[str] = []
    for path in sorted(app_dir.rglob("*.py")):
        try:
            source = path.read_text(encoding="utf-8-sig")  # 容忍源码 BOM(解释器同口径), 其余解码错误仍计失败
            tree = ast.parse(source)
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            # 2026-12-11 小欧 三堂会审整改: 解析失败计失败, 不再静默跳过造成假绿
            errors.append(f"unparseable: {path.relative_to(BACKEND_ROOT)}: {exc}")
            continue
        aliases = _collect_aliases(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Attribute) or node.func.attr != "get":
                continue
            if not node.args:
                continue
            kind = _receiver_kind(node.func.value, aliases)
            if kind is None:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                calls.append(GetCall(path, node.lineno, arg.value, kind))
            else:
                prefix = _literal_prefix(arg)
                if prefix:
                    calls.append(GetCall(path, node.lineno, prefix, kind, dynamic=True))
    return calls, errors


def scan_ratio_literal_keys(app_root: Path) -> set:
    """扫查 _ratio_of(cfg, "子键") 字面量调用, 返回子键集合(2026-12-12 小欧)。"""
    keys: set = set()
    for path in sorted(app_root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"), filename=str(path))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "_ratio_of" and len(node.args) >= 2
                    and isinstance(node.args[1], ast.Constant)
                    and isinstance(node.args[1].value, str)):
                keys.add(node.args[1].value)
    return keys


def check_config_registry(
    real_config_path: Optional[Path] = None,
) -> tuple[List[str], List[str]]:
    code_root = Path(get_code_root())
    frozen_dir = get_frozen_dir()
    # 2026-12-12 小欧 - 冻结态模板落 exe 同级(run_server._deploy_resources), 非 frozen/backend/; 开发态在代码根 backend/ 下
    template_path = (frozen_dir / "config.yaml.example") if frozen_dir else (code_root / "backend" / "config.yaml.example")
    actual_config_path = real_config_path or Path(get_config_path())

    registry_keys = set(REGISTRY_INDEX)
    template_flat = _flatten_config(_load_yaml(template_path))
    template_keys = set(template_flat)
    real_keys = set(_flatten_config(_load_yaml(actual_config_path)))
    failures: List[str] = []
    warnings: List[str] = []

    for key in sorted(registry_keys - template_keys - set(TEMPLATE_EXEMPTIONS)):
        failures.append(f"registry key missing from template: {key}")
    # 真实配置缺键走 registry/常量缺省是合法态(本机未落盘而已), 降为告警;
    # 2026-12-11 小欧 三堂会审整改: 不再用 40+ 豁免清单掩盖, 仅旧键残留仍计失败(迁移门禁)
    for key in sorted(registry_keys - real_keys):
        warnings.append(f"registry key absent from real config (default applies): {key}")
    for key in sorted(template_keys - registry_keys - set(TEMPLATE_EXEMPTIONS)):
        if key.startswith("ai."):
            continue
        failures.append(f"template key missing from registry: {key}")
    for key in sorted(REMOVED_CONFIG_KEYS & (registry_keys | template_keys)):
        failures.append(f"removed key still registered/templated: {key}")
    for key in sorted(REMOVED_CONFIG_KEYS & real_keys):
        failures.append(f"removed key still present in real config, migrate it: {key}")

    # tool_lists 漂移校验: registry 默认与模板字面量(如有)必须与判定常量逐字一致 — 小欧-2026-12-11
    for key, tools in TOOL_LIST_SOURCES.items():
        expected = ", ".join(sorted(tools))
        actual_default = REGISTRY_INDEX[key]["default"] if key in REGISTRY_INDEX else None
        if actual_default != expected:
            failures.append(f"tool_list registry default drifted from constants: {key}")
        if key in template_flat and template_flat[key] != expected:
            failures.append(f"tool_list template literal drifted from constants: {key}")

    # 默认值漂移校验(2026-12-12 小欧): registry 默认与模板字面量(归一数值/空容器后)必须一致, 豁免清单逐键注明
    def _norm(v: Any) -> Any:
        if isinstance(v, float) and v.is_integer():
            return int(v)
        if isinstance(v, (list, tuple)) and not v:
            return ""
        return v.strip() if isinstance(v, str) else v

    for key in sorted(registry_keys & template_keys - set(DEFAULT_DIFF_EXEMPTIONS)):
        if _norm(REGISTRY_INDEX[key].get("default")) != _norm(template_flat[key]):
            failures.append(
                f"default drifted registry={REGISTRY_INDEX[key].get('default')!r} template={template_flat[key]!r}: {key}")

    # refs 子键字面量扫查(2026-12-12 小欧): _ratio_of(cfg, "子键") 须与 registry tuning.refs.* 键集对账, 字符串间接读取不再成盲区
    refs_used = scan_ratio_literal_keys(BACKEND_ROOT / "app")
    refs_registered = {k[len("tuning.refs."):] for k in registry_keys if k.startswith("tuning.refs.")}
    for sub in sorted(refs_used - refs_registered):
        failures.append(f"_ratio_of literal not registered: tuning.refs.{sub}")
    for sub in sorted(refs_registered - refs_used):
        failures.append(f"registered tuning.refs key never read via _ratio_of: tuning.refs.{sub}")

    scanned_calls, parse_errors = scan_get_calls(BACKEND_ROOT / "app")
    failures.extend(parse_errors)
    # ai 动态域唯一合法来源是模板/真实配置(provider 名不可枚举); 其余接收者一律对 registry 严查,
    # 不再用 registry∪template∪real 自证 — 小欧-2026-12-11
    ai_known_keys = {k for k in (template_keys | real_keys) if k.startswith("ai.")}
    for call in scanned_calls:
        location = f"{call.path.relative_to(BACKEND_ROOT)}:{call.line}"
        if call.dynamic:
            prefix = call.key.rstrip(".")
            pool = ai_known_keys if call.kind == "ai" else registry_keys
            if not any(k.startswith(prefix) for k in pool):
                failures.append(f"dynamic get key prefix missing from registry: {location} {call.key}")
            continue
        key = call.key
        if key in REMOVED_CONFIG_KEYS:
            failures.append(f"removed key still read: {location} {key}")
            continue
        if key in GET_EXEMPTIONS:
            continue
        if call.kind == "config":
            if key not in registry_keys:
                failures.append(f"get_config key missing from registry: {location} {key}")
        elif call.kind == "media":
            if f"media.{key}" not in registry_keys and key not in registry_keys:
                failures.append(f"media config key missing from registry: {location} {key}")
        elif call.kind == "ai":
            if f"ai.{key}" not in ai_known_keys and key not in ai_known_keys:
                failures.append(f"ai config key missing from template/real: {location} {key}")

    print(f"scanned_get_calls={len(scanned_calls)} parse_errors={len(parse_errors)}")
    print(f"registry_keys={len(registry_keys)} template_keys={len(template_keys)} real_keys={len(real_keys)}")
    print(f"template={template_path}")
    print(f"real_config={actual_config_path}")
    for warning in warnings:
        print(f"WARN: {warning}")
    return failures, warnings


def main() -> int:
    failures, _warnings = check_config_registry()
    if failures:
        print("\n".join(failures))
        print(f"FAILED: {len(failures)} issue(s)")
        return 1
    print("OK: registry / template / .get reads are aligned (real-config absences are warnings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
