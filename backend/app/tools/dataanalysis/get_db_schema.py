# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
"""
get_db_schema — 获取数据库结构元数据
【2026-06-22 小健】从 database_tools.py 拆分为独立文件
编辑历史:
# 2026-07-24 - 小欧 - table_names[:5] → GET_DB_SCHEMA_OUTPARM_LIMIT_TABLES(魔数→命名常量)
# 2026-07-26 - 小欧 - 迁移: sql_error_hint导入从tool_constants改为file_path_checker(配合函数迁移)
# 2026-07-31 - 小欧 - Bug⑨⑩⑰修复: postgres默认schema test→public(新增_resolve_schema); mysql/pg列/索引查询按schema过滤防跨库同名表错列; sqlite表名正则改Unicode单词字符支持中文表名 | py_compile ✓
# 2026-08-13 - 小欧 - A5职责拆分: sql_error_hint 导入源从 app.tools.validate.file_path_checker 改为 app.tools.toolhelper.error_hints
# 2026-10-12 小欧 - tool_zh改短名词: 获取结构→取表结构
# 2026-10-17 小欧 - 接入 path_utils.check_path_four_level 四级合法性总入口(sqlite 文件路径用 EXISTS, 未传 path 则跳过)
"""
# 【铁规】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
# 2026-12-08 小欧 - Phase3: summary 去重复 detail/metrics

import fnmatch
import re
import sqlite3
import time as _time_mod
from typing import (  # 2026-07-31 小欧: 移除未使用 Any, Union, Literal; Dict 实际仍在使用(List[Dict]/-> Dict), 已恢复
    Dict,
    List,
    Optional,
)

from app.tools.tool_constants import (
    ERR_DB_CONNECTION,
    ERR_DOC_DB_TABLE_NOT_FOUND,
    ERR_SCHEMA_FAILED,
    ERR_SQL_EXEC,
    GET_DB_SCHEMA_OUTPARM_LIMIT_TABLES,
)
from app.tools.tool_fc_helper import _close_connection, _get_connection
from app.tools.tool_response import build_error, build_success
from app.tools.toolhelper.error_hints import sql_error_hint
from app.utils.path_utils import (  # 2026-10-17 小欧 - 路径四级合法性总入口
    OpCategory,
    check_path_four_level,
)


def _resolve_schema(conn, connection_type: str, db_name: Optional[str]) -> Optional[str]:
    """解析有效schema/库名 — 小欧 2026-07-31 Bug⑨⑩修复
       postgres默认schema为public(原硬编码"test"导致查空); mysql未传db_name时取连接当前库DATABASE()
    """
    if connection_type == "postgresql":
        return db_name or "public"
    if connection_type == "mysql":
        if db_name:
            return db_name
        from sqlalchemy import text
        return conn.execute(text("SELECT DATABASE()")).scalar()
    return None


def _get_tables(conn, connection_type: str, db_name: Optional[str]) -> List[str]:
    """获取表列表(2路SQL) — 小沈 2026-05-25 — 小欧 2026-07-31 Bug⑨ 修正postgres默认schema为public"""
    if connection_type in ("mysql", "postgresql"):
        from sqlalchemy import text
        schema = _resolve_schema(conn, connection_type, db_name)
        if not schema:
            return []
        result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = :db_name"), {"db_name": schema})
        return [row[0] for row in result.fetchall()]
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    return [row[0] for row in cursor.fetchall()]


def _get_columns(conn, connection_type: str, table_name: str, schema: Optional[str] = None) -> List[Dict]:
    """获取列信息(2路SQL) — 小沈 2026-05-25 — 小欧 2026-06-24 修复SQL注入 — 小欧 2026-07-31 Bug⑩ 加schema过滤防跨库同名表错列"""
    if connection_type == "mysql":
        from sqlalchemy import text
        if not schema:
            return []
        result = conn.execute(text("SELECT column_name, data_type, is_nullable, column_key, column_default FROM information_schema.columns WHERE table_name=:t AND table_schema=:s"), {"t": table_name, "s": schema})
        return [{"name": r[0], "type": r[1], "nullable": r[2] == "YES", "pk": r[3] == "PRI", "default": r[4]} for r in result]
    if connection_type == "postgresql":
        from sqlalchemy import text
        if not schema:
            return []
        result = conn.execute(text("SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns WHERE table_name=:t AND table_schema=:s"), {"t": table_name, "s": schema})
        return [{"name": r[0], "type": r[1], "nullable": r[2] == "YES", "pk": False, "default": r[3]} for r in result]
    if not re.match(r'^[\w]+$', table_name):  # 2026-07-31 小欧: Bug⑰ \w含Unicode中文, 支持中文表名(原仅[a-zA-Z0-9_])
        return []
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info('{table_name}')")
    return [{"name": r[1], "type": r[2], "nullable": not r[3], "default": r[4], "pk": bool(r[5])} for r in cursor.fetchall()]


