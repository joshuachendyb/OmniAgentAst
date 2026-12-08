# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-06-22 - 小欧 - 创建文件，从document_tools.py拆分
# 2026-07-26 - 小欧 - summary加路径前空格
# 2026-07-31 - 小欧 - Bug修复: data非数组或元素非dict时返回明确错误(原list[list]触发row.keys() AttributeError, 错误信息晦涩) | py_compile ✓
# 2026-08-07 - 小欧 - P04优化: 新增append_mode参数 — True=文件已存在时load_workbook末尾追加(表头一致性校验+按已有表头列序映射取值防串列), False=默认覆盖; else分支补mkdir防新建目录缺失崩溃; append分支error返回前补duration_ms计算防NameError | py_compile ✓
# 2026-08-08 - 小欧 - 修复: append_mode追加模式data全为无字段空dict(如[{}])时, headers为空无法映射任何列, 返回warning"无有效字段可追加"而非静默success"N行", 让LLM感知追加无效; 空追加不save改动文件 | py_compile ✓
# 2026-08-13 - 小欧 - A5职责拆分: hint_* 错误提示函数/导入源改 app.tools.toolhelper.error_hints
# 2026-08-21 - 小欧 - 11.6.1: success分支调 with_artifact_file 声明产出物
# 2026-10-12 - 小欧 - 失败反馈补"文件未写入磁盘": builder 增 not_written, 仅写前检查点
#   置位; summary/detail 补未落盘说明, 免 LLM 误判旧文件仍在而改走他路径(同 write_text_file 口径)
# 2026-10-12 小欧 - tool_zh改短名词: 写入Excel→写EXCEL
# 2026-10-17 小欧 - 接入 path_utils.check_path_four_level 四级合法性总入口(写入目标用 WRITE)
# 2026-10-20 05:27 小欧 - FIX: 删 get_column_letter 死导入(_set_xlsx_table_style 按单元格迭代定位表头行, 列字母从未使用)
# 2026-11-21 小欧 - 产物声明迁出 tool_response: 改 declare_artifact_file 挂 other_data["artifacts"],
#   条目补 form(file/dir/url) 形态(五字段契约见 app/utils/artifacts.py) — 小欧-2026-11-21
"""
D6: write_xlsx — 写入Excel文档

从document_tools.py拆分而来 — 小欧 2026-06-22
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics

import time as _time_mod
from pathlib import Path
from typing import Any, Dict, List, Optional  # 2026-07-31 小欧: 移除未使用 Union

from app.tools.tool_constants import (
    ERR_WRITE_XLSX,  # 2026-07-31 小欧: 移除未使用 ERR_DOC_NO_OPENPYXL
)
from app.tools.tool_fc_helper import _check_module
from app.tools.tool_response import build_error, build_success, build_warning
from app.utils.artifacts import declare_artifact_file  # 产物声明(五字段契约) — 小欧 2026-11-21
from app.tools.toolhelper.error_hints import (  # 2026-07-31 小欧: 移除未使用 logger
    hint_for_write_error,
    permission_error_hint,
)
from app.tools.validate.content_safety import check_content_safety
from app.tools.validate.file_type_checker import check_office_file
from app.utils.json_utils import coerce_json
from app.utils.path_utils import (  # 2026-10-17 小欧 - 路径四级合法性总入口, build_warning, with_artifact_file
    OpCategory,
    check_path_four_level,
)
from app.utils.table_helper import (
    get_table_header_style_config,  # 2026-07-31 小欧: 移除未使用 calculate_column_widths
)


def _set_xlsx_table_style(ws):
    """设置Excel表格样式（表头背景色、数据单元格对齐和边框） — 小健 2026-06-24"""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    # 2026-10-20 小欧 - FIX: 删 get_column_letter 死导入(本函数按单元格迭代定位表头行, 列字母从未使用) — 小欧-2026-10-20

    header_config = get_table_header_style_config()
    header_fill = PatternFill(
        start_color=header_config["bg_color"],
        end_color=header_config["bg_color"],
        fill_type="solid"
    )

    data_alignment = Alignment(horizontal="left", vertical="center")
    data_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    for col_idx in range(1, ws.max_column + 1):
        header_cell = ws.cell(row=1, column=col_idx)
        header_cell.fill = header_fill
        header_cell.font = Font(
            bold=header_config["bold"],
            color=header_config["text_color"]
        )

        for row_idx in range(2, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.alignment = data_alignment
            cell.border = data_border


def _adjust_xlsx_column_width(ws):
    """调整Excel列宽自适应 — 小健 2026-06-24 — 小欧 2026-06-24 修复中文字符宽度"""
    from openpyxl.utils import get_column_letter

    def _display_width(s):
        """计算字符串显示宽度，中文字符占2宽度 — 小欧 2026-06-24"""
        width = 0
        for ch in str(s):
            if '\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f' or '\uff00' <= ch <= '\uffef':
                width += 2
            else:
                width += 1
        return width

    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        col_letter = get_column_letter(col_idx)
        for row_idx in range(1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if cell.value is not None:
                max_len = max(max_len, _display_width(cell.value))
        ws.column_dimensions[col_letter].width = max(max_len + 2, 8)


def _build_write_xlsx_llm_data(
    exec_code: str, duration_ms: int,
    file_path: str = "", row_count: int = 0, detail: str = "",
    user_sheet_name: str = "", hint: str = "", not_written: bool = False,
) -> Dict[str, Any]:
    """write_xlsx的llm_data构建函数 — 小欧 2026-06-22 — 小欧 2026-07-05 加hint参数"""
    _act_params = {"path": file_path}
    if user_sheet_name:
        _act_params["sheet_name"] = user_sheet_name
    if exec_code == "error":
        # 2026-10-12 小欧 - not_written 补"文件未写入"事实(同 write_docx/write_pdf 口径,
        #   仅写前检查点置位, 写期异常不置避免误报)
        _detail = detail + ("；文件未写入磁盘(未创建新文件, 也未覆盖已有文件)" if not_written else "")
        return {
            "summary": f"写EXCEL{file_path}，失败",
            "action": {"tool": "write_xlsx", "tool_zh": "写EXCEL", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_WRITE_XLSX, "detail": _detail, "hint": hint if hint else "请检查路径和权限"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning":
        # 追加模式无数据可写等非致命异常: 走warning, 让LLM感知追加无效(非静默success) — 小欧 2026-08-08
        return {
            "summary": f"写EXCEL{file_path}，警告：{detail}",
            "action": {"tool": "write_xlsx", "tool_zh": "写EXCEL", "params": _act_params},
            "status": {"exec_code": "warning", "message": f"完成但有警告：{detail}" if detail else "完成但有警告", "code": "", "detail": detail, "hint": hint if hint else "请检查传入的data参数"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"写EXCEL{file_path}，成功：{row_count}行",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(写EXCEL) — 小欧-2026-10-14
        "action": {"tool": "write_xlsx", "tool_zh": "写EXCEL", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{row_count}行", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {
            "row_count": {"value": row_count, "text": f"{row_count}行"},
        },
    }


def write_xlsx(
    path: str,
    data: Optional[List[Dict[str, Any]]] = None,
    sheet_name: str = "Sheet1",
    append_mode: bool = False,
) -> Dict[str, Any]:
    """写入Excel文件 — 小沈 2026-06-16 — 小欧 2026-06-22 独立文件 — 小健 2026-06-24 参数简化 — 小欧 2026-06-24 增加文件类型前置检查 — 小欧 2026-08-07 新增append_mode追加模式"""
    t0 = _time_mod.perf_counter()
    # 2026-10-17 小欧 - 路径检查走 check_path_four_level 四级合法性总入口(写入目标用 WRITE)
    ok, err = check_path_four_level(path, OpCategory.WRITE)
    if not ok:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, path, detail=err, hint="请检查输出路径", not_written=True)
        return build_error(data={}, llm_data=llm_data)

    # 文件类型前置检查（含路径检查+类型检查+模块安全检查）—  2026-07-09
    is_valid, error_detail, hint = check_office_file(path, allow_create=True)
    if not is_valid:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, path, detail=error_detail, user_sheet_name=sheet_name, hint=hint, not_written=True)
        return build_error(data={}, llm_data=llm_data)

    data = coerce_json(data)
    # 2026-07-31 小欧: Bug修复 — 明确data结构约束(list[dict]), 防list[list]触发row.keys() AttributeError(晦涩错误)
    if not isinstance(data, list):
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, path, detail=f"data参数必须是JSON数组, 收到类型: {type(data).__name__}", user_sheet_name=sheet_name, hint="data应为对象数组,如[{\"col1\":1,\"col2\":2}]", not_written=True)
        return build_error(data={}, llm_data=llm_data)
    for _i, _row in enumerate(data):
        if not isinstance(_row, dict):
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_write_xlsx_llm_data("error", duration_ms, path, detail=f"data的第{_i + 1}项必须是JSON对象, 收到类型: {type(_row).__name__}", user_sheet_name=sheet_name, hint="data的每个元素应为对象,如{\"col1\":1,\"col2\":2}", not_written=True)
            return build_error(data={}, llm_data=llm_data)
    cs_error, safe_data = check_content_safety(data, "xlsx", param_name="data")
    if cs_error:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, path, detail=cs_error, user_sheet_name=sheet_name, hint=f"请检查data参数(当前类型: {type(data).__name__})", not_written=True)
        return build_error(data={}, llm_data=llm_data)
    data = safe_data

    if not _check_module("openpyxl"):
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, path, detail="openpyxl库未安装", user_sheet_name=sheet_name, hint="请安装openpyxl库", not_written=True)
        return build_error(data={}, llm_data=llm_data)

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font

        headers = []
        rows = []
        if len(data) > 0:
            # KISS-DIRECT: 一行收集所有key，避免列不一致数据丢失 — 小健 2026-06-24
            headers = list(dict.fromkeys(k for row in data for k in row.keys()))
            # 按表头顺序填充，缺失填None
            rows = [[row.get(key) for key in headers] for row in data]

        wb = None
        ws = None
        _path = Path(path)
        if append_mode and _path.exists():
            from openpyxl import load_workbook
            wb = load_workbook(_path)
            ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.create_sheet(sheet_name)
            if not headers:
                # 追加模式但data全为无字段空dict(如[{}]): 无任何列可映射到已有表头, 返回warning
                # 而非静默success"N行"(实际无有效数据), 让LLM感知追加无效 — 小欧 2026-08-08
                duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                llm_data = _build_write_xlsx_llm_data("warning", duration_ms, str(_path),
                    detail="追加模式但data无任何字段(全空dict), 无数据可追加",
                    hint="请提供含字段的非空 data 再追加", user_sheet_name=sheet_name)
                return build_warning(data={}, llm_data=llm_data)
            # 表头一致性校验：已有表头缺失新列则拒绝（防静默错写）— 小欧 2026-08-07
            if headers and ws.max_row > 0:
                existing = [c.value for c in ws[1]]
                unknown = [h for h in headers if h not in existing]
                if unknown:
                    # error 返回前补 duration_ms 计算, 否则用未定义变量致 NameError — 小欧 2026-08-07
                    duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                    llm_data = _build_write_xlsx_llm_data("error", duration_ms, str(_path), detail=f"追加失败: 列 {unknown} 不在已有表头", user_sheet_name=sheet_name, hint="请保持 data 列与已有表头一致")
                    return build_error(data={}, llm_data=llm_data)
            # 按已有表头列序取值追加, 而非 rows(按 headers 顺序), 防止已有表头列序与 headers 不同导致串列 — 小欧 2026-08-07
            if rows:
                _cols = [c.value for c in ws[1]] if ws.max_row > 0 else headers
                for row_data in data:
                    ws.append([row_data.get(c) for c in _cols])
            # 追加后重新调整列宽适配新数据 — 小欧 2026-08-07
            _adjust_xlsx_column_width(ws)
            wb.save(_path)
        else:
            wb = Workbook()
            ws = wb.active
            ws.title = sheet_name

            if headers:
                for col_idx, header in enumerate(headers, 1):
                    cell = ws.cell(row=1, column=col_idx, value=header)
                    cell.font = Font(bold=True)
                    cell.alignment = Alignment(horizontal="center")

            if rows:
                for row_idx, row_data in enumerate(rows, 2):
                    for col_idx, cell_data in enumerate(row_data, 1):
                        ws.cell(row=row_idx, column=col_idx, value=cell_data)

            if headers or rows:
                _set_xlsx_table_style(ws)
                _adjust_xlsx_column_width(ws)

            # 新建文件前补 mkdir, 否则目标目录不存在时 wb.save 抛 FileNotFoundError — 小欧 2026-08-07
            _path.parent.mkdir(parents=True, exist_ok=True)
            wb.save(_path)

        row_count = len(rows)
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_xlsx_llm_data("success", duration_ms, str(path), row_count, user_sheet_name=sheet_name)
        # =============================================================================
        # 数据设计：row_count/file_path 从 data 移除，通过 llm_data.metrics/summary
        # 传入 LLM observation。summary 已包含文件路径和行数：
        #   "写入Excel成功: /path.xlsx, 100行"
        # data 为空 dict 时 formatter 不追加详情，LLM 只看到 observation 行，
        # 避免 file_path 在 summary 和详情中重复造成冗余。
        # — 小欧 2026-07-06 18:46:13
        # =============================================================================
        return build_success(data={}, llm_data=llm_data,
                             other_data=declare_artifact_file({}, str(path)))
    except PermissionError as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        hint = permission_error_hint(path)
        # 小欧 2026-07-12: 此处path经Path()重赋值为WindowsPath,须str()化后传入builder,
        # 避免action.target持有Path对象触发观察格式化len()崩溃
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, str(path), detail=str(e), user_sheet_name=sheet_name, hint=hint)
        return build_error(data={}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        hint = hint_for_write_error(e, path)
        # 小欧 2026-07-12: 此处path经Path()重赋值为WindowsPath,须str()化后传入builder,
        # 避免action.target持有Path对象触发观察格式化len()崩溃
        llm_data = _build_write_xlsx_llm_data("error", duration_ms, str(path), detail=str(e), user_sheet_name=sheet_name, hint=hint)
        return build_error(data={}, llm_data=llm_data)
