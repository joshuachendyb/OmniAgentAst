# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-12-22 - 小欧 - 首版: 最近 20 天新功能常规场景回归(MultiEdit 归一/tool_search 召回), 真实函数无 Mock。
"""E2E-98: 最近 20 天新功能常规场景覆盖(纯真值函数, 无 Mock)

覆盖:
  ① MultiEdit 注册名归一(旧名/大小写变体)
  ② MultiEdit Claude 单文件形态收编为 files 单项
  ③ MultiEdit 嵌套参数别名归一(path/edits/replaceAll→mode)
  ④ tool_search 英文词形归一与 tokenize
  ⑤ tool_search 常规召回(按 schema docstring + 参数命中 read)、limit 与分类保底
"""
from app.tools import ensure_tools_registered
from app.tools.fundamental.tool_search import _stem_en, _tokenize, searchtool
from app.tools.tools_alias_mapper import normalize_params, normalize_tool_name


def test_01_multiedit_tool_name_normal():
    """① 注册名 MultiEdit 单一真源, 旧名/大小写变体归一。"""
    assert normalize_tool_name("MultiEdit") == "MultiEdit"
    assert normalize_tool_name("multi_edit") == "MultiEdit"
    assert normalize_tool_name("multiedit") == "MultiEdit"
    assert normalize_tool_name("multiEdit") == "MultiEdit"


def test_02_multiedit_claude_single_file_shape():
    """② Claude 单文件形态 {file_path, edits} 收编为 files 单项。"""
    params, mapped = normalize_params(
        "MultiEdit",
        {
            "file_path": "F:\\tmp\\a.txt",
            "edits": [{"oldString": "foo", "newString": "bar"}],
        },
    )
    assert mapped is True
    assert len(params["files"]) == 1
    assert params["files"][0]["path"] == "F:\\tmp\\a.txt"
    assert params["files"][0]["edits"][0]["old_string"] == "foo"
    assert params["files"][0]["edits"][0]["new_string"] == "bar"


def test_03_multiedit_nested_alias_and_replace_all():
    """③ 嵌套参数别名归一: file_path→path, replaceAll→mode=all, 规范键不覆盖。"""
    params, mapped = normalize_params(
        "MultiEdit",
        {
            "files": [
                {
                    "filePath": "F:\\tmp\\b.txt",
                    "edits": [
                        {"old_string": "x", "new_string": "y", "replaceAll": True},
                        {"oldString": "a", "newString": "b", "mode": "once"},
                    ],
                }
            ]
        },
    )
    assert mapped is True
    item = params["files"][0]
    assert item["path"] == "F:\\tmp\\b.txt"
    assert item["edits"][0]["mode"] == "all"
    assert "replaceAll" not in item["edits"][0]
    # 规范键 mode 已存在, 不被 replaceAll 覆盖
    assert item["edits"][1]["mode"] == "once"
    assert item["edits"][1]["old_string"] == "a"


def test_04_tool_search_stem_and_tokenize():
    """④ 英文词形归一接入 tokenize(常规英文查询词, 轻量后缀剥离双端同口径)。"""
    # _stem_en 为后缀剥离(ies/ing/ed/es/s): writing->writ / files->fil / tools->tool(索引与查询同走此函数自洽)
    assert _stem_en("writing") == "writ"
    assert _stem_en("files") == "fil"
    assert _stem_en("tools") == "tool"
    assert _stem_en("read") == "read"
    tokens = _tokenize("writing files tools")
    assert "writ" in tokens
    assert "fil" in tokens
    assert "tool" in tokens


def test_05_tool_search_normal_recall():
    """⑤ 常规召回: 搜 read 类能力命中 read 类; 返回走 {data.matches} 契约(limit 为建议量, 分类保底可略超)。"""
    ensure_tools_registered()
    res = searchtool("read file content", 5)
    assert isinstance(res, dict)
    assert "data" in res and "llm_data" in res
    items = res.get("data", {}).get("matches", [])
    assert isinstance(items, list)
    assert len(items) >= 1
    names = [x.get("name") for x in items]
    assert all(isinstance(n, str) and n for n in names)
    assert any("read" in n.lower() for n in names)
