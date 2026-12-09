# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-10-02 - 小欧 - 注册名归位: 4处 LLM 引导语 read→read(含建议工具名返回值), 与新注册名同源
# 2026-10-16 - 小欧 - tool去检查化: 删 4 处内部 validate_path 合法性检查(归 SA1)与 op_category 形参, 只做类型检查。
# 2026-12-09 23:42 小欧 - _detect_binary_content 的 UTF-16 豁免收紧为「判定不 suspect 才豁免」: 字体/TTF 与静态库二进制头常被评分误判 utf-16-be 且 suspect=True, 旧豁免无条件信任编码名致其逃逸被 grep 误报编码可疑 — 小欧-2026-12-09
"""
文件类型检查器 - 共享函数 - 小健 2026-06-24

职责：
1. 检查文件类型是否符合工具要求
2. 返回检查结果、错误信息、建议工具
3. 提供清晰的LLM引导信息

本文件（validate层）依赖关系：
  - 路径合法性由 safety SA1 唯一检查，本文件只做类型检查(2026-10-16 小欧 tool去检查化)
  - 调用 validate/file_safety_checker.py -> check_tool_module（模块安装检查）
  - check_office_file 编排：类型检查→模块安全检查二位一体

Safety层（app/safety/path_tool_safety_checker.py + app/safety/path_classify_category.py）独立运行、互不调用：
  - 路径黑名单/白名单/穿越拒绝/写入大小保护/二元确认/已知风险检测

使用规范：
- 所有tool必须调用此模块进行检查
- 返回值：(is_valid: bool, error_detail: str, suggested_tool: str)
- 主函数根据返回值决定是否继续执行

北京老陈 2026-07-09 补充交叉引用

更新历史：
2026-07-09 北京老陈 3个wrapper编排路径检查+类型检查+安全检查; 增加UNSUPPORTED分支
2026-08-05 小欧 修复: 复合压缩后缀(.tar.gz/.tar.bz2)识别 — 新增 _matches_archive_ext
   【病根】Path(file_path).suffix 对 "x.tar.gz" 仅返回 ".gz", 致 ARCHIVE_EXTENSIONS 里的 .tar.gz/.tar.bz2 永不可命中,
   get_file_category 返回 "unknown"、check_file_type(archive) 误判非法
   【解决】_check_archive_file 与 get_file_category 增加 endswith 全串匹配, 复合后缀优先
2026-12-06 小欧 修复: _detect_binary_content 任何 0x00 即判二进制 → UTF-16/32 文本被 read/write/edit 直接拒绝;
   改为 BOM 签名优先 + 编码判定结论识别 UTF-16/32, 仅 NUL/控制符密集才判二进制。
"""
from pathlib import Path
from typing import Literal, Optional, Tuple

from app.tools.tool_constants import BINARY_EXTENSIONS
from app.tools.validate.tool_module_checker import check_tool_module

# 二进制判据复用编码判定单源 — 小欧 2026-12-06
from app.utils.text_codec import resolve_encoding

# ============================================================
# 文件类型分类定义
# ============================================================

# 文本文件扩展名
TEXT_EXTENSIONS = {
    '.txt', '.md', '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.go', '.c', '.cpp', '.h',
    '.rs', '.rb', '.swift', '.kt', '.scala', '.php', '.pl', '.sh', '.bat', '.ps1', '.cmd',
    '.json', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.conf', '.xml', '.properties',
    '.csv', '.tsv', '.html', '.htm', '.css', '.scss', '.less', '.sql', '.log', '.env',
    '.gitignore', '.dockerignore', '.editorconfig', '.prettierrc', '.eslintrc',
    '.makefile', '.cmake', '.gradle', '.maven',
}

# 媒体文件扩展名 — 小健 2026-06-24 更新：图片12+音频9+视频6=27种，移除.flv，新增.mid/.midi
MEDIA_EXTENSIONS = {
    # 图片（12种）
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp',
    '.svg', '.tiff', '.tif', '.ico', '.heic', '.heif',
    # 音频（9种）
    '.mp3', '.wav', '.ogg', '.m4a', '.flac', '.aac',
    '.wma', '.mid', '.midi',
    # 视频（6种）
    '.mp4', '.avi', '.mov', '.mkv', '.webm', '.wmv',
}

# 文档文件扩展名 — 小健 2026-06-24 更新：仅保留实际支持的4种格式
# 不支持的文档格式：.doc .xls .ppt .odt .ods .odp .rtf
DOCUMENT_EXTENSIONS = {
    '.pdf', '.docx', '.xlsx', '.pptx',
}

