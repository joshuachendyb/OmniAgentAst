# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-18 - 小欧 - 修复: compress/extract/copy/move/rename 的 examples 参数名 source→path、destination→dest, 与 CompressInput/ExtractInput/MoveInput/CopyInput/RenameInput schema 对齐, 消除 example/schema 不一致
# 2026-07-20 - 小欧 - 加【描述规范】注释:工具描述保持简洁不冗余,能力详情与默认支持能力只写在 schema 类 docstring,禁止在 register 工具描述里重复
# 2026-08-18 - 小健 - 三堂会审: find 显式声明 target_param="path"(操作对象=搜索目录, 与自报 action.target=search_dir 同源), 默认按 _TARGET_PARAM_PRIORITY 推导会先命中 pattern(搜索词)致 ActionStep 与 observation 两处 target 不同源; 与 grep(取 pattern)语义区分; 详见本文件 find 注册处行内注释(OCP 扩展点, DRY)
# 2026-10-02 - 小欧 - 归组调整: category 改读 TOOL_CATEGORY_OVERRIDE(extract/compress/readmedia 归 DOCUMENT) — 小欧-2026-10-02
# 2026-10-02 - 小欧 - 注册名收敛: write→write, edit→edit, read→read(仅对外注册名, 函数名/Schema类名不动)
# 2026-11-13 商量 - grep 示例补花括号用法({"glob": "*.{py,ts,tsx}"}), 让 LLM 从示例学到多扩展名过滤能力
# 2026-12-03 17:12:50 小欧 - readmedia 描述改"直接传本地路径 + 已注入附件无需再读", 去掉空泛的"适用场景"句 — 小欧-2026-12-03
# 2026-12-09 小欧 - multi_edit 描述改一句话路由(能力详情归 schema docstring), 示例补 before 插入例与单 edit 四例对齐
# 2026-12-09 小欧 - 注册名 multi_edit→MultiEdit(Claude Code 原名, 模型先验最强): 字典键/依赖表/注册名同步改, 旧名经 TOOL_NAME_ALIASES 归一; 函数名 multi_edit 不动
# 2026-12-22 小欧 - edit/MultiEdit 示例对齐删自动空行后语义: before/after 示例去尾随空行与前导换行, 只填纯新内容
# 2026-12-22 小欧 - 会审收口: edit/MultiEdit 路由句删 mode 释义与适用场景复述, 能力详情归 schema 单一真源
# 2026-12-22 17:42 小欧 - 订正: edit/MultiEdit 工具说明保持原样(不可修改), 未删 mode 释义与适用场景复述; 能力详情仍以 schema 为单一真源
"""
File Register - 文件工具注册点 v3.0

【架构规范】2026-04-26 小沈
【精简时间】2026-05-18 小沈 — 工具精简:26→11
【拆分时间】2026-06-16 小沈 — 组合工具拆分:archive_tool→2, file_operation→4
【拆分时间】2026-06-17 小欧 — data_file_format→2: read_config_file, write_config_file
【删除时间】2026-06-24 小欧 — 删除read_config_file/write_config_file，text工具已覆盖

15个工具清单(F1-F14):
F1  read        — 读取文本文件
F2  write        — 写文本文件
F3  readmedia    — 读媒体文件
F4  edit         — 编辑文本文件
F5a listdir            — 列出目录内容
F5b tree               — 列出目录树
F6  find       — 搜索文件名
F7  grep  — 搜索文件内容
F8  compress     — 压缩文件
F9  extract    — 解压文件
F10 move          — 移动文件
F11 copy          — 复制文件
F12 delete        — 删除文件
F13 rename        — 重命名文件
F14 MultiEdit    — 批量编辑多个文件的多处内容 — 小欧 2026-12-08


创建时间: 2026-04-26
精简时间: 2026-05-18
拆分时间: 2026-06-16
更新时间: 2026-06-17
"""