def _get_indexes(conn, connection_type: str, table_name: str, schema: Optional[str] = None) -> List[Dict]:
    """获取索引信息(2路SQL) — 小沈 2026-05-25 — 小欧 2026-06-24 修复SQL注入 — 小欧 2026-07-31 Bug⑩ 加schema过滤防跨库同名表错索引"""
    if connection_type == "mysql":
        from sqlalchemy import text
        if not schema:
            return []
        result = conn.execute(text("SELECT index_name, non_unique FROM information_schema.statistics WHERE table_name=:t AND table_schema=:s GROUP BY index_name, non_unique"), {"t": table_name, "s": schema})
        return [{"name": r[0], "unique": not bool(r[1])} for r in result]
    if connection_type == "postgresql":
        from sqlalchemy import text
        if not schema:
            return []
        result = conn.execute(text("SELECT indexname, indexdef FROM pg_indexes WHERE tablename=:t AND schemaname=:s"), {"t": table_name, "s": schema})
        return [{"name": r[0], "unique": "UNIQUE" in r[1].upper(), "definition": r[1]} for r in result]
    if not re.match(r'^[\w]+$', table_name):  # 2026-07-31 小欧: Bug⑰
        return []
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA index_list('{table_name}')")
    return [{"name": r[1], "unique": bool(r[2])} for r in cursor.fetchall()]


def _filter_tables(tables: List[str], table_name: Optional[str], filter_pattern: Optional[str]) -> List[str]:
    """表名过滤:精确匹配优先,fnmatch降级 — 小沈 2026-05-25 — 小健 2026-06-22 移除截断"""
    if table_name:
        tables = [t for t in tables if t == table_name]
        if not tables:
            return []
    elif filter_pattern:
        pat = filter_pattern.replace("%", "*").replace("_", "?")
        tables = [t for t in tables if fnmatch.fnmatch(t.lower(), pat.lower())]
    return tables