# 配置文件扩展名 — 已删除config工具，配置文件由text工具处理 — 小欧 2026-06-24

# 压缩文件扩展名
# 用途：compress_files/extract_archive工具的类型检查
# 说明：仅包含实际支持的格式，用于引导LLM选择正确的工具
# 小欧 2026-06-24 修正：只保留实际支持的4种格式
ARCHIVE_EXTENSIONS = {
    '.zip', '.tar', '.tar.gz', '.tar.bz2',
}

# 不支持的文件格式 — 小健 2026-06-24 新增
# 用途：当用户操作这些格式时，给出明确的"不支持"提示和转换建议
UNSUPPORTED_EXTENSIONS = {
    # 不支持的文档格式（7种）— 旧版Office + 开源办公格式
    '.doc', '.xls', '.ppt', '.odt', '.ods', '.odp', '.rtf',
    # 不支持的压缩格式（2种）
    '.rar', '.7z',
}

# 不支持格式的转换建议映射 — 小健 2026-06-24
UNSUPPORTED_FORMAT_HINTS = {
    '.doc': '请转换为.docx格式',
    '.xls': '请转换为.xlsx格式',
    '.ppt': '请转换为.pptx格式',
    '.odt': '请转换为.docx格式',
    '.ods': '请转换为.xlsx格式',
    '.odp': '请转换为.pptx格式',
    '.rtf': '请转换为.docx格式',
    '.rar': '请使用.zip格式压缩',
    '.7z': '请使用.zip格式压缩',
}


# ============================================================
# 核心检查函数
# ============================================================

def check_file_type(
    file_path: str,
    expected_type: Literal["text", "media", "document", "config", "archive", "not_binary"],
    check_content: bool = True,
    allow_create: bool = False,
) -> Tuple[bool, str, Optional[str]]:
    """
    检查文件类型是否符合预期

    参数：
        file_path: 文件路径
        expected_type: 期望的文件类型
            - "text": 文本文件
            - "media": 媒体文件（图片/音频/视频）
            - "document": 文档文件（PDF/Word/Excel/PPT）
            - "config": 配置文件（JSON/YAML/TOML等）
            - "archive": 压缩文件
            - "not_binary": 非二进制文件
        check_content: 是否检查文件内容（默认True）
        allow_create: 是否允许创建新文件（默认False，用于write操作）

    返回：
        (is_valid, error_detail, suggested_tool)
        - is_valid: 是否符合预期
        - error_detail: 错误详情（is_valid=False时有值）
        - suggested_tool: 建议使用的工具（is_valid=False时有值）

    示例：
        >>> is_valid, error, tool = check_file_type("test.png", "text")
        >>> if not is_valid:
        >>>     return build_error(error_detail=error, hint=f"请使用{tool}工具")
    """
    if isinstance(file_path, Path):
        file_path = str(file_path)

    if not file_path or not file_path.strip():
        return False, "文件路径不能为空", None

    path = Path(file_path)
    suffix = path.suffix.lower()

    # 检查文件是否存在（allow_create=True时允许不存在）
    if not allow_create:
        if not path.exists():
            return False, f"文件不存在: {file_path}", None
        if not path.is_file():
            return False, f"路径不是文件: {file_path}", None
    else:
        # allow_create=True时，如果文件存在且是目录，报错
        if path.exists() and path.is_dir():
            return False, f"路径是目录而非文件: {file_path}", None

    # 根据期望类型进行检查
    if expected_type == "text":
        return _check_text_file(path, suffix, check_content, allow_create)
    elif expected_type == "media":
        return _check_media_file(path, suffix)
    elif expected_type == "document":
        return _check_document_file(path, suffix)
    elif expected_type == "archive":
        return _check_archive_file(path, suffix)
    elif expected_type == "not_binary":
        return _check_not_binary(path, suffix, check_content, allow_create)
    else:
        return False, f"未知的期望类型: {expected_type}", None


_DOC_TOOL_MAP = {
    # 文档扩展名→工具建议（读+写），用于文件类型检查错误提示 — 小欧 2026-07-09
    '.docx': 'read_docx或write_docx',
    '.pptx': 'read_pptx或write_pptx',
    '.xlsx': 'read_xlsx或write_xlsx',
    '.pdf': 'read_pdf或write_pdf',
}


