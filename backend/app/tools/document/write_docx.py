# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-06-22 - 小欧 - 创建文件，从document_tools.py拆分
# 2026-07-05 - 小欧 - 加hint参数
# 2026-07-26 - 小欧 - summary加路径前空格，加para_count指标供LLM验证内容写入
# 2026-07-26 - 小欧 - 再加char_count指标，让LLM能区分一段长文 vs 多段短文的内容量级
# 2026-07-26 - 小欧 - para_count排除Document()默认空段落；char_count含表格单元格文本；加table_count指标
# 2026-07-31 - 小欧 - Bug⑯修复: 有序列表正则 ^\d+\.\s → ^\d{1,3}\.\s, 防"2026. 销售报告"数字开头散文被误当编号列表并剥数字 | py_compile ✓
# 2026-08-13 - 小欧 - A5职责拆分: hint_* 错误提示函数/导入源改 app.tools.toolhelper.error_hints
# 2026-08-21 - 小欧 - 11.6.1: success分支调 with_artifact_file 声明产出物
# 2026-10-12 - 小欧 - 失败反馈补"文件未写入": builder 增 not_written, 仅写前检查点置位;
#   summary/detail 补未落盘说明, 免 LLM 误判旧文件仍在而改走他路径(同 write_text_file 口径)
# 2026-10-12 小欧 - tool_zh改短名词: 写入Word→写WORD
# 2026-10-17 小欧 - 接入 path_utils.check_path_four_level 四级合法性总入口(写入目标用 WRITE)
# 2026-11-21 小欧 - 产物声明迁出 tool_response: 改 declare_artifact_file 挂 other_data["artifacts"],
#   条目补 form(file/dir/url) 形态(五字段契约见 app/utils/artifacts.py) — 小欧-2026-11-21
"""
D5: write_docx — 写入Word文档

从document_tools.py拆分而来 — 小欧 2026-06-22

"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
# 2026-12-08 小欧 - Phase3: summary 去与 detail/metrics 绝对重复的内容

import re
import time as _time_mod
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.tools.document.md_inline_utils import _parse_inline_md
from app.tools.tool_constants import ERR_WRITE_DOCX
from app.tools.tool_fc_helper import _check_module
from app.tools.tool_response import build_error, build_success
from app.utils.artifacts import declare_artifact_file  # 产物声明(五字段契约) — 小欧 2026-11-21
from app.tools.toolhelper.error_hints import hint_for_write_error, permission_error_hint
from app.tools.validate.content_safety import check_content_safety
from app.tools.validate.file_type_checker import check_office_file
from app.utils.path_utils import (  # 2026-10-17 小欧 - 路径四级合法性总入口, with_artifact_file
    OpCategory,
    check_path_four_level,
)
from app.utils.table_helper import (  # 2026-07-31 小欧: 移除未使用 logger
    calculate_column_widths,
    get_table_header_style_config,
    normalize_table_data,
    parse_markdown_table,
)


def _apply_inline_formatting(p, text):
    """给python-docx段落添加行内格式run — 小欧 2026-07-08"""
    from docx.shared import Pt
    for seg_text, bold, italic, code, link_url in _parse_inline_md(text):
        run = p.add_run(seg_text)
        run.bold = bold
        run.italic = italic
        if code:
            run.font.name = 'Courier New'
            run.font.size = Pt(9)


def _format_cell_content(cell, text):
    """给表格单元格添加行内格式文本 — 小欧 2026-07-08"""
    cell.text = ""
    _apply_inline_formatting(cell.paragraphs[0], str(text))


def _set_docx_table_style(table):
    """设置表格边框和表头样式 — 小健 2026-06-24"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    tbl = table._tbl
    tblPr = tbl.tblPr if tbl.tblPr is not None else OxmlElement('w:tblPr')
    tblBorders = OxmlElement('w:tblBorders')
    for border_name in ['top', 'left', 'bottom', 'right', 'insideH', 'insideV']:
        border = OxmlElement(f'w:{border_name}')
        border.set(qn('w:val'), 'single')
        border.set(qn('w:sz'), '4')
        border.set(qn('w:color'), '000000')
        tblBorders.append(border)
    tblPr.append(tblBorders)
    if tbl.tblPr is None:
        tbl.insert(0, tblPr)

    header_config = get_table_header_style_config()
    if len(table.rows) > 0:
        for cell in table.rows[0].cells:
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.bold = header_config["bold"]
                    run.font.size = Pt(header_config["font_size"])
            tcPr = cell._tc.get_or_add_tcPr()
            shd = OxmlElement('w:shd')
            shd.set(qn('w:fill'), header_config["bg_color"])
            tcPr.append(shd)
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.color.rgb = RGBColor(255, 255, 255)


