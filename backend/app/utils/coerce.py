# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-12 小欧 - 新建: 配置数值归一单源助手(收口配额三处拷贝, 非有限/布尔/小数防御), 供任务配额与 shell 并发上限复用 — 小欧-2026-12-12
"""配置数值归一助手 — 小欧 2026-12-12

单一真源, 供配额/上限类配置读取复用(FUNCTIONS.md 已登记)。
"""
import math
from typing import Any


def coerce_nonneg_int(value: Any, default: int) -> int:
    """归一为非负整数(小欧 2026-12-12): None/bool/非有限/小数/非数字回落 default。

    防御输入面: 配置文件可被手写为 .inf/true/小数, 任一异常形态不得击穿导入期/运行期。
    """
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, float) and not math.isfinite(value):
        return default
    try:
        ivalue = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if isinstance(value, float) and value != ivalue:
        return default
    return max(0, ivalue)