def _suggest_doc_tool(suffix: str) -> str:
    """根据文档扩展名返回具体的工具建议 — 小欧 2026-06-24 — 小欧 2026-06-24 清理死代码(.doc/.xls/.ppt) — 小欧 2026-07-09 8种：读+写"""
    tool_hint = _DOC_TOOL_MAP.get(suffix)
    if tool_hint:
        return f"建议使用{tool_hint}工具"
    return "请根据文件类型选择对应的文档读取工具"


def check_office_file(
    file_name: str,
    allow_create: bool = False,
    tool_name: Optional[str] = None,
) -> Tuple[bool, str, Optional[str]]:
    """检查office文档文件 — 路径检查 + 类型检查 + 模块安全检查
    专供 write_docx/write_pptx/write_xlsx/write_pdf 使用
    tool_name: 传 "write_docx"/"write_pptx"/"write_xlsx"/"write_pdf"
    北京老陈 2026-07-09"""
    # 2026-10-16 小欧 - tool去检查化: 路径合法性由 SA1 唯一检查, 此处只做类型检查
    # 1. 类型检查(本文件，直接调check_file_type跳开check_for_document_tool防重复validate)
    is_valid, error_detail, _ = check_file_type(
        file_name, "document", check_content=False, allow_create=allow_create
    )
    if not is_valid:
        suffix = Path(file_name).suffix.lower()
        _hint = (
            f"文件扩展名不正确,请使用{suffix}格式"
            if suffix in DOCUMENT_EXTENSIONS
            else "请使用正确的文档格式(.docx/.pptx/.xlsx/.pdf)"
        )
        return False, error_detail, _hint

    # 3. 模块安全检查(file_safety_checker)
    if tool_name:
        is_valid, err, hint = check_tool_module(tool_name)
        if not is_valid:
            return False, err, hint

    return True, "", None


def _check_text_file(path: Path, suffix: str, check_content: bool, allow_create: bool = False) -> Tuple[bool, str, Optional[str]]:
    """检查是否为文本文件 — 小欧 2026-06-24 修正错误信息格式：先说工具选择错误，再给建议"""
    # 检查扩展名
    if suffix in BINARY_EXTENSIONS:
        if suffix in MEDIA_EXTENSIONS:
            return False, f"工具选择错误：'{suffix}'是媒体文件，不能用文本工具操作。建议使用readmedia工具", "readmedia"
        elif suffix in DOCUMENT_EXTENSIONS:
            doc_tool_hint = _DOC_TOOL_MAP.get(suffix, "read_docx")
            return False, f"工具选择错误：'{suffix}'是文档文件，不能用文本工具操作。建议使用{doc_tool_hint}工具", doc_tool_hint
        elif suffix in UNSUPPORTED_EXTENSIONS:
            hint = UNSUPPORTED_FORMAT_HINTS.get(suffix, "不支持的格式")
            return False, f"工具选择错误：'{suffix}'是不支持的格式。{hint}", None
        elif suffix in ARCHIVE_EXTENSIONS:
            return False, f"工具选择错误：'{suffix}'是压缩文件，不能用文本工具操作。请先用解压工具解压后再读取", "extract"  # 2026-10-14 小欧 - 修谎报: 工具真名是 extract(extract_archive 只是文件名), hint 点名不存在的工具名属误导 LLM — 小欧-2026-10-14
        else:
            return False, f"工具选择错误：'{suffix}'是二进制文件，不能用文本工具操作。请确认文件类型后选择合适的工具", None

    # 检查内容（如果启用且文件存在）
    if check_content and not allow_create and path.exists():
        is_binary, reason = _detect_binary_content(path)
        if is_binary:
            return False, f"工具选择错误：{reason}，不能用文本工具操作。建议使用readmedia工具", "readmedia"

    return True, "", None


def _check_media_file(path: Path, suffix: str) -> Tuple[bool, str, Optional[str]]:
    """检查是否为媒体文件 — 小欧 2026-06-24 修正错误信息格式"""
    if suffix not in MEDIA_EXTENSIONS:
        if suffix in TEXT_EXTENSIONS:
            return False, f"工具选择错误：'{suffix}'是文本文件，不能用媒体工具操作。建议使用read工具", "read"
        elif suffix in DOCUMENT_EXTENSIONS:
            doc_tool = _suggest_doc_tool(suffix)
            return False, f"工具选择错误：'{suffix}'是文档文件，不能用媒体工具操作。{doc_tool}", None
        elif suffix in UNSUPPORTED_EXTENSIONS:
            hint = UNSUPPORTED_FORMAT_HINTS.get(suffix, "不支持的格式")
            return False, f"工具选择错误：'{suffix}'是不支持的格式。{hint}", None
        else:
            return False, f"工具选择错误：'{suffix}'不是支持的媒体格式。建议使用read或对应的文档工具", None

    return True, "", None