def _set_docx_column_widths(table, table_data):
    """设置列宽自适应 — 小健 2026-06-24"""
    from docx.shared import Inches

    if not table_data or not table_data[0]:
        return

    col_widths = calculate_column_widths(table_data, total_width=6.0)
    for ci, width in enumerate(col_widths):
        if ci < len(table.columns):
            for cell in table.columns[ci].cells:
                cell.width = Inches(width)


def _build_write_docx_llm_data(
    exec_code: str, duration_ms: int,
    file_path: str = "", detail: str = "", user_title: str = "",
    hint: str = "", para_count: int = 0, char_count: int = 0,
    table_count: int = 0, not_written: bool = False,
) -> Dict[str, Any]:
    """write_docx的llm_data构建函数 — 小欧 2026-06-22 — 小欧 2026-07-05 加hint参数"""
    _act_params = {"path": file_path}
    if user_title:
        _act_params["title"] = user_title
    if exec_code == "error":
        # 2026-10-12 小欧 - not_written 补"文件未写入"事实: 原反馈只给失败与错因,
        #   未言明磁盘状态, LLM 会误以为旧文件仍在而改走 edit/覆盖等其它路径。仅写前检查点置该标记
        #   (写期异常可能部分落盘, 不置, 避免误报)。与 write_text_file 语法阻断同口径。
        _detail = detail + ("；文件未写入磁盘(未创建新文件, 也未覆盖已有文件)" if not_written else "")
        return {
            "summary": f"写WORD{file_path}，失败",
            "action": {"tool": "write_docx", "tool_zh": "写WORD", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_WRITE_DOCX, "detail": _detail, "hint": hint if hint else "请检查路径和权限"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    return {
        "summary": f"写WORD{file_path}，成功：{para_count}段，{char_count}字符",  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(写WORD), 半角逗号改全角 — 小欧-2026-10-14
        "action": {"tool": "write_docx", "tool_zh": "写WORD", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{para_count}段，{char_count}字符", "code": "", "detail": "", "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {
            "para_count": {"value": para_count, "text": f"{para_count}段"},
            "char_count": {"value": char_count, "text": f"{char_count}字符"},
            "table_count": {"value": table_count, "text": f"{table_count}个表格"},
        },
    }




def write_docx(
    path: str,
    title: Optional[str] = None,
    content: Optional[str] = None,
    table_data: Optional[List[List[str]]] = None,
) -> Dict[str, Any]:
    """写入Word文档 — 小健 2026-06-24 支持Markdown表格+table_data互斥 — 小欧 2026-06-24 增加文件类型前置检查"""
    t0 = _time_mod.perf_counter()
    # 2026-10-17 小欧 - 路径检查走 check_path_four_level 四级合法性总入口(写入目标用 WRITE)
    ok, err = check_path_four_level(path, OpCategory.WRITE)
    if not ok:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_docx_llm_data("error", duration_ms, path, detail=err, user_title=title or "", hint="请检查输出路径", not_written=True)
        return build_error(data={}, llm_data=llm_data)

    # 文件类型前置检查（含路径检查+类型检查+模块安全检查）— 北京老陈 2026-07-09
    is_valid, error_detail, hint = check_office_file(path, allow_create=True)
    if not is_valid:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_docx_llm_data("error", duration_ms, path, detail=error_detail, user_title=title or "", hint=hint, not_written=True)
        return build_error(data={}, llm_data=llm_data)

    if content is not None:
        cs_error, _ = check_content_safety(content, "docx")
        if cs_error:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_write_docx_llm_data("error", duration_ms, path, detail=cs_error, user_title=title or "", hint="请检查content参数", not_written=True)
            return build_error(data={}, llm_data=llm_data)

    if not _check_module("docx"):
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_docx_llm_data("error", duration_ms, path, detail="python-docx库未安装", user_title=title or "", hint="请安装python-docx库", not_written=True)
        return build_error(data={}, llm_data=llm_data)

    try:
        from docx import Document

        doc = Document()

        if title:
            doc.add_heading(title, 0)

        if content:
            lines = content.split('\n')
            i = 0
            while i < len(lines):
                line = lines[i].rstrip()
                if not line:
                    i += 1
                    continue

                p = None
                if line.startswith('# '):
                    p = doc.add_paragraph(style='Heading 1')
                    _apply_inline_formatting(p, line[2:])
                elif line.startswith('## '):
                    p = doc.add_paragraph(style='Heading 2')
                    _apply_inline_formatting(p, line[3:])
                elif line.startswith('### '):
                    p = doc.add_paragraph(style='Heading 3')
                    _apply_inline_formatting(p, line[4:])
                elif line.startswith('#### '):
                    p = doc.add_paragraph(style='Heading 4')
                    _apply_inline_formatting(p, line[5:])
                elif line.startswith('##### '):
                    p = doc.add_paragraph(style='Heading 5')
                    _apply_inline_formatting(p, line[6:])
                elif line.startswith('- ') or line.startswith('* '):
                    p = doc.add_paragraph(style='List Bullet')
                    _apply_inline_formatting(p, line[2:])
                elif re.match(r'^\d{1,3}\.\s', line):  # 2026-07-31 小欧: Bug⑯修复 — 限1-3位编号, 防"2026. 销售报告"散文被误当列表并剥数字
                    p = doc.add_paragraph(style='List Number')
                    _apply_inline_formatting(p, re.sub(r'^\d+\.\s', '', line))
                elif line.startswith('|') and '|' in line[1:]:
                    table_rows, i = parse_markdown_table(lines, i)
                    if table_rows and table_rows[0]:
                        t = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
                        for ri, row_data in enumerate(table_rows):
                            for ci, cell_text in enumerate(row_data):
                                _format_cell_content(t.rows[ri].cells[ci], cell_text)
                        _set_docx_table_style(t)
                        _set_docx_column_widths(t, table_rows)
                    continue
                else:
                    p = doc.add_paragraph()
                    _apply_inline_formatting(p, line)
                i += 1

        if table_data:
            table_data = normalize_table_data(table_data)
            if table_data and len(table_data) > 0 and len(table_data[0]) > 0:
                t = doc.add_table(rows=len(table_data), cols=len(table_data[0]))
                for ri, row_data in enumerate(table_data):
                    for ci, cell_text in enumerate(row_data):
                        _format_cell_content(t.rows[ri].cells[ci], cell_text)
                _set_docx_table_style(t)
                _set_docx_column_widths(t, table_data)

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(path)

        # 段落数：排除 Document() 默认的空段落；char_count 含表格单元格文本 — 小欧 2026-07-26
        paragraph_count = sum(1 for p in doc.paragraphs if p.text.strip())
        docx_char_count = sum(len(p.text) for p in doc.paragraphs)
        table_count = len(doc.tables)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        docx_char_count += len(p.text)
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_write_docx_llm_data("success", duration_ms, str(path), user_title=title or "", para_count=paragraph_count, char_count=docx_char_count, table_count=table_count)
        # =============================================================================
        # 数据设计：file_path 从 data 移除，通过 llm_data.summary 传入 LLM observation。
        # summary 已包含文件路径: "写入Word成功: /path.docx"
        # data 为空 dict 时 formatter 不追加详情，避免冗余。
        # — 小欧 2026-07-06
        # =============================================================================
        return build_success(data={}, llm_data=llm_data,
                             other_data=declare_artifact_file({}, str(path)))
    except PermissionError as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        hint = permission_error_hint(path)
        # 小欧 2026-07-12: 此处path经Path()重赋值为WindowsPath,须str()化后传入builder,
        # 避免action.target持有Path对象触发观察格式化len()崩溃
        llm_data = _build_write_docx_llm_data("error", duration_ms, str(path), detail=str(e), user_title=title or "", hint=hint)
        return build_error(data={}, llm_data=llm_data)
    except Exception as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        hint = hint_for_write_error(e, path)
        # 小欧 2026-07-12: 此处path经Path()重赋值为WindowsPath,须str()化后传入builder,
        # 避免action.target持有Path对象触发观察格式化len()崩溃
        llm_data = _build_write_docx_llm_data("error", duration_ms, str(path), detail=str(e), user_title=title or "", hint=hint)
        return build_error(data={}, llm_data=llm_data)
