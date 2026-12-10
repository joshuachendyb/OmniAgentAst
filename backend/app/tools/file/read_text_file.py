# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 2026-10-16 - 小欧 - tool去检查化注释同步: check_for_text_tool 内合法性检查已删(归 路径安全层), 只做类型检查。
# 编辑历史:
# 2026-10-21 - 小欧 - 读前闸门：传 max_bytes=READ_INPUT_MAX_BYTES(5MiB) 给公共读取函数
#   （原为整文件进内存，几百 MB 文件会 OOM）；超限时正文后追加截断标记，
#   且两个截断原因（读入闸门 / 输出 512KB）**并存**不再互相覆盖 — 小欧-2026-10-21
"""
F1: read — 读取文本文件

从file_tools.py拆分而来，按工具分类聚合设计 — 小欧 2026-06-22
"""
# 编辑历史:
# 2026-07-20 - 小欧 - read 门限治理(章11.4):
#   1. 去除 _select_lines max_line_length
#     单行截断(Tool层零限制)
#   2. 截断收口于 observation_formatter
#     OBS_READ
#   3. MAX_READ_SIZE 依3.5改名
#     READ_INPUT_MAX_BYTES(各tool独立)
#   4. 保留3.4硬安全网防OOM,过大拒读
# 2026-07-20 - 小欧 - 门限复查:
#   1. 删未接入 _find_similar_files 死代码
#   2. 删未用 import difflib
# 2026-07-21 - 小欧 - 入参即信任: limit 校验加 ≤1000 上限(原仅<1)
# 2026-07-23 - 小欧 - 5bug修复: outlimit 截断信息中原文长度错误(先存_orig_len再截断)
# 2026-07-24 - 小欧 - 修复: warning summary嵌入full detail(三重重复) → 去掉detail
# 2026-07-25 - 小欧 - 截断治理: content[:100] → READ_INER_CJK_SAMPLE 命名常量
# 2026-07-26 - 小欧 - OOD: 确认READ_INPUT_MAX_BYTES未落地,OOM自然抛出被except捕获(同dataanalysis模式)
# 2026-07-26 - 小沈 - 修复: path参数不覆盖; hint传完整路径
# 2026-08-05 - 小欧 - 设计文档 20.3 处置: READ_OUTLIMIT_CHARS 截断补 data["truncated"]=True + truncated_reason 标记(20.3 read_text 决策项)
# 2026-08-05 - 小欧 - 4bug修复: total_lines统计被截断视图污染; 截断标记被编入行号; record_read记录被截断内容; select_lines双换行
# 2026-08-07 - 小欧 - 修复: 翻页参数(offset/limit/tail)入口强制int(), 防直接调用(read)绕过Pydantic schema时 float 参数引发 line_pager slice 崩溃
#   【病根】read(offset=1.5) 绕过 schema 验证, select_lines 收到 float → lines[start_idx:start_idx+limit] 抛 TypeError(日志09:07:09 ×2)
#   【改法】入口处 offset/limit/tail 均为 None 时跳过, 否则 int() 强转; 保持既有校验逻辑不变(无退化)
# 2026-08-09 - 小欧 - DRY合并: 本地 _try_read_file_with_encodings 与 _looks_like_mojibake 迁入公共 file_encoding.read_file_with_encodings(import别名保持调用点零改动)
#   病根: read/edit 各持一份同名编码回退读取实现且行为不一致(edit对preferred也做替换符检查, read对preferred直接返回)
#   方案: 合并为公共版(取增强语义: 所有编码统一替换符阈值+mojibake检查); 本文件删除本地两份, 以 read_file_with_encodings as _try_read_file_with_encodings 复用; 清理死import(asyncio/List/Tuple/READ_INER_CJK_SAMPLE/get_file_encoding)
# 2026-12-05 小欧 - 编码判定单源化: 读取四元组接可疑标记, 可疑时转 warning 显性告知用户
# 2026-12-07 小欧 - 提示按错误类型派生: 已指定编码/字节损坏时不让提示再说"请指定 encoding"。
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-08-13 - 小欧 - A5职责拆分: hint_* 错误提示函数/导入源改 app.tools.toolhelper.error_hints
# 2026-10-02 - 小欧 - 注册名归位: action.tool "read"→"read"(3处), 与新注册名同源
# 2026-10-05 - 小欧 - 信息顺序整改(小欧): summary/message 信息次序统一为
#   「路径 → 成功 → 用户参数(第N行起/取M行/尾部K行/编码) → 读取量(N/M行) → 字节」, 原次序把用户参数排到末尾;
#   _pi 逐条累加前导逗号改分段列表 join 且不再自带前导逗号(靠 _ps 补分隔空格), _ps 空段省略防双空格;
#   status.message 同步改「第start-end行,共total行」前置于参数段, warning 与 success 两分支同改保持一致
# 2026-10-05 - 小欧 - 单通道去 `/{total_lines}`(小欧): summary 两分支 `{n}/{total}行` 改 `{n}行`,
#   message `,共{total_lines}行` 同去, total_lines 改走 metrics 统计段(observation_formatter 跳集合同步移出
#   total_lines, 三处同批防 total_lines 从 LLM text 消失)
# 2026-10-12 小欧 - tool_zh改短名词: 读取→读文件
# 2026-10-12 小欧 - 成功message去_ps参数段: 成功:{_ps}第X-Y行 → 成功:从第X-Y行,
#   参数交content句子(message与params去重); summary仍带_ps供LLM — 小欧 2026-10-12
# 2026-10-17 小欧 - 接入 path_utils.check_path_four_level 四级合法性总入口(读类用 EXISTS)
# 2026-10-30 小欧 - offset 单独给 = 读到文件尾(取消"必须配合limit"报错):
#   原报错是在替一个真漏洞挡枪——READ_OUTLIMIT_CHARS 输出闸门只在"无任何翻页参数"时生效,
#   带 offset 的区间读全靠它挡不住, 删校验直接放开会让 offset 之后全部内容绕开闸门灌进上下文。
#   现改为: 闸门移到"窗口选定之后", 覆盖"无上界窗口(全文读 / 只给offset)", 截断后重算 line_count 防谎报;
#   limit/tail 由用户参数定上界, 不在闸门内。
# 2026-11-27 小欧 - 互斥参数归约: tail 与 offset/limit 同时传入时按 tail 执行并返回 warning(原直接 error 需多一轮 LLM 重试);
#   归约经 line_pager.reconcile_page_params 单点实现, 被忽略参数在 detail/hint 如实点名;
#   同步将各错误/警告 hint 改为可复制的动作指引(点名参数+正确写法+替代路径)。
# 2026-12-06 小欧 - 读取结果改接 ReadOutcome(可疑/有损/原因): 判定可疑与内容有损分开表述,
#   告警文案带上判定原因, 不再只给一句"可能乱码"。
# 2026-12-08 小欧 - 补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
# 2026-12-11 小欧 - action.params 编码回落实际检测编码: 用户未传 encoding 时把 used_encoding 写入 params(success/warning 两分支都传 encoding_name), 前端句子参数段恢复"文件名 | 编码X"两片段竖线 — 小欧 2026-12-11