def _check_document_file(path: Path, suffix: str) -> Tuple[bool, str, Optional[str]]:
    """检查是否为文档文件 — 小健 2026-06-24 更新：引用UNSUPPORTED_FORMAT_HINTS"""
    if suffix in UNSUPPORTED_FORMAT_HINTS:
        hint = UNSUPPORTED_FORMAT_HINTS[suffix]
        return False, f"工具选择错误：'{suffix}'是不支持的文档格式。{hint}。支持的格式: {', '.join(sorted(DOCUMENT_EXTENSIONS))}", None
    if suffix not in DOCUMENT_EXTENSIONS:
        if suffix in TEXT_EXTENSIONS:
            return False, f"工具选择错误：'{suffix}'是文本文件，不能用文档工具操作。建议使用read工具", "read"
        elif suffix in MEDIA_EXTENSIONS:
            return False, f"工具选择错误：'{suffix}'是媒体文件，不能用文档工具操作。建议使用readmedia工具", "readmedia"
        else:
            return False, f"工具选择错误：'{suffix}'不是支持的文档格式。支持的格式: {', '.join(sorted(DOCUMENT_EXTENSIONS))}", None

    return True, "", None


def _matches_archive_ext(file_path: str) -> bool:
    """路径是否命中压缩扩展名(含复合后缀.tar.gz/.tar.bz2) — 小欧 2026-08-05
    Path.suffix 只返回最后一个扩展名(.gz), 对 .tar.gz/.tar.bz2 需 endswith 全串匹配"""
    if not file_path:
        return False
    _fp = file_path.lower()
    return any(_fp.endswith(ext) for ext in ARCHIVE_EXTENSIONS)


def _check_archive_file(path: Path, suffix: str) -> Tuple[bool, str, Optional[str]]:
    """检查是否为压缩文件 — 小健 2026-06-24 更新：引用UNSUPPORTED_FORMAT_HINTS — 小欧 2026-08-05 复合后缀(.tar.gz)识别"""
    if suffix in UNSUPPORTED_FORMAT_HINTS and suffix in ('.rar', '.7z'):
        hint = UNSUPPORTED_FORMAT_HINTS[suffix]
        return False, f"工具选择错误：'{suffix}'是不支持的压缩格式。{hint}。支持的格式: {', '.join(sorted(ARCHIVE_EXTENSIONS))}", None
    # 复合后缀优先: .tar.gz/.tar.bz2 的 Path.suffix 仅得 .gz, 须 endswith 全串匹配 — 小欧 2026-08-05
    if _matches_archive_ext(str(path)):
        return True, "", None
    if suffix not in ARCHIVE_EXTENSIONS:
        if suffix in TEXT_EXTENSIONS:
            return False, f"工具选择错误：'{suffix}'是文本文件，不是压缩文件。建议使用read工具", "read"
        else:
            return False, f"工具选择错误：'{suffix}'不是支持的压缩格式。支持的格式: {', '.join(sorted(ARCHIVE_EXTENSIONS))}", None

    return True, "", None


def _check_not_binary(path: Path, suffix: str, check_content: bool, allow_create: bool = False) -> Tuple[bool, str, Optional[str]]:
    """检查是否非二进制文件 — 小欧 2026-06-24 修正错误信息格式"""
    # 检查扩展名
    if suffix in BINARY_EXTENSIONS:
        return False, f"工具选择错误：'{suffix}'是二进制文件类型，不能用文本工具操作。请确认文件类型后选择合适的工具", None

    # 检查内容（如果启用且文件存在）
    if check_content and not allow_create and path.exists():
        is_binary, reason = _detect_binary_content(path)
        if is_binary:
            return False, reason, None

    return True, "", None


