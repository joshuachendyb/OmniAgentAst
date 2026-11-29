# -*- coding: utf-8 -*-
"""plugin_loader — 插件 manifest/md 扫描与注册 — 小欧 2026-11-29

编辑历史:
  2026-11-28 - 小欧 - 新增插件扫描器：扫描 plugins_dir 下各子目录的 manifest.json，逐个委托 SubagentRegistry.load_from_manifest；
    单个非法 manifest 只 warning 不阻塞启动，目录不存在静默跳过；配置项缺省回落代码库根 plugins 目录
  2026-11-29 小欧 - 支持 md+YAML frontmatter 插件（对齐业界 Agent Skills/OpenCode）：无 manifest.json 时扫 *.md
"""
from pathlib import Path
from typing import List

from app.db.database import resolve_data_dir
from app.logger import logger
from app.tools.agent.subagent_config import get_subagent_registry

_PLUGINS_SUBDIR = "plugins"


def _plugins_dir() -> Path:
    """插件目录 — 数据目录唯一解析点派生 {data_dir}/plugins（OMNI_DATA_DIR 生效），与 db/assets/recycle_bin 同根 — 小欧 2026-11-28

    惰性解析(调用时才读 env)，不在导入期冻结；无独立 config 开关，遵循数据目录统一规范。
    """
    return resolve_data_dir() / _PLUGINS_SUBDIR


def load_plugins() -> List[str]:
    """扫描并注册全部合法插件，返回成功加载的 agent_id 列表 — 小欧 2026-11-28

    容错契约：单个定义非法由 SubagentRegistry 记 warning 并返回 None，本函数只跳过不抛；
    目录不存在（含配置未建目录）静默返回空列表，不阻塞启动。
    每个插件目录：优先 manifest.json（既有格式），否则扫 *.md（业界 Agent Skills / OpenCode 格式）。
    """
    root = _plugins_dir()
    if not root.is_dir():
        logger.info(f"[plugin_loader] 插件目录不存在，跳过: {root}")
        return []
    loaded: List[str] = []
    registry = get_subagent_registry()
    for plugin_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        manifest = plugin_dir / "manifest.json"
        if manifest.is_file():
            config = registry.load_from_manifest(str(manifest))
        else:
            config = None
            for md in sorted(plugin_dir.glob("*.md")):
                config = registry.load_from_markdown(str(md), plugin_dir.name)
                if config is not None:
                    break   # 一个插件目录只取第一个合法 md
        if config is not None:
            loaded.append(config.agent_id)
    return loaded


__all__ = ["load_plugins"]