import time as _time_mod
from pathlib import Path
from typing import Any, Dict, Optional

from app.logger import logger
from app.tools.file.file_state import record_read
from app.tools.file.file_text_reader import (
    read_file_with_encodings as _try_read_file_with_encodings,  # 小欧 2026-08-09: 本地重复实现合并入公共file_encoding
)
from app.tools.tool_constants import ERR_FILE_READ_FAILED, READ_INPUT_MAX_BYTES, READ_OUTLIMIT_CHARS
from app.tools.tool_response import build_error, build_success, build_warning
from app.tools.toolhelper.error_hints import hint_for_read_error  # 统一错误提示 - 小欧 2026-07-12
from app.tools.toolhelper.line_pager import reconcile_page_params, select_lines
from app.tools.validate.file_type_checker import check_for_text_tool
from app.utils.path_utils import (  # 2026-10-17 小欧 - 路径四级合法性总入口
    OpCategory,
    check_path_four_level,
)
from app.utils.text_utils import add_line_numbers


def _build_read_text_file_llm_data(
    exec_code: str, duration_ms: int,
    file_path: str = "", start_line: int = 1, line_count: int = 0,
    total_lines: int = 0, file_size: int = 0, detail: str = "",
    hint: str = "", encoding_name: str = "",
    user_offset: Optional[int] = None, user_limit: Optional[int] = None,
    user_tail: Optional[int] = None, user_encoding: Optional[str] = None,
) -> Dict[str, Any]:
    """read_text_file的llm_data构建函数 — 小健 2026-06-21 — 小欧 2026-06-22 — 小欧 2026-06-24 增加warning — 小沈 2026-07-05 success显示读取行范围"""
    _act_params = {"path": file_path}
    if user_offset is not None:
        _act_params["offset"] = user_offset
    if user_limit is not None:
        _act_params["limit"] = user_limit
    if user_tail is not None:
        _act_params["tail"] = user_tail
    if user_encoding:
        _act_params["encoding"] = user_encoding
    elif encoding_name:
        _act_params["encoding"] = encoding_name  # 用户未传时回落实际检测编码(句子参数段保两片段, 与 summary 同源) — 小欧 2026-12-11
    # 2026-10-05 小欧 - 信息顺序整改(小欧): _pi 由"拼在结果量尾部"改为"分段列表 join 后前置",
    #   呈现次序统一为「路径 → 成功 → 用户参数(行起/取N行/尾部N行/编码) → 读取量(行/总行) → 字节」;
    #   先说读哪一段(定位信息), 再说读回多少(结果量)。原实现逐条 if 累加前导逗号, 改 join 后无多余分隔符。
    _seg: list = []
    if user_offset is not None:
        _seg.append(f"第{user_offset}行起")
    if user_limit is not None:
        _seg.append(f"取{user_limit}行")
    if user_tail is not None:
        _seg.append(f"尾部{user_tail}行")
    if encoding_name:
        _seg.append(f"编码{encoding_name}")
    _pi = "，".join(_seg) if _seg else ""
    # 2026-10-05 小欧 - 参数段前置 + 空段不产生双空格: _pi 为空(无 offset/limit/tail/编码)时省略该段
    _ps = f"{_pi} " if _pi else ""
    if exec_code == "error":
        return {
            "summary": f"读文件{file_path}，失败",
            "action": {"tool": "read", "tool_zh": "读文件", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": ERR_FILE_READ_FAILED, "detail": detail, "hint": hint if hint else "请检查文件路径和参数"},  # 2026-10-14 小欧 - hint 去赘:"是否正确"三字多余 — 小欧-2026-10-14
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning":
        return {
            "summary": f"读文件{file_path}，成功：{_ps}{line_count}行，{file_size}字节",  # 2026-10-14 小欧 - warning 分支补字节(与成功分支同口径, file_size 入参直取) — 小欧-2026-10-14
            "action": {"tool": "read", "tool_zh": "读文件", "params": _act_params},
            "status": {"exec_code": "warning", "message": f"完成但有警告：{detail}", "code": "", "detail": detail, "hint": hint if hint else "请按警告内容调整翻页参数；读尾部请用 tail=N，读前 N 行请用 limit=N"},
            "duration_ms": duration_ms,
            "metrics": {
                "lines": {"value": line_count, "text": f"{line_count}行"},
                "total_lines": {"value": total_lines, "text": f"{total_lines}行"},
                "bytes": {"value": file_size, "text": f"{file_size}字节"},
            },
        }
    end_line = start_line + line_count - 1
    if total_lines == 0:
        _result_text = "文件为空" if not encoding_name else f"文件为空，编码：{encoding_name}"
        hint_text = ""
    elif line_count == 0:
        _result_text = "已无更多内容，当前读取结果为空"
        hint_text = "已到文件末尾，没有更多内容；请改用 offset/tail 重读，或结束本轮读取"
    elif line_count < total_lines:
        _result_text = f"从第{start_line}-{end_line}行"
        # 2026-11-27 小欧 - hint 给可下一轮直接复制的具体参数(原只说"继续读取", LLM 还得自己算行号)
        _next = f"offset={end_line + 1}" + (f", limit={user_limit}" if user_limit is not None else "")
        hint_text = f"下次传 {_next} 继续读取后续内容" if end_line < total_lines else ""
    else:
        _result_text = f"从第{start_line}-{end_line}行"
        hint_text = ""
    return {
        "summary": f"读文件{file_path}，成功：{_result_text}；{_ps}{line_count}行，{file_size}字节",
        "action": {"tool": "read", "tool_zh": "读文件", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{_result_text}", "code": "", "detail": "", "hint": hint_text},
        "duration_ms": duration_ms,
        "metrics": {
            "lines": {"value": line_count, "text": f"{line_count}行"},
            "total_lines": {"value": total_lines, "text": f"{total_lines}行"},
            "bytes": {"value": file_size, "text": f"{file_size}字节"},
        },
    }


async def read(
    path: str,
    offset: Optional[int] = None,
    limit: Optional[int] = None,
    tail: Optional[int] = None,
    encoding: Optional[str] = None,
) -> Dict[str, Any]:
    """读取文本文件 — 小沈 2026-05-25 重构拆分 — 小欧 2026-06-22 独立文件 — 小健 2026-06-24 增加文件类型前置检查 — 小欧 2026-06-28 新增tail参数替代offset负数 — 小欧 2026-07-11 路径参数统一为path — 小欧 2026-12-06 编码可疑转warning
    offset: 起始行号(正数); 不传limit时读到文件尾(超过输出上限则截断并标记)
    limit: 读取行数(1-1000)
    tail: 读取尾部N行（不能与offset/limit同时使用；误同时传入时按 tail 执行并忽略其余，返回警告）"""
    # 路径参数统一为path,桥接到内部变量file_path — 小欧 2026-07-11
    file_path = path
    # 修复: 翻页参数强制int, 防直接调用(read)绕过Pydantic schema时 offset=1.5 引起 slice 崩溃 — 小欧 2026-08-07
    #   日志证据: 09:07:09 line_pager.py:69 slice indices must be integers (Offset 1.5)
    if offset is not None:
        offset = int(offset)
    if limit is not None:
        limit = int(limit)
    if tail is not None:
        tail = int(tail)
    # 2026-11-27 小欧 - 越界容错下沉工具层: 先 clamp 再归约, 保证 notice 里的值是实际执行值
    #   (否则 tail=0 与 limit=10 同时传入时, 归约 notice 会写"按 tail=0 读", 而实际 clamp 后读1行, 自相矛盾);
    #   边界外的出路只有工具知道(read 的分页语义), 引擎层只做通用校验, 越界事实记入 notice 不终止执行。
    _bounds_notice = []
    if limit is not None and (limit < 1 or limit > 1000):
        _fixed = 1 if limit < 1 else 1000
        _bounds_notice.append(
            f"limit={limit} 超出 [1,1000]，已按边界值 {_fixed} 执行；"
            f"需要更多行请用 offset+limit 分页（如 offset=1001, limit=1000）"
        )
        limit = _fixed
    if tail is not None and tail < 1:
        _bounds_notice.append(f"tail={tail} 小于1，已按 1 执行（读最后1行）")
        tail = 1
    if offset is not None and offset < 1:
        _bounds_notice.append(f"offset={offset} 小于1，已按 1 执行（从第1行起）")
        offset = 1
    # 2026-11-27 小欧 - 互斥归约: 原 error 分支改为"tail 优先 + warning 明示", 省一轮 LLM 重试且不隐瞒被忽略参数
    offset, limit, tail, _reconcile_notice = reconcile_page_params(offset, limit, tail)
    t0 = _time_mod.perf_counter()
    # 2026-10-17 小欧 - 路径检查走 check_path_four_level 四级合法性总入口(读类用 EXISTS)
    ok, err = check_path_four_level(file_path, OpCategory.EXISTS)
    if not ok:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_read_text_file_llm_data("error", duration_ms, file_path, detail=err, hint="read 的 path 须为存在的文本文件绝对路径；请确认路径拼写，或先用 find/listdir 确认文件是否存在", user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding)
        return build_error(data={}, llm_data=llm_data)
    try:
        # 文件类型前置检查 — 小健 2026-06-24(2026-10-16 小欧: 其内含 validate_path 存在性校验已随 tool去检查化删除, 现只做类型检查)
        is_valid, error_detail, suggested_tool = check_for_text_tool(file_path, check_content=True)
        if not is_valid:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            if suggested_tool:
                _hint = f"建议使用{suggested_tool}工具"
            elif suggested_tool == "":
                _hint = "请检查文件路径和文件名是否正确"
            else:
                _hint = "请检查文件路径是否存在及是否为文本格式"  # 2026-10-14 小欧 - 修谎报: None 分支含"文件不存在"(谈类型是错的);"其他工具"空话, 点名查什么 — 小欧-2026-10-14
            llm_data = _build_read_text_file_llm_data("error", duration_ms, file_path=file_path, detail=error_detail, hint=_hint, user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding)
            return build_error(data={}, llm_data=llm_data)

        if encoding is not None:
            try:
                "".encode(encoding)
            except LookupError:
                duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                llm_data = _build_read_text_file_llm_data(
                    "error", duration_ms, file_path=file_path,
                    detail=f"不支持的编码：{encoding}",
                    hint="请使用正确的编码名称,如utf-8/gbk",
                    user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding,
                )
                return build_error(data={}, llm_data=llm_data)

        _p = Path(file_path)

        file_size = _p.stat().st_size

        # 2026-10-21 小欧 - 读前闸门（防 OOM）：原来整文件读进内存（几百 MB 文件会炸），
        #   现在按 READ_INPUT_MAX_BYTES 截断读取；超限时如实告知 Agent"只读到前 N"。
        _read_capped = file_size > READ_INPUT_MAX_BYTES
        _read_outcome = await _try_read_file_with_encodings(
            _p, encoding, max_bytes=READ_INPUT_MAX_BYTES
        )
        content, used_encoding, error = _read_outcome.content, _read_outcome.encoding, _read_outcome.error
        _encoding_suspect = _read_outcome.suspect or _read_outcome.lossy
        _encoding_reason = _read_outcome.reason
        # 修复: 保存原始content用于record_read — 小欧 2026-08-05 4bug修复
        _original_content = content
        # 修复: 截断前计算真实总行数(必须在if外初始化, 否则翻页/空文件场景NameError) — 小欧 2026-08-05
        _real_total_lines = len(content.splitlines()) if content else 0
        # outlimit: 无上界窗口(全文读 / 只给offset读到文件尾)在窗口选定后统一截断 — 小欧-2026-10-30
        #   limit/tail 有用户给定上界, 不入此闸门。
        _outlimit_truncated = False
        _outlimit_marker = ""
        # 2026-10-21 小欧 - 读前闸门命中（文件 > READ_INPUT_MAX_BYTES）：只读到前 N 字节，
        #   如实告知 Agent（否则它会以为读全了 → 结论建立在残缺数据上）。
        _input_capped_marker = ""
        if _read_capped:
            _input_capped_marker = (
                f"... (文件超过读入上限 {READ_INPUT_MAX_BYTES} 字节, 只读到前 "
                f"{READ_INPUT_MAX_BYTES} 字节; 建议用 offset/limit 分段读取) ..."
            )
        if error:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_read_text_file_llm_data("error", duration_ms, file_path=file_path, detail=error, hint="文件编码无法识别，请尝试指定 encoding 参数", user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding)
            return build_error(data={}, llm_data=llm_data)

        lines = content.splitlines(keepends=False)
        _data = select_lines(lines, offset, limit, tail)
        # 2026-10-30 小欧 - 输出闸门移到"窗口选定之后", 覆盖无上界窗口:
        #   无参数(全文) 或 只给 offset(读到文件尾) 才是无上界; limit/tail 有用户上界不截。
        #   截断后必须重算 line_count, 否则 summary/metrics 报的行数与正文实际内容不符(谎报)。
        if limit is None and tail is None:
            _win = _data.get("content", "")
            _orig_len = len(_win)
            if _orig_len > READ_OUTLIMIT_CHARS:
                # 修复: 截断标记与正文分离, 编号后再追加(避免标记被编入行号) — 小欧 2026-08-05
                _win = _win[:READ_OUTLIMIT_CHARS]
                _data["content"] = _win
                _data["line_count"] = len(_win.splitlines())
                _outlimit_marker = f"... (内容已截断: 原文{_orig_len}字符, 保留{READ_OUTLIMIT_CHARS}字符) ..."
                _outlimit_truncated = True
        _data["encoding"] = used_encoding
        # =============================================================================
        # 数据设计：line_count/total_lines 从 data pop 出，通过 llm_data.metrics 传给 summary
        # summary 示例: "读文件/path，成功：20行，1024字节"
        # — 小欧 2026-07-06 18:46:13
        # =============================================================================
        _line_count = _data.pop("line_count", 0)
        _total_lines = _data.pop("total_lines", 0)
        # 修复: 使用真实total_lines而不是截断视图的total_lines
        if _real_total_lines:
            _total_lines = _real_total_lines
        _warning = _data.pop("warning", None)
        if _encoding_suspect:
            _enc_msg = "编码判定可疑, 内容可能乱码" if _read_outcome.suspect else "内容有损, 存在无法解码的字节"
            if _encoding_reason:
                _enc_msg = f"{_enc_msg}（{_encoding_reason}）"
            # 出口按错误类型派生: 已指定编码/字节损坏时不能再让用户"指定编码" — 小欧 2026-12-07
            if encoding:
                _enc_action = "已按指定编码读取；若内容异常请换正确编码或修复原始字节"
            elif _read_outcome.lossy:
                _enc_action = "原文件含无法解码字节；请用正确 encoding 重读，或修复原始字节"
            else:
                _enc_action = "请用 encoding 参数指定正确编码后复核"
            _warning = "; ".join(p for p in (_warning, f"{_enc_msg}；{_enc_action}") if p)

        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)

        # 2026-11-27 小欧 - 归约/越界 notice 与既有 warning 并存(不互相覆盖, 同截断原因并存口径):
        #   有 notice 时强制走 warning 分支, detail 合并, hint 给 LLM 可下一轮直接复制的参数写法。
        _param_notice = "; ".join(_bounds_notice)
        _all_notice = "; ".join(p for p in (_reconcile_notice, _param_notice) if p)
        if _all_notice:
            _warning = "; ".join(p for p in (_warning, _all_notice) if p)
        if _warning:
            warning_hint = ""
            if "空文件" in _warning:
                warning_hint = "文件为空，无需使用行选择参数，请直接读取全文"
            elif "超出文件范围" in _warning:
                warning_hint = f"offset 超出文件总行数 {_total_lines}；请改用 tail=N 从尾部读取"
            if _reconcile_notice:
                _reconcile_hint = (
                    f"下次只传 tail={tail} 即可；若要读文件前 N 行请只传 limit=N，"
                    f"若要从第 N 行起读 M 行请传 offset=N, limit=M"
                )
                # 2026-11-27 小欧 - 与既有 warning hint 合并而非覆盖(空文件+归约并存时两条都要给用户)
                warning_hint = "；".join(p for p in (warning_hint, _reconcile_hint) if p)
            if _param_notice:
                warning_hint = "；".join(
                    p for p in (warning_hint, "越界参数已按边界值执行；下次请直接传允许范围内的值") if p
                )
            if _encoding_suspect:
                _hint_enc = ("已指定编码仍未解决，请换正确编码或修复原始字节" if encoding
                             else "请用 encoding 参数指定正确编码(如 utf-8/gbk)后重试")
                warning_hint = "；".join(p for p in (warning_hint, _hint_enc) if p)
            llm_data = _build_read_text_file_llm_data(
                "warning", duration_ms, file_path=file_path,
                line_count=_line_count, total_lines=_total_lines, file_size=file_size, detail=_warning,
                hint=warning_hint, encoding_name=used_encoding or "",
                user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding,
            )
            _data.pop("start_line", None); _data.pop("end_line", None)
            _data.pop("offset", None); _data.pop("limit", None); _data.pop("tail", None)
            _data.pop("encoding", None)
            return build_warning(data=_data, llm_data=llm_data)

        line_offset = _data.get("start_line", 1)

        llm_data = _build_read_text_file_llm_data(
            "success", duration_ms, file_path=file_path,
            start_line=line_offset, line_count=_line_count,
            total_lines=_total_lines, file_size=file_size,
            encoding_name=used_encoding or "",
            user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding,
        )
        raw = _data.get("content", "")
        if raw:
            # 修复: 正文与截断标记分离存储, 标记不编入行号, 编号后追加 — 小欧 2026-08-05
            _data["content"] = add_line_numbers(raw, offset=line_offset)
            if _outlimit_marker:
                _data["content"] = _data["content"] + "\n" + _outlimit_marker
            if _input_capped_marker:
                _data["content"] = _data["content"] + "\n" + _input_capped_marker

        _data.pop("start_line", None); _data.pop("end_line", None)
        _data.pop("offset", None); _data.pop("limit", None); _data.pop("tail", None)
        _data.pop("encoding", None)
        if _outlimit_truncated or _read_capped:
            # 2026-10-21 小欧 - 两个截断原因**并存**（原先后者覆盖前者 → 丢掉"输出也截了"的信息）
            _reasons = []
            if _outlimit_truncated:
                _reasons.append(f"内容超{READ_OUTLIMIT_CHARS}字符已截断(原文{_orig_len}字符)")
            if _read_capped:
                _reasons.append(
                    f"文件超过读入上限{READ_INPUT_MAX_BYTES}字节, 只读到前{READ_INPUT_MAX_BYTES}字节"
                )
            _data["truncated"] = True
            _data["truncated_reason"] = "; ".join(_reasons)
        record_read(file_path, _original_content)

        # ---- observation_formatter route -------------------------------------------
        # branch: #2 raw str
        # trigger: "content" in data and isinstance(data["content"], str)
        # handler: inline — 直接返回 data["content"], OBS_MAX_STRING_LENGTH 截断
        # file:    observation_formatter.py:117-122
        # ------------------------------------------------------------------------------
        return build_success(data=_data, llm_data=llm_data)

    except Exception as e:
        logger.error(f"read failed: {file_path}: {e}")
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_read_text_file_llm_data("error", duration_ms, file_path=file_path, detail=str(e), hint=hint_for_read_error(e, file_path), user_offset=offset, user_limit=limit, user_tail=tail, user_encoding=encoding)  # 统一错误提示 - 小欧 2026-07-12
        return build_error(data={}, llm_data=llm_data)