from app.logger import logger
from app.tools.file.compress_files import compress
from app.tools.file.copy_file import copy
from app.tools.file.delete_file import delete
from app.tools.file.edit_text_file import edit
from app.tools.file.extract_archive import extract
from app.tools.file.file_schema import (
    CompressInput,
    CopyInput,
    DeleteInput,
    EditInput,
    ExtractInput,
    FindInput,
    GrepInput,
    ListdirInput,
    MoveInput,
    MultiEditInput,
    ReadInput,
    ReadmediaInput,
    RenameInput,
    TreeInput,
    WriteInput,
)
from app.tools.file.grep_file_content import grep
from app.tools.file.list_directory import listdir
from app.tools.file.move_file import move
from app.tools.file.multi_edit_text_file import multi_edit  # 2026-12-08 小欧
from app.tools.file.read_media_file import readmedia
from app.tools.file.read_text_file import read
from app.tools.file.rename_file import rename
from app.tools.file.search_files import find
from app.tools.file.tree import tree
from app.tools.file.write_text_file import write
from app.tools.registry import tool_registry
from app.tools.tool_constants import TOOL_CATEGORY_OVERRIDE  # 归类覆盖表 — 小欧 2026-12-08
from app.tools.tool_types import ToolCategory

# 文件工具依赖配置 — 小健 2026-06-18
# compress的pyzipper是可选依赖(仅加密ZIP时需要) — 小健 2026-06-19
FILE_TOOL_DEPENDENCIES = {
    tool_name: [] for tool_name in [
        "read", "write", "readmedia", "edit", "MultiEdit",
        "listdir", "tree", "find", "grep",
        "extract", "move", "copy", "delete", "rename",
    ]
}
FILE_TOOL_DEPENDENCIES["compress"] = ["pyzipper"]


# ============================================================
# 工具描述(15个)
# ============================================================
# 【描述规范】2026-07-20 北京老陈 — 工具描述(本 FILE_TOOL_DESCRIPTIONS 字典)保持简洁、不冗余:
# 能力详情与默认支持的能力只写在对应 Schema 类的 docstring 里(会进入 JSON Schema 发给 LLM);
# 本字典仅作一句话路由/适用场景说明,严禁重复 schema docstring 内容。
FILE_TOOL_DESCRIPTIONS = {
    "read": """读取文本文件内容。适用场景:需要查看或分析源代码、日志、配置文件等纯文本时使用。""",

    "write": """创建或修改文本文件。适用场景:需要写入代码、配置、日志等内容到文件时使用。""",

    # 2026-12-02 小沈 候补注入整改: 不支持URL/PDF、用fetchpage获取的限制已由 ReadmediaInput 类 docstring 承载, register 去掉重复说明, 仅留一句话路由。
    "readmedia": """读取本地媒体文件(图片/音频/视频),返回Base64编码数据。直接传本地文件路径即可;会话中已注入的附件无需再读。""",

    "edit": """替换/插入文本文件中的指定内容。mode=once(只替换第一个), all(替换全部), before(在锚点前插入), after(在锚点后插入)。适用场景:需要精确修改函数名/变量/配置值,或在代码前后插入新逻辑。""",

    "listdir": """列出目录内容,返回扁平列表(当前层所有文件+目录)。适用场景:需要查看目录结构、文件大小、文件数量统计时使用。""",

    "tree": """列出目录树,仅显示目录层级(不含文件)。适用场景:需要查看项目目录结构、快速了解文件夹组织时使用。""",

    "find": """按文件名匹配模式递归搜索文件或目录。适用场景:需要查找特定文件、统计项目中某类文件数量时使用。""",

    "grep": """在文件中搜索文本内容,支持正则表达式。适用场景:需要查找代码或文档中的函数定义、关键字、TODO等文本时使用。""",

    "compress": """将单个文件或目录压缩为归档包,可选加密。多文件打包请用通配符(如*.txt)或分多次调用(设overwrite=true)。适用场景:需要备份文件、打包项目、创建加密压缩包时使用。""",

    "extract": """解压归档包到指定目录。适用场景:需要解压下载的压缩包、恢复备份时使用。""",

    "move": """移动文件或目录到新位置。适用场景:需要整理文件位置、迁移文件时使用。""",

    "copy": """复制文件或目录到目标位置。适用场景:需要备份文件、复制模板时使用。""",

    "delete": """删除文件或目录(默认可恢复)。适用场景:需要清理临时文件、删除过期数据时使用。""",

    "rename": """重命名文件或目录。适用场景:需要修改文件名、规范化命名时使用。""",

    # 参数描述文案单一真源: 直接 import 常量, 不另写一份 — 小欧 2026-12-08
    # 2026-12-09 小欧 - 描述改一句话路由(能力详情归 schema docstring, 参数细节归字段 description, 同 schedule/question 分工), 不再拼接整段参数描述
    "MultiEdit": "一次调用编辑多个文件的多处内容(逐项隔离部分成功)。适用场景:需同时修改多个文件或同一文件多处内容时使用; 仅一处修改请用 edit。",
}