def _detect_binary_content(path: Path) -> Tuple[bool, str]:
    """
    检测文件内容是否为二进制 — 小健 2026-06-24 — 小欧 2026-12-06 重写判据

    返回：
        (is_binary, reason)

    2026-12-06 小欧 - 旧判据"任何 0x00 即二进制"把 UTF-16/32 文本一律拒之门外
      (记事本/PowerShell 另存的 Unicode 文本全是 0x00 间隔)。现改为:
      BOM 签名优先(签名即文本, 不再以 NUL 否决); 无 BOM 时看编码判定结论能否
      识别为 UTF-16 且判定不 suspect(2026-12-09 收紧: suspect 的 utf-16 名多为二进制头误判);
      两者都不成立且含 NUL/控制符密集, 才算二进制。
    """
    try:
        with open(path, 'rb') as f:
            chunk = f.read(8192)
        if not chunk:
            return False, ""

        verdict = resolve_encoding(chunk)
        if verdict.bom:
            return False, ""
        if b'\x00' in chunk:
            # UTF-16 豁免只认判定干净者: suspect 的 utf-16 名多为二进制头误判(TTF 字体头 00 01 00 00…),
            # 无条件信任编码名会放行二进制 — 小欧 2026-12-09
            if verdict.encoding in ("utf-16", "utf-16-le", "utf-16-be", "utf-32") and not verdict.suspect:
                return False, ""
            return True, "文件包含空字节(0x00)，疑似二进制文件"

        ctrl = sum(1 for b in chunk if b < 0x09 or 0x0E <= b <= 0x1F)
        if ctrl / len(chunk) >= 0.30:
            return True, "文件控制字符占比过高，疑似二进制文件"

        return False, ""
    except Exception:
        return False, ""


# ============================================================
# 便捷检查函数（供各个tool直接调用）
# ============================================================

def check_for_text_tool(
    file_path: str,
    check_content: bool = True,
    allow_create: bool = False,
) -> Tuple[bool, str, Optional[str]]:
    """供read/write/edit调用 — 类型检查(路径合法性由 SA1 唯一检查) — 小欧 2026-10-16
    北京老陈 2026-07-09"""
    return check_file_type(file_path, "text", check_content, allow_create)


def check_for_media_tool(
    file_path: str,
) -> Tuple[bool, str, Optional[str]]:
    """供readmedia调用 — 类型检查(路径合法性由 SA1 唯一检查) — 小欧 2026-10-16
    北京老陈 2026-07-09"""
    return check_file_type(file_path, "media", check_content=False)




def check_for_archive_tool(file_path: str) -> Tuple[bool, str, Optional[str]]:
    """供extract_archive调用"""
    return check_file_type(file_path, "archive", check_content=False)


def check_for_document_tool(
    file_path: str,
    allow_create: bool = False,
) -> Tuple[bool, str, Optional[str]]:
    """供read_docx/read_pptx/read_xlsx/read_pdf调用 — 类型检查(路径合法性由 SA1 唯一检查) — 小欧 2026-10-16
    北京老陈 2026-07-09"""
    return check_file_type(file_path, "document", check_content=False, allow_create=allow_create)


# ============================================================
# 扩展名查询函数
# ============================================================

def get_file_category(file_path: str) -> Optional[str]:
    """
    获取文件类别

    返回：
        "text" / "media" / "document" / "config" / "archive" / "binary" / "unknown"
    """
    if not file_path:
        return None

    suffix = Path(file_path).suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        return "text"
    elif suffix in MEDIA_EXTENSIONS:
        return "media"
    elif suffix in DOCUMENT_EXTENSIONS:
        return "document"
    elif _matches_archive_ext(file_path):
        # 复合后缀优先(Path.suffix 对 .tar.gz 只得 .gz) — 小欧 2026-08-05
        return "archive"
    elif suffix in ARCHIVE_EXTENSIONS:
        return "archive"
    elif suffix in BINARY_EXTENSIONS:
        return "binary"
    else:
        return "unknown"


def is_text_file(file_path: str) -> bool:
    """判断是否为文本文件"""
    category = get_file_category(file_path)
    return category == "text"


def is_binary_file(file_path: str) -> bool:
    """判断是否为二进制文件"""
    category = get_file_category(file_path)
    return category in ("binary", "media", "document", "archive")


__all__ = [
    "check_file_type",
    "check_for_text_tool",
    "check_for_media_tool",
    "check_for_archive_tool",
    "check_for_document_tool",
    "check_office_file",
    "get_file_category",
    "is_text_file",
    "is_binary_file",
    "TEXT_EXTENSIONS",
    "MEDIA_EXTENSIONS",
    "DOCUMENT_EXTENSIONS",
    "ARCHIVE_EXTENSIONS",
    "UNSUPPORTED_EXTENSIONS",
    "UNSUPPORTED_FORMAT_HINTS",
]