def _build_get_db_schema_llm_data(exec_code, duration_ms, total_tables=0, table_names=None,
                                    err_code="", detail="", hint="",
                                    connection_type="", path="", db_name="", table_name="", filter_pattern=""):
    """get_db_schema的llm_data构建函数 — 小健 2026-06-22 — 小欧 2026-07-05 新增user_params"""
    table_names = table_names or []
    _act_params = {}
    if connection_type:
        _act_params["connection_type"] = connection_type
    if path:
        _act_params["path"] = path
    if db_name:
        _act_params["db_name"] = db_name
    if table_name:
        _act_params["table_name"] = table_name
    if filter_pattern:
        _act_params["filter_pattern"] = filter_pattern
    _target = path or db_name or "database"
    if exec_code == "error":
        return {
            "summary": f"取结构{_target}，失败",
            "action": {"tool": "get_db_schema", "tool_zh": "取表结构", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": err_code or ERR_DB_CONNECTION, "detail": detail, "hint": hint},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"取结构{_target}，成功：{total_tables}个表",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(取结构) — 小欧-2026-10-14
        "action": {"tool": "get_db_schema", "tool_zh": "取表结构", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{total_tables}个表", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"total": {"value": total_tables, "text": f"{total_tables}个表"}, "tables": {"value": table_names, "text": f"表: {', '.join(table_names[:GET_DB_SCHEMA_OUTPARM_LIMIT_TABLES])}"}},
    }


def get_db_schema(connection_type="sqlite", connection_string=None, path=None,
                   db_name=None, table_name=None, filter_pattern=None) -> Dict:
    """获取数据库表结构 — 小健 2026-06-22 拆分独立文件"""
    conn = engine = None
    t0 = _time_mod.perf_counter()
    # 2026-10-17 小欧 - 路径检查走 check_path_four_level 四级合法性总入口(sqlite 文件路径, 仅传了才查)
    if path:
        ok, err = check_path_four_level(path, OpCategory.EXISTS)
        if not ok:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_get_db_schema_llm_data("error", duration_ms, detail=err, hint="请检查数据库文件路径", connection_type=connection_type, path=path)
            return build_error(data={}, llm_data=llm_data)
    try:
        if connection_type == "sqlite" and path and not __import__("os").path.exists(path):
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_get_db_schema_llm_data("error", duration_ms, err_code=ERR_DB_CONNECTION, detail=f"数据库文件不存在: {path}", hint="请检查路径",
                                                       connection_type=connection_type, path=path, db_name=db_name, table_name=table_name, filter_pattern=filter_pattern)
            return build_error(data={}, llm_data=llm_data)
        conn, engine, conn_error = _get_connection(connection_type, connection_string, path)
        if conn is None:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_get_db_schema_llm_data("error", duration_ms, err_code=ERR_DB_CONNECTION, detail=conn_error, hint="请检查连接参数",
                                                       connection_type=connection_type, path=path, db_name=db_name, table_name=table_name, filter_pattern=filter_pattern)
            return build_error(data={}, llm_data=llm_data)

        tables = _get_tables(conn, connection_type, db_name)
        tables = _filter_tables(tables, table_name, filter_pattern)
        if table_name and not tables:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_get_db_schema_llm_data("error", duration_ms, err_code=ERR_DOC_DB_TABLE_NOT_FOUND, detail=f"表不存在: {table_name}", hint="请确认表名正确",
                                                       connection_type=connection_type, path=path, db_name=db_name, table_name=table_name, filter_pattern=filter_pattern)
            return build_error(data={}, llm_data=llm_data)

        schema_info = []
        schema = _resolve_schema(conn, connection_type, db_name)  # 2026-07-31 小欧: Bug⑩ 跨库同名表按schema过滤
        for t in tables:
            columns = _get_columns(conn, connection_type, t, schema)
            indexes = _get_indexes(conn, connection_type, t, schema)
            schema_info.append({"name": t, "columns": columns, "indexes": indexes})

        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        table_names = [t["name"] for t in schema_info]
        llm_data = _build_get_db_schema_llm_data("success", duration_ms, len(schema_info), table_names,
                                                     connection_type=connection_type, path=path, db_name=db_name, table_name=table_name, filter_pattern=filter_pattern)
        # =============================================================================
        # 数据设计：total/markdown 从 data 移除，通过 llm_data.metrics + summary 传递给 LLM
        # summary 示例: "获取到5个表的结构信息"
        # markdown 是死数据 (无 formatter 使用)，已移除
        # data 只保留 tables 结构体 (formatter #6 schema 渲染用)
        # — 小欧 2026-07-06
        # =============================================================================
        # ---- observation_formatter route -------------------------------------------
        # branch: #6 schema
        # trigger: "tables" in data — tables 是 List[dict], 每项含 name+columns
        # handler: _format_schema(data["tables"])
        # file:    observation_formatter.py:144-146
        # ------------------------------------------------------------------------------
        return build_success(data={"tables": schema_info}, llm_data=llm_data)

    except sqlite3.Error as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_get_db_schema_llm_data("error", duration_ms, err_code=ERR_SQL_EXEC, detail=str(e), hint=sql_error_hint(e),
                                                   connection_type=connection_type, path=path, db_name=db_name, table_name=table_name, filter_pattern=filter_pattern)
        return build_error(data={}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_get_db_schema_llm_data("error", duration_ms, err_code=ERR_SCHEMA_FAILED, detail=str(e),
                                                   connection_type=connection_type, path=path, db_name=db_name, table_name=table_name, filter_pattern=filter_pattern)
        return build_error(data={}, llm_data=llm_data)
    finally:
        _close_connection(conn, engine)


__all__ = ["get_db_schema"]