# ============================================================
# 工具示例(15个)
# ============================================================

FILE_TOOL_EXAMPLES = {
    "read": [
        {"path": "D:/project/main.py"},                               # 全文
        {"path": "D:/logs/app.log", "tail": 50},                     # 末50行(看日志尾部)
        {"path": "D:/logs/app.log", "offset": 500},                  # 从第500行读到文件尾(超长截断并标记)
        {"path": "D:/project/main.py", "offset": 1, "limit": 200},  # 分页
    ],
    "write": [
        {"path": "D:/output/test.txt", "content": "Hello World"},
        {"path": "D:/report.md", "content": "# 标题\n\n第一段内容\n\n第二段内容"},
        {"path": "D:/config.json", "content": "{\"name\": \"test\", \"value\": 123}"},
        {"path": "D:/logs/app.log", "content": "[2026-05-18] Done\n", "append": True},
    ],
    "readmedia": [
        {"path": "D:/screenshot.png"},
    ],
    "edit": [
        {"path": "D:/main.py", "old_string": "def old():", "new_string": "def new():"},
        {"path": "D:/main.py", "old_string": "import os", "new_string": "import sys\nimport json", "mode": "all"},
        {"path": "D:/main.py", "mode": "before", "old_string": "def main():", "new_string": "# new function above main\ndef helper():\n    pass"},
        {"path": "D:/main.py", "mode": "after", "old_string": "def main():", "new_string": "    # added after main start\n    pass"},
    ],
    "listdir": [
        {"path": "D:/project"},
        {"path": "D:/project", "sort_by": "size"},
        {"path": "D:/project", "offset": 500},
    ],
    "tree": [
        {"path": "D:/project"},
        {"path": "D:/project", "include_hidden": True},
        {"path": "D:/project/node_modules", "max_depth": 2},
    ],
    "find": [
        {"pattern": "**/*.py", "path": "D:/project"},
        {"pattern": "**/*.py", "path": "D:/project", "offset": 500},
    ],
    "grep": [
        {"pattern": "def read", "path": "D:/backend"},
        {"pattern": "TODO", "path": "D:/src"},
        {"pattern": "class.*Component", "path": "D:/src", "glob": "*.py"},
        {"pattern": "TODO", "path": "D:/src", "glob": "*.{py,ts,tsx}"},
        {"pattern": "def run", "path": "D:/backend", "context": 2},
        {"pattern": "error", "path": "D:/logs/app.log"},
    ],
    "compress": [
        {"path": "D:/project", "dest": "D:/backup.zip"},
        {"path": "D:/secret.txt", "dest": "D:/secret_encrypted.zip", "password": "my_password"},
        {"path": "D:/dir/*.txt", "dest": "D:/all_txt.zip"},
        {"path": "D:/b.txt", "dest": "D:/archive.zip", "overwrite": True},
    ],
    "extract": [
        {"path": "D:/backup.zip", "dest": "D:/extracted"},
    ],
    "move": [
        {"path": "D:/a.txt", "dest": "E:/b.txt"},
    ],
    "copy": [
        {"path": "D:/a.txt", "dest": "D:/backup/a.txt"},
    ],
    "rename": [
        {"path": "D:/old.txt", "dest": "new.txt"},
        {"path": "D:/conflict.txt", "dest": "existing.txt", "overwrite": True},
    ],
    "MultiEdit": [
        {"files": [
            {"path": "D:/p/a.py", "edits": [
                {"old_string": "def old():", "new_string": "def new():"},
                {"old_string": "import os", "new_string": "import sys", "mode": "all"},
            ]},
            {"path": "D:/p/b.py", "edits": [
                {"old_string": "old()", "new_string": "new()"},
            ]},
        ]},
        {"files": [
            {"path": "D:/p/a.py", "edits": [
                {"old_string": "def main():", "new_string": "# new function above main\ndef helper():\n    pass", "mode": "before"},
            ]},
        ]},
    ],

}


