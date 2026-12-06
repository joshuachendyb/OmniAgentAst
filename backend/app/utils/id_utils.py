# -*- coding: utf-8 -*-
"""
id_utils — ID 生成公用函数

抽自 task_db.add_operation 与 operation_recorder.record_operation 的 op-{hex} 生成（DRY）— 小欧 2026-07-16
复用优先: 全仓 operation_id 统一由此生成, 禁止各处再写 f"op-{uuid4().hex}"
2026-12-06 小欧 - 新增 generate_prefixed_id: 新代码的前缀 ID 唯一生成器(默认 12 hex=48bit),
  按《[13] ID 命名规范》在函数内校验前缀与位宽; 存量 op-/bgsh_/d-/sub-/task- 是对外契约,
  保持原样, 不迁移不改名。
"""
import re
from uuid import uuid4

_DEFAULT_HEX_LEN = 12
_MIN_HEX_LEN = 8
_MAX_HEX_LEN = 32
_PREFIX_RE = re.compile(r"[a-z][a-z0-9]*")


def generate_operation_id() -> str:
    """生成统一格式 op-{hex}, 全链路文件/任务操作 ID 同源 — 小欧 2026-07-16"""
    return f"op-{uuid4().hex}"


def generate_prefixed_id(prefix: str, hex_len: int = _DEFAULT_HEX_LEN) -> str:
    """生成 <prefix>_<hex> 格式 ID, 新代码统一入口 — 小欧-2026-12-06

    约束(见《[13] ID 命名规范》):
      - prefix: 小写语义前缀(完整词, 不用单字母), 只允许 [a-z][a-z0-9]*
      - hex_len: 随机 hex 位数, 范围 8~32; 默认 12(48bit);
        8 仅限纯内部短生命周期值, 32 用于安全相关/长期持久化
    存量 ID(op-/bgsh_/d-/sub-/task-)是对外契约, 不走本函数、不重命名。
    """
    if not isinstance(prefix, str) or not _PREFIX_RE.fullmatch(prefix):
        raise ValueError(f"非法 ID 前缀: {prefix!r} (须小写字母开头, 只含 a-z0-9)")
    if not _MIN_HEX_LEN <= hex_len <= _MAX_HEX_LEN:
        raise ValueError(f"非法 hex 位宽: {hex_len} (允许 {_MIN_HEX_LEN}~{_MAX_HEX_LEN})")
    return f"{prefix}_{uuid4().hex[:hex_len]}"