# ============================================================
# 工具名到Pydantic模型的映射(15个)
# ============================================================

TOOL_INPUT_MODELS = {
    "read": ReadInput,
    "write": WriteInput,
    "readmedia": ReadmediaInput,
    "edit": EditInput,
    "listdir": ListdirInput,
    "tree": TreeInput,
    "find": FindInput,
    "grep": GrepInput,
    "compress": CompressInput,
    "extract": ExtractInput,
    "move": MoveInput,
    "copy": CopyInput,
    "delete": DeleteInput,
    "rename": RenameInput,
    "MultiEdit": MultiEditInput,   # 第15个 — 小欧 2026-12-08
}


# ============================================================
# 注册函数
# ============================================================

def _register_file_tools():
    """
    注册15个文件工具 — 小健 2026-06-18 函数式设计重构 — 小沈 2026-07-03 拆分list_directory — 小欧 2026-12-08 增 MultiEdit
    """

    tool_methods = {
        "read": read,
        "write": write,
        "readmedia": readmedia,
        "edit": edit,
        "listdir": listdir,
        "tree": tree,
        "find": find,
        "grep": grep,
        "compress": compress,
        "extract": extract,
        "move": move,
        "copy": copy,
        "delete": delete,
        "rename": rename,
        "MultiEdit": multi_edit,
    }

    # 2026-10-17 小欧 - delete 确认唯一由删线封装口 check_delete_permission(R3-R6)产出,
    #   故不再用工具级 needs_confirmation 兜底 —— 否则 R3(允许根内普通删除, 免确认)会被误加确认(退化)。
    CONFIRMATION_MAP = {}

    for name, method in tool_methods.items():
        desc = FILE_TOOL_DESCRIPTIONS.get(name, "")
        input_model = TOOL_INPUT_MODELS.get(name)
        examples = FILE_TOOL_EXAMPLES.get(name, [])
        # 2026-08-18 小健 三堂会审: find 的操作对象是"搜索目录"(自报 action.target=search_dir);
        # 默认按 _TARGET_PARAM_PRIORITY 推导会先命中 pattern(搜索词), 致 ActionStep 与 observation 两处 target 不同源,
        # 故显式声明 target_param="path" 使两端一致(OCP 扩展点, 与 grep 取 pattern 的语义区分)
        _tp = "path" if name == "find" else None

        tool_registry.register(
            name=name,
            description=desc,
            category=TOOL_CATEGORY_OVERRIDE.get(name, ToolCategory.FILE),
            implementation=method,
            version="2.0.0",
            input_model=input_model,
            examples=examples,
            dependencies=FILE_TOOL_DEPENDENCIES.get(name, []),
            needs_confirmation=bool(CONFIRMATION_MAP.get(name, False)),
            target_param=_tp,
        )

        logger.debug(
            f"[file_register] 已注册工具: {name}, Pydantic模型: {input_model.__name__ if input_model else 'None'}, examples: {len(examples)}个"
        )

__all__ = [
    "_register_file_tools",
    "FILE_TOOL_DESCRIPTIONS",
    "TOOL_INPUT_MODELS",
    "FILE_TOOL_EXAMPLES",
]


