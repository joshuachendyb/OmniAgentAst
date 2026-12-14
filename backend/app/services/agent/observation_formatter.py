# -*- coding: utf-8 -*-
# 编辑历史:
# 记录 2026-07-13 小欧 观测格式化兜底WARNING降级DEBUG并加非dict防御
# 记录 2026-07-14 小沈 grep匹配内容与上下文行截断防OOM
# 记录 2026-07-15 小欧 常量归一化治理: snippet/HTML摘要/sysinfo字段截断改引用tool_constants, 功能零退化
# 记录 2026-07-17 小欧 修复_format_items丢弃url: 原if desc/elif url二选一在有snippet时丢弃url, 致searchweb等"搜索→打开"工作流LLM拿不到URL无法fetchpage而空转(实测task-2ffbc517: 28分钟/1922s/11次LLM调用/重复63%); 改为desc与url并存输出(url为fetchpage必需入参), 功能零退化
# 2026-07-18 小欧 修正注释与fallback顺序一致
# 2026-07-20 小欧 _format_matches 改行×列(200行/150字符): 累计渲染行超出上限则截断并在末尾追加两态说明(有截断⚠已截断/无截断✓无截断-完整); 单行超宽尾部截断, 解决旧逻辑按单串10000字符截断致内容过大被整体丢弃、LLM 看不到匹配结果的问题
# 2026-07-20 小欧 _format_matches 无截断时仅输出"✓ 无截断-完整"一行, 不再附加冗余截断明细; 有截断明细行去除多余花括号与错配标点
# 2026-07-20 小欧 _format_shell_result 改行×列(200行/1000字符): 仿 _format_matches 截断收口, 末尾追加两态说明(有截断⚠已截断/无截断✓无截断-完整); 删除 OBS_MAX_STRING_LENGTH 单串截断, 解决 shell 长输出被盲截尾部问题
# 2026-07-20 小欧 _format_fetchpage_result 新增(fetchpage 专属行×列 OBS_FETCHPAGE_MAX_ROWS=200/OBS_FETCHPAGE_MAX_ROW_CHARS=500 + 两态说明); #2 raw str handler 按 action.tool=="fetchpage" 分流, read 维持 OBS_MAX_STRING_LENGTH 不变
# 2026-07-20 小欧 _format_read_result 新增(read 专属行×列 OBS_READ_MAX_ROWS=1000/OBS_READ_MAX_ROW_CHARS=2000 + 两态说明); #2 raw str handler 按 action.tool=="read" 分流, OBS_MAX_STRING_LENGTH 退为未知 content 工具兜底
# 2026-07-20 小欧 listdir: _format_entries 改专属行×列(OBS_LISTDIR_MAX_ROWS=500/OBS_LISTDIR_MAX_ROW_CHARS=300) + 两态说明(truncated=显示域行×列截断 或 Tool层deadline截断 data.truncated); 空目录独立分支返回"(空目录)"不显示两态行; 删除 OBS_MAX_DISPLAY_ITEMS 引用(已由 OBS_LISTDIR_* 专属取代)
# 2026-07-20 小欧 门限复查: #11 _format_shell_result 移除 meta 行(shell_type/duration_ms/rc), 改由 _format_llm_data 在 llm_data 段统一呈现(退出码/耗时/shell类型); data 详情仅 stdout/stderr+两态, 严禁与 llm_data 段重复显示(原 #11 从 data 取恒为默认空值 powershell/0ms, 既错又重复)
# 2026-07-20 小欧 门限复查: _format_llm_data 渲染 llm_data 顶层 "diff" 加行×列收口(OBS_EDIT_MAX_ROWS/CHARS)+两态; write 的 diff 改放 llm_data 顶层经此呈现, edit 的 diff 统一走 data["diff"]→#24, 二者均单行×列收口、严禁重复
# 2026-07-20 小欧 httpget ②修复: _format_httpget_result 识别 _truncated 模式(安全截断), 醒目标示 _reason+⚠, 确保LLM知悉截断原因(零错觉); 正常 body 维持 json.dumps+行×列收口不变
# 2026-07-20 小欧 门限分工核查: 修正映射表+对照截断表4处注释常量值 10000→1000(OBS_MAX_STRING_LENGTH)/500→200(OBS_MAX_DISPLAY_ITEMS)/2000→1000(OBS_HTTPGET_MAX_ROW_CHARS)/200→100(OBS_SEARCHWEB_MAX_ROWS), 对齐 tool_constants.py 实际定义值
# 2026-07-20 小欧 读取类自然单位治理: #10 改路由→_format_pdf_result(#10a PDF页感知, read_pdf专属, page=N翻页+前3页预览+逐页"--- 第N页 ---", INER_READ_PDF_MAX_PAGES=200安全网) / _format_prose_result(#10b 段落/文本行窗口, read_docx+clipboard_ctl适用, 两态说明+取页提示); _format_tree 层级感知截断(每节点子项封顶OBS_TREE_MAX_CHILDREN+总行封顶OBS_TREE_MAX_ROWS, 基于statistics计数); _format_slides 单页改行×列(OBS_PPTX_*); 映射表注释同步更新
# 2026-07-20 小欧 单行超宽标注: _format_prose_result 与 _format_read_result 对超宽行追加 "…(该行超宽已截断, 原N字符)" 标注, 避免 LLM 被静默截断误导(对应 test_long_lines 期望); 与 Tool 层零限制(3.7)一致——截断唯一收口于 formatter
# 2026-08-05 小欧 修复: compress 触发字段 "compression_ratio"→"compression_level"
#   【病根】compress_files.py safe_data 去噪剥掉 compression_ratio(与llm_data ratio重复), 原 trigger 永不成立 → #18 成死代码
#   【解决】改 data 恒在且 compress 独有字段 compression_level, #18 分支恢复工作; 去噪不复原大文件列表/ratio
# 2026-08-18 - 小健 - 修复(同源补全): status/action 可能为 str(工具实现不规范), 全文件 .get("action",{}).get("tool")/.get("status",{}).get 共4处 + _format_llm_data 统一收敛 _safe_llm_sub 防御 AttributeError; 实测 _truncation_msg({"action":"...STR"}) 原崩已修
# 2026-08-18 - 小健 - target截断收敛: _format_llm_data 中 target 截断由手写[:200]+"..."改为公共 truncate_text(target,200,suffix="..."), 与action侧(按设计不截断)消除手写分歧, 满足复用优先
# 2026-08-18 - 小健 - target去重: 新增 _tool_target(llm_data) 助手, 收敛 _format_llm_data 与 4 个 per-tool formatter 共 5 处 llm_data.action.target 重复读取(DRY), 并补齐 per-tool formatter 缺失的 str action 防御
# 2026-08-18 - 小欧 - 补全(同源防御): _safe_llm_sub / _format_llm_data / format_llm_observation 三处入口补 llm_data 顶层非 dict(str 等工具实现不规范真值) 前置归一为空 dict, 防下游 .get('…') 崩——原 (llm_data or {}) 仅防 None/空值, 真值 str 仍触发, 与 _safe_llm_sub 同源
# 2026-10-02 - 小欧 - 注册名收敛: _truncation_msg 分流 edit→edit(按 action.tool 新注册名)
# 2026-10-05 - 小欧 - 信息无损优先: ①metrics通用渲染(此前完全不渲染, 未拼进summary的数字LLM拿不到) ②error分支补data未覆盖键段(detail非空时data被跳过, 遮蔽deleted_files等部分成功信息) ③diff双通道固化"二选一"约束注释 ④message/summary叠字去重(前缀同义与完全同义均去重, 语义不同保双段)
# 2026-10-05 - 小欧 - 新增 _TARGET_KEYS_BY_TOOL 按工具名覆盖 target 取键优先级(未列走 FALLBACK), 修多参工具固定序显示不准; 新工具只加一行。
# 2026-10-05 - 小欧 - _METRICS_RENDERED_BY_HANDLER 移出 total_lines(改走统计段通用渲染);
#   read_docx 的 hint 去「共 N 行」防统计段双出(单通道)
# 2026-10-14 - 小欧 - _format_searchtool_results: 每项渲染为"工具名: 能力描述", 不带分类(分类对LLM无意义);
#   搜到几个组织几个(≤TOOL_SEARCH_INER_RESULTS_TOP)。data.matches 仍保留 category, 注入链路依赖它。
# 2026-10-30 - 小欧 - _format_read_result 补 truncated_by_tool 入参(#2 raw str handler 透传 data["truncated"]):
#   工具层截断(READ_OUTLIMIT_CHARS / 5MiB 读入闸门)此前只在正文尾部留标记, 截断后剩余行数 < OBS_READ_MAX_ROWS 时
#   页脚仍打 "✓ 无截断-完整", 与正文标记矛盾(内容看起来完整) —— 页脚判定纳入工具层截断。
# 2026-10-31 - 小欧 - 同源收口: 删除本模块 _safe_llm_sub(与 toolhelper.tool_utils 各写一份
#   类型防御, DRY 违反), 8 处调用改调 app.utils.type_utils.safe_sub_dict(单一真源); 判断语义完全一致
#   (非 dict 顶层/子值一律归一为空 dict), 零行为变更。
# 2026-11-19 - 小欧 - #5 rows 分支注释补登 schedule: 其 data.rows(二维数组, 无 columns)走 _format_rows 无列名分支,
#   输出"事项 | 完成标志"; 复用现有 formatter, 零行为变更。
# 2026-11-19 - 小欧 - #21 fallback 分支注释补登 question: 其 data={answers,questions} 无专属分支,
#   走 _format_scalar_data 键值对展示; 答案真值已在 llm_data.summary, 不新增专属 formatter — 小欧-2026-11-19
# 2026-11-29 - 小欧 - subagent 专属 formatter: data.summary(final.response全文)不再走#21 scalar截断, 直接全文返回供父LLM整合
# 2026-11-30 - 小欧 - _format_llm_data 建议行扩到 success: hint 语义=下一步可做动作, 成功态也渲染(空串不渲染, 零噪音);
#   _TARGET_KEYS_BY_TOOL 补 memory_* 处理对象取键(mem_handle/title/query), 修正观察首行"处理对象"为空。
# 2026-12-02 小沈 - 复核整改: _tool_target docstring 去除流程/文号等非技术术语, 仅留技术说明。
# 2026-12-05 - 小欧 - subagent 详情正文键名由误名 summary 改为 content(与 read/fetchpage 对齐); 专属分支前置到通用 content 分支之前, 保证全文不截
# 2026-12-06 - 小欧 - 修正上述分支注释: summary 已回归结论摘要(非短状态); 仅注释不改逻辑
# 2026-12-06 08:42 小欧 - subagent 正文键名 content→response(对齐 FinalStep.response 来源): 专属分支判定同步改 data.response, 前置保证全文不截
# 2026-12-08 小欧 - 观察行去叠字收敛: status.message 归一化为三态词后与首行"执行结果"完全重复,
#   三态词不再拼入观察行; 非三态词(未收敛返回)仍按原 startswith 去叠字逻辑保留, 信息不丢。
# 2026-12-14 小欧 - error 详情段统一(北京老陈令): detail 非空分支取消 JSON 补丁段, 改与 detail 空分支
#   同一通道(错误详情 + format_data_detail 文本渲染); OBS_ERROR_SUPPLEMENT_MAX_CHARS 随之删除 — 小欧-2026-12-14
# 2026-12-14 小欧 - handler 形状键收口(北京老陈令): xlsx 渲染 sheet_name/sheet_names(含多 sheet 分支复用)、
#   matches 渲染 truncated_reason、rows 渲染 truncated_reason/warnings、shell 渲染 _truncated(无内嵌标记时)
#   与 _encoding_warning(success 态注记), 只补各 handler 自有形状键, 不加通用兜底 — 小欧-2026-12-14
# 2026-12-14 小欧 - 头部加 data 形状契约铁规(北京老陈令): 工具侧先选 formatter 已有类型组装 data,
#   全部不适配才新增专用分支; 新增/修改 tool 必须遵守 — 小欧-2026-12-14
# 2026-12-14 小欧 - 注释规范清理(北京老陈令): 删除头部历史与正文注释中的禁用字样
#   (流程称谓、文档与章节引用、定案字样)并保留条目日期署名与事实; 订正映射表与截断对照表过期数值
#   (read/listdir/grep/tree/shell/xlsx 按现常量) — 小欧-2026-12-14
# 2026-12-14 小欧 - 代码复核整改(北京老陈令): error 分支两处追加合一、rows warnings 类型守卫、
#   matches 空列表截断原因不丢、清孤儿序号 — 小欧-2026-12-14
# 2026-12-14 小欧 - 两态单选统一(北京老陈令): find/matches/searchtool 三 handler 改为截断与完整二选一呈现
#   (显示截断或工具层截断任一成立即截断态, 不再同现「✓无截断-完整」与「⚠工具层截断」; searchtool 无原因时补完整标记), case 坐实后整改。
# 2026-12-14 小欧 - 三审整改: error 帽收回补段作用域(detail 空分支唯一详情不再被 600 帽截断)+省略字符数按实际截断计、补段判据去键名子串、shell 工具层截断与完整标记单选、find/searchtool 空列表保留截断原因、matches str 分支补行列帽 — 小欧-2026-12-14
"""
observation_formatter — 工具结果格式化为LLM observation文本

【铁规·data 形状契约 — 必须遵守 — 小欧 2026-12-14】
工具返回的 data 不是任意 dict。新增或修改 tool 时, 必须先看 format_data_detail 已支持的
格式类型, 选一种适合自己的形状组装 data(见下方工具映射表); 已有类型全部不适合时, 才在
本文件新增专用 data detail 格式分支(handler + 分发 + 映射表登记)。禁止先造任意 dict 再让
formatter 猜形状。handler 必须渲染其形状的全部键; 元数据键走 llm_data 段呈现, 同一信息
禁止在 data 段与 llm_data 段重复呈现。

【Phase 1 v6.0 重写 — 小欧 2026-06-21】
format_llm_observation 改为 (data, llm_data) 签名，三段式输出
新增 format_data_detail 按 data 类型自动渲染可读文本
删除旧函数: _extract_display_data/_append_data/_format_summary_parts/
  build_execution_result_dict/extract_status/_format_result_observation/
  _format_success_observation/_format_warning_observation/_format_error_observation/
  _build_base_text/_append_warning/_append_hint/_prevent_json_oom/_get_failure_hint

设计原则:
- 工具返回原始data，不做截断（工具层如果有 need_full_data=True，完整数据走 other_data）
- 安全兜底:format_data_detail加try-except确保不崩
- 三段式:观察行 + 结果行 + 详情行
- 【铁规 v2】observation_formatter 做安全截断（防 LLM observation 过大），
-   完整数据由前端 yield 层 + other_data 承载。截断常量见 tool_constants.py

工具 → handler 映射（全部 63 个工具）:
 工具            data 键                        命中 handler              formatter上限(机器二)                  tool上限(机器一)
  ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
  read        {content: str}                 #2-read              OBS_READ_MAX_ROWS=1000/OBS_READ_MAX_ROW_CHARS=2000  INER_READ_READ_SIZE=10MB保留为硬安全网(文件过大拒绝, 不截断)
  fetchpage       {content: str}                 #2-fetchpage             OBS_FETCHPAGE_MAX_ROWS=200/OBS_FETCHPAGE_MAX_ROW_CHARS=500  WEB_FETCH_MAX_CHARS 已删除(正文零截断, 显示域行×列收口)
  edit        {diff: str}                    #24 edit             OBS_EDIT_MAX_ROWS=200/OBS_EDIT_MAX_ROW_CHARS=1000  INER_EDIT_READ_SIZE=10MB保留为硬安全网(文件过大拒绝, 不截断); diff 零截断, 显示域行×列收口
  write       {content_preview: str}          #23 write           Tool 层 _build_content_preview 文首50+文末50 预览(用户定案恢复); 简单拼接 "已写入内容\n"+preview, 无 OBS_WRITE_*(无截断/无死代码)
   clipboard_ctl   {text: str}                    #10b 文本行窗口          OBS_READ_MAX_ROWS=1000/OBS_READ_MAX_ROW_CHARS=2000  N/A
   read_pdf        {text: str, ...}               #10a PDF页感知          OBS_PDF_MAX_ROWS=150/OBS_PDF_MAX_ROW_CHARS=1000  页数不限(page=N取指定页, 保留"--- 第N页---"标记)
   read_docx       {text: str, ...}               #10b 段落窗口           OBS_READ_MAX_ROWS=1000/OBS_READ_MAX_ROW_CHARS=2000  字符数不限(offset/limit续读)
  read_xlsx       {headers, rows}                #25 read_xlsx            无显示域截断(无offset分页, 行/列全展示); XLSX_OUTLIMIT_ROWS_MAX=1000硬安全网(超上限置truncated, 不删)
  query_sql       {columns, rows}                #5 _format_rows          行: OBS_MAX_DISPLAY_ITEMS=200         limit=50
  filter_data     {columns, rows}                #5 _format_rows+columns  行: OBS_MAX_DISPLAY_ITEMS=200         top_n(用户指定,无默认)
  listdir         {entries}                      #3 _format_entries       项: OBS_LISTDIR_MAX_ROWS=500          返回全部条目(无Tool层分页, 有offset可翻页); 显示域行×列OBS_LISTDIR_*收口
  find            {matches}                      #9b _format_find_results 项: OBS_FIND_MAX_ROWS=200        返回全部匹配(deadline超时保护), 显示域行×列收口
  grep            {matches}                      #9 _format_matches       项: OBS_GREP_MAX_ROWS=200/OBS_GREP_MAX_ROW_CHARS=150  GREP_OUTLIMIT_MATCHES_MAX=2000截断置标记
  searchweb       {items}                        #4 _format_items         项: OBS_SEARCHWEB_MAX_ROWS=100     返回全部(num_results≤50); 显示域行×列(snippet 500字符)
  search_memory   {results}                         _format_memory_results 条: OBS_MEMORY_MAX_ROWS=100      top_k(工具侧); 显示域条目×正文行×列(OBS_MEMORY_*)
  event_log       {events}                       #8 _format_events        条: OBS_MAX_DISPLAY_ITEMS=200         max_events=50
  searchtool      {matches}                      #9c _format_searchtool   项: OBS_MAX_DISPLAY_ITEMS=200         small(内置)
  get_db_schema   {tables}                       #6 _format_schema        张表: OBS_MAX_DISPLAY_ITEMS=200       不限
  shell           {stdout, stderr, ...}          #11 shell stdout         OBS_SHELL_MAX_ROWS=200/OBS_SHELL_MAX_ROW_CHARS=1000          不限
  timer_list      bare list                      non-dict str()           N/A                                  N/A
  list_tasks      {tasks, ...}                   #14 tasks table          行: OBS_MAX_DISPLAY_ITEMS=200         max_results=100
  window_info     {windows}                      #15 windows table        行: OBS_MAX_DISPLAY_ITEMS=200         不限
  read_pptx       {slide_count, slides}           #16 slides items        页: OBS_MAX_DISPLAY_ITEMS=200         页数不限
  sysinfo         {basic, cpu, ...}               #17 sysinfo sections     每段10项                             不限
  compress        {compression_ratio, ...}        _format_compress_result  OBS_MAX_STRING_LENGTH=1000          N/A
  httpget         {status_code, ...}              _format_httpget_result   OBS_HTTPGET_MAX_ROWS=200/OBS_HTTPGET_MAX_ROW_CHARS=1000  N/A
  analyze_data    {statistics, ...}               _format_analyze_data     转置表格(无行数限制)                    top_n(用户指定,默认None)
   ── _format_scalar_data ──
   36 tools        {key: scalar, ...}              _format_scalar_data     OBS_MAX_STRING_LENGTH=1000(值)       N/A
                                                                           OBS_DICT_MAX_KEYS=100(键)

【注意】listdir 的 offset 分页由工具层自行处理（tools/file/）, formatter 仅展示当前 page;
  find 自 2026-07-20 起返回全部匹配(offset 仅作跳过, 无条数上限), formatter 按 OBS_FIND_MAX_ROWS 行×列收口。

Author: 小欧 2026-06-21; 小欧 2026-07-04 更新映射表; 小欧 2026-07-05 修复4处缺陷, 新增专用handler分组; 小欧 2026-07-05 拆分compress/httpget/analyze_data专用handler

  小欧 2026-07-20 edit 专属handler(#24 _format_edit_result + OBS_EDIT_MAX_ROWS/CHARS + 两态说明); edit 由#21 fallback移出为专属handler; 映射表/截断对照表同步
  小欧 2026-07-20 readmedia 专属handler(#13 _format_readmedia_result); base64 为二进制编码非可读文本, 用户定案不按文本行×列处理, 回退为仅元数据+base64字符数摘要(原行为), 不新增 OBS_READMEDIA_*(避免死代码); INER_READMEDIA_READ_SIZE 保留硬安全网
   小欧 2026-07-20 write 恢复 Tool 层 content_preview 预览(文首50+文末50, _build_content_preview), #23 专属简单拼接 "已写入内容\n"+preview(无 OBS_WRITE_* 截断/无死代码); OBS_WRITE_* 删除; WRITE_TEXT_MAX_CHARS 删除(入参长度限制)
   小欧 2026-07-20 read_xlsx 门限治理: 新增 _format_xlsx_result 专属handler(#25, 按 action.tool=="read_xlsx" 分流 headers+rows); 无显示域行/列截断(read_xlsx 无offset分页, 截断会永久丢数据且无法翻页取回); 仅硬安全网 XLSX_OUTLIMIT_ROWS_MAX(原 XLSX_MAX_ROWS 改名)兜底, 超上限置 data["truncated"]=True; 不新增 OBS_XLSX_*(死代码); 映射表/截断对照表同步
   小欧 2026-11-30 memory 门限治理: 新增 _format_memory_results/_format_memory_item 专属handler(按 action.tool 分流 results/item, 防 fallback 把 list repr 成单行再截 1000 腰斩正文); 新增 OBS_MEMORY_MAX_ROWS/OBS_MEMORY_MAX_ROW_CHARS/OBS_MEMORY_SEARCH_ROW_LINES; 映射表同步; update/forget 为扁平标量仍走 fallback

# 2026-12-01 小沈 - 记忆工具统一为动词前置命名: search_memory/get_memory/create_memory/update_memory/delete_memory,
#   与 OpenCode 工具名一致; 仅改工具名文本, 常量名(OBS_MEMORY_*)保持不变。
# 2026-12-02 小沈 - 记忆工具收敛为两件套: 删除 get_memory 专属分支与 _format_memory_item, search_memory 保留;
#   映射表/注释同步, 记忆正文仍由 _format_memory_results 按行×列展示。

"""

import json
import re
from typing import Any, Dict, Optional

from app.logger import logger
from app.tools.tool_constants import (
    OBS_DICT_MAX_KEYS,
    OBS_EDIT_MAX_ROW_CHARS,
    OBS_EDIT_MAX_ROWS,
    OBS_ERROR_SUPPLEMENT_MAX_CHARS,
    OBS_FETCHPAGE_MAX_ROW_CHARS,
    OBS_FETCHPAGE_MAX_ROWS,
    OBS_FIND_MAX_ROW_CHARS,
    OBS_FIND_MAX_ROWS,
    OBS_GREP_MAX_ROW_CHARS,
    OBS_GREP_MAX_ROWS,
    OBS_HTML_SUMMARY_MAX_CHARS,
    OBS_HTTPGET_MAX_ROW_CHARS,
    OBS_HTTPGET_MAX_ROWS,
    OBS_LISTDIR_MAX_ROW_CHARS,
    OBS_LISTDIR_MAX_ROWS,
    OBS_MAX_DISPLAY_ITEMS,
    OBS_MAX_STRING_LENGTH,
    OBS_MEMORY_MAX_ROW_CHARS,
    OBS_MEMORY_MAX_ROWS,
    OBS_MEMORY_SEARCH_ROW_LINES,
    OBS_METRICS_MAX_ITEMS,
    OBS_METRICS_VALUE_MAX_CHARS,
    OBS_PDF_MAX_ROW_CHARS,
    OBS_PDF_MAX_ROWS,
    OBS_PPTX_MAX_ROW_CHARS,
    OBS_PPTX_MAX_ROWS,
    OBS_READ_MAX_ROW_CHARS,
    OBS_READ_MAX_ROWS,
    OBS_SEARCHWEB_MAX_ROW_CHARS,
    OBS_SEARCHWEB_MAX_ROWS,
    OBS_SHELL_MAX_ROW_CHARS,
    OBS_SHELL_MAX_ROWS,
    OBS_SYSINFO_FIELD_MAX_CHARS,
    OBS_TREE_MAX_CHILDREN,
    OBS_TREE_MAX_ROWS,
)
from app.utils.text_utils import (
    truncate_text,  # 2026-08-18 小健: target展示截断收敛到公共函数(消除120/200手写分歧)
)
from app.utils.type_utils import (
    safe_sub_dict,  # 2026-10-31 小欧: status/action 防御取值收口公用函数(与 toolhelper 同源)
)

# 2026-10-05 小欧 已被 handler 自行呈现的 metrics 键, 通用渲染跳过防重复 — 小欧 2026-10-05
# 2026-10-05 小欧 total_lines 移出跳集合, 改走统计段通用渲染(单呈现源);
#   配套 read_text_file summary 去 `/{total_lines}`、read_docx hint 去「共 N 行」(以下本函数的 hint 同步),
#   三处同批落地防 total_lines 从 LLM text 消失或双出。
_METRICS_RENDERED_BY_HANDLER = frozenset({"page_count"})


# 处理对象候选键(通用优先级)
_TARGET_KEYS_FALLBACK = ("path", "source", "url", "sql", "query", "command")
# 按工具名覆盖优先级(键名小写); 未列的走 FALLBACK
_TARGET_KEYS_BY_TOOL = {
    "fetchpage": ("url", "source", "path"),
    "webfetch": ("url", "source", "path"),
    "fetchurl": ("url", "source", "path"),
    "search": ("query", "source", "url"),
    "websearch": ("query", "source", "url"),
    "query": ("sql", "source", "path"),
    "search_memory": ("query", "scope_ref"),
    "create_memory": ("title",),
}


def _tool_target(llm_data) -> str:
    """处理对象(target)统一取法。

    2026-10-04 方案: action.target 已删除(与 action.params 大量重复,
      前端零消费), "处理对象"改由 action.params 按规范名派生 —— 实测 144 处 action 字面量中
      138 处 params 键已是规范名(path/source/url/sql/query/command), 故 6 个规范名即可全覆盖。
    2026-08-18 小健: 统一取值口径(收敛 _format_llm_data 与 4 个 per-tool formatter 共 5 处重复读取, DRY);
      防御 action/params 为非 dict。返回未截断原始串, 截断由调用方按需处理。
    """
    _action = safe_sub_dict(llm_data, "action")
    if not isinstance(_action, dict):
        return ""
    _params = _action.get("params")
    if not isinstance(_params, dict):
        return ""
    _tool = str(_action.get("tool") or "").strip().lower()
    for _k in _TARGET_KEYS_BY_TOOL.get(_tool, _TARGET_KEYS_FALLBACK):
        _v = _params.get(_k)
        if _v:
            return str(_v)   # 2026-07-12 防御: target 可能非 str(如 WindowsPath), 统一 str() 化
    return ""


def _truncation_msg(llm_data: dict = None) -> str:
    """工具类型感知的截断消息 — 小沈 2026-07-08"""
    if llm_data:
        tool = safe_sub_dict(llm_data, "action").get("tool", "")
        if tool in ("read", "edit"):
            return "\n... (截断，完整内容见文件)"
    return "\n... (截断)"



def format_data_detail(data: Any, llm_data: dict = None) -> str:
    """按data结构类型自动格式化为可读文本 — 小欧 2026-06-21 — 小欧 2026-07-06 加llm_data参数供部分handler使用

    内部可能抛异常，兜底 JSON dump 或 str() 确保不崩。
    """
    if not data:
        return ""

    # =========================================================================
    # 截断对照表：工具层截断(机器一) vs formatter层截断(机器二)
    # 更新日期: 2026-07-06 小欧 (验证确认)
    # =========================================================================
    #
    # handler          工具                              工具上限(机器一)                      formatter上限(机器二)
    # ────────────────  ───────────────────────────────  ──────────────────────────────────  ──────────────────────────────────────
    # non-dict          timer_list                       无限制                             直接 str()，无截断
    # #2 raw str        read                         无行数限制(仅INER_READ_READ_SIZE=10MB)  OBS_MAX_STRING_LENGTH=1000
    # #2-read      read                         无行数限制(仅INER_READ_READ_SIZE=10MB, 拒绝)  OBS_READ_MAX_ROWS=1000/OBS_READ_MAX_ROW_CHARS=2000
    # #2-fetchpage     fetchpage                        正文零截断(无 Tool 层上限)            OBS_FETCHPAGE_MAX_ROWS=200/OBS_FETCHPAGE_MAX_ROW_CHARS=500
    # #24 edit     edit                         diff 零截断(仅INER_EDIT_READ_SIZE=10MB, 拒绝)  OBS_EDIT_MAX_ROWS=200/OBS_EDIT_MAX_ROW_CHARS=1000
    # #23 write    write                       content_preview 为 Tool 层预览(文首50+文末50), 简单拼接 "已写入内容\n"+preview; 无 formatter 截断(无 OBS_WRITE_*)
    # #10 raw text      read_pdf, read_docx, clipboard_ctl 页数/字符数不限                    OBS_MAX_STRING_LENGTH=1000(旧, 已废除); 2026-07-20 改自然单位: read_pdf→#10a页感知(OBS_PDF_*), read_docx/clipboard→#10b段落/文本行窗口(OBS_READ_*)
    # #3 entries        listdir                          返回全部条目(分页大小限制已删除, 有offset可翻页); 显示域行×列  OBS_LISTDIR_MAX_ROWS=500/OBS_LISTDIR_MAX_ROW_CHARS=300(两态说明)
    # #4 items          searchweb                         返回全部(num_results≤50); 显示域行×列   OBS_SEARCHWEB_MAX_ROWS=100/CHARS=500
    # #25 read_xlsx    read_xlsx                        XLSX_OUTLIMIT_ROWS_MAX=1000(硬安全网, 超上限置truncated, 不删)  无显示域行/列截断(无offset, 全量展示)
    # #2b flat table    其他 headers+rows 形状             max_rows=10000                      OBS_MAX_DISPLAY_ITEMS=200
    # #5 rows           query_sql                         limit=50                            OBS_MAX_DISPLAY_ITEMS=200
    #                   filter_data                       top_n(用户指定,无默认值)              OBS_MAX_DISPLAY_ITEMS=200
    # #6 schema         get_db_schema                     不限                                OBS_MAX_DISPLAY_ITEMS=200
    # #8 events         event_log                         max_events=50                       OBS_MAX_DISPLAY_ITEMS=200
    # #9 matches        grep                              GREP_OUTLIMIT_MATCHES_MAX=2000截断   OBS_GREP_MAX_ROWS=200/OBS_GREP_MAX_ROW_CHARS=150
    #                   find                              返回全部匹配(deadline超时)        OBS_FIND_MAX_ROWS=200/CHARS=300
    #                   searchtool                        小(内置)                            OBS_MAX_DISPLAY_ITEMS=200
    # #11 shell stdout  shell                             不限                                OBS_MAX_STRING_LENGTH=1000
    # #12 tree          tree                              不限                                层级感知: OBS_TREE_MAX_ROWS=100/CHILDREN=50(每节点子项封顶; 两态提示 max_depth/进子目录)
    # #13 readmedia     readmedia                         INER_READMEDIA_READ_SIZE=50MB         仅元数据+base64字符数摘要(不按文本行×列, base64非可读文本)
    # #14 tasks table   list_tasks                        max_results=100                     OBS_MAX_DISPLAY_ITEMS=200
    # #15 windows table window_info                       不限                                OBS_MAX_DISPLAY_ITEMS=200
    # #16 slides items  read_pptx                         页数不限                            OBS_MAX_DISPLAY_ITEMS=200(页上限); 单页正文 OBS_PPTX_MAX_ROWS=60/CHARS=1000 行×列收口
    # #17 sysinfo       sysinfo                           不限                                每段10项
    # #0 空data         mouse_click                       N/A                                直接返回""
    # #18 compress      compress                          N/A                                OBS_MAX_STRING_LENGTH=1000
    # #19 httpget       httpget                           N/A                                OBS_HTTPGET_MAX_ROWS=200/OBS_HTTPGET_MAX_ROW_CHARS=1000
    # #2-fetchpage     fetchpage                        正文零截断(无 Tool 层上限)            OBS_FETCHPAGE_MAX_ROWS=200/OBS_FETCHPAGE_MAX_ROW_CHARS=500
    # #20 analyze_data  analyze_data                      top_n(用户指定,默认None)             转置表格(无行数限制)
    # #21 fallback      33个scalar工具(见下方清单)          N/A                                OBS_MAX_STRING_LENGTH=1000(值)
    #                                                                                        OBS_DICT_MAX_KEYS=100(键)
    #
    # 说明:
    #   工具上限(机器一) = tool函数内部主动截断后返回data。
    #   formatter上限(机器二) = observation_formatter对data二次截断后再格式化。
    #   两者取"都截断则先到先得"：工具先截→formatter再截→最终observation文本。
    #   若工具上限 < formatter上限，最终长度由工具决定(如searchweb 50项 vs formatter 500)。
    # =========================================================================
    # 与下方 fallback 实际分发顺序一致 — 小欧 2026-07-18
    # _format_scalar_data 覆盖全部 scalar 工具（与下方 fallback 实际分发顺序一致）
    #   which, download, ping_port, write_docx, write_xlsx, write_pdf, write_pptx,
    #   timenow, timeadd, timediff, calendar, notify, execute_sql, generate_chart,
    #   create_task, delete_task, timer_set, timer_clear,
    #   registry_read, registry_write, registry_delete,
    #   window_focus, window_resize, set_window_state,
    #   mouse_move, mouse_scroll, mouse_position,
    #   keyboard_control, screen_capture
    try:
        # ── non-dict — 1 tool: timer_list (bare list) ──
        if not isinstance(data, dict):
            return str(data)

        # ── subagent 详情正文：data={"response": final.response 全文}，全文不截 — 小欧 2026-12-06 ──
        #   必须前置到通用 content 分支之前, 否则被 OBS_MAX_STRING_LENGTH 截断(父LLM只见片段会臆测补全)。
        #   llm_data.summary 放结论摘要; 正文全文唯一出口在 data.response。
        if isinstance(data.get("response"), str) and safe_sub_dict(llm_data, "action").get("tool", "") == "subagent":
            return data["response"]

        # ── #2 raw str — read / #2-fetchpage — fetchpage ──
        if "content" in data and isinstance(data["content"], str):
            _tool = safe_sub_dict(llm_data, "action").get("tool", "")
            if _tool == "fetchpage":
                return _format_fetchpage_result(data["content"], llm_data)
            if _tool == "read":
                return _format_read_result(data["content"], llm_data, bool(data.get("truncated")))
            content = data["content"]
            if len(content) > OBS_MAX_STRING_LENGTH:
                content = content[:OBS_MAX_STRING_LENGTH] + _truncation_msg(llm_data)
            return content

        # ── #10 raw text — read_pdf/read_docx/clipboard_ctl: 按 tool 路由到 #10a/#10b(废除原单串盲截) ──
        if "text" in data and isinstance(data["text"], str):
            return _format_text_content(data, llm_data)

        # ── #3 entries — 1 tool: listdir ──
        if "entries" in data:
            return _format_entries(data, llm_data)

        # ── #4 items — 1 tool: searchweb ──
        if "items" in data:
            return _format_items(data["items"])

        # ── memory — 1 tool: search_memory(results) ── 小欧 2026-11-30 / 小沈 2026-12-02
        #   results 非通用形状, fallback 会把整个 list repr 成一行再截 1000(正文腰斩),
        #   故按 action.tool 精确判定, 不误伤其他含 results 键的工具。
        _mt = safe_sub_dict(llm_data, "action").get("tool", "") if llm_data else ""
        if _mt == "search_memory" and isinstance(data.get("results"), list):
            return _format_memory_results(data)

        # ── #25 read_xlsx — 1 tool: read_xlsx（含CSV, 单sheet headers+rows 专属行×列 + 两态；多 sheet 的 sheets 同走专属分支逐表渲染） ── 小欧-2026-12-14
        _act_tool = safe_sub_dict(llm_data, "action").get("tool", "") if llm_data else ""
        if _act_tool == "read_xlsx" and (("headers" in data and "rows" in data) or "sheets" in data):
            return _format_xlsx_result(data, llm_data)

        # ── #2b flat table — 其他工具的 headers+rows 形状（read_xlsx 已由 #25 专属处理） ──
        if "headers" in data and "rows" in data:
            return _format_table(data["headers"], data["rows"])

        # ── #5 rows — 3 tools: query_sql, filter_data(带 columns 显示列名), schedule(无 columns, 事项|完成标志) ──
        # 2026-12-14 小欧: 附带截断原因与筛选警告(北京老陈令, 同属 rows 形状键, 此前被 handler 丢弃) — 小欧-2026-12-14
        if "rows" in data:
            return _format_rows(data["rows"], data.get("columns"), data.get("truncated_reason", ""), data.get("warnings"))

        # ── #6 schema — 1 tool: get_db_schema ──
        if "tables" in data:
            return _format_schema(data["tables"])

        # ── #8 events — 1 tool: event_log ──
        if "events" in data:
            return _format_events(data["events"])

        # ── #9 matches — 3 tools: grep(file+line), find(path), searchtool(category) ──
        if "matches" in data:
            ms = data["matches"]
            _reason = data.get("truncated_reason", "")
            if ms and isinstance(ms[0], dict):
                if "file" in ms[0]:
                    return _format_matches(ms, _reason)  # 2026-12-14 小欧: grep 工具层截断原因随形状渲染(北京老陈令) — 小欧-2026-12-14
                elif "category" in ms[0]:
                    return _format_searchtool_results(ms, _reason)  # 2026-12-14 小欧: 三个子形状同口径随附截断原因
                elif "path" in ms[0]:
                    return _format_find_results(ms, _reason)
            return _format_matches(ms, _reason)

        # ── #11 shell stdout — 1 tool: shell ──
        if "stdout" in data:
            return _format_shell_result(data, llm_data)

        # ── #12 tree — 1 tool: tree ──
        if "tree" in data and isinstance(data.get("tree"), dict):
            return _format_tree(data)

        # ── #13 readmedia — 1 tool: readmedia ──
        if "base64_data" in data:
            return _format_readmedia_result(data, llm_data)

        # ── #14 tasks — 1 tool: list_tasks ──
        if "tasks" in data:
            return _format_tasks(data)

        # ── #15 windows — 1 tool: window_info ──
        if "windows" in data:
            return _format_windows(data)

        # ── #16 slides — 1 tool: read_pptx ──
        if "slides" in data:
            return _format_slides(data, llm_data)

        # ── #17 sysinfo — 1 tool: sysinfo ──
        if "basic" in data and isinstance(data["basic"], dict):
            return _format_sysinfo(data)

        # ── #18 compress — 1 tool: compress ──
        # 触发字段: compression_level(data中恒在, compress独有) — 小欧 2026-08-05 21:13
        #   原因: compress_files.py safe_data 去噪时剥掉了 compression_ratio(与llm_data ratio重复),
        #   原 trigger "compression_ratio" in data 永不成立 → #18 分支成死代码; 改 data 独有字段
        if "compression_level" in data:
            return _format_compress_result(data)

        # ── #19 httpget — 1 tool: httpget ──
        if "status_code" in data:
            return _format_httpget_result(data)

        # ── #20 analyze_data — 1 tool: analyze_data ──
        if "statistics" in data or "grouped_statistics" in data:
            return _format_analyze_data(data)

        # ── #24 edit — 1 tool: edit（diff 专属行×列 + 两态） ──
        # 2026-10-05 小欧 diff 双通道必须二选一(本通道 data["diff"] / llm_data顶层diff),
        #   同填会双显 — 小欧 2026-10-05
        if "diff" in data:
            return _format_edit_result(data["diff"], llm_data)

        # ── #23 write — 1 tool: write（content_preview 简单拼接; Tool 层已生成预览, 不截断/无 OBS_WRITE_*） ──
        if "content_preview" in data:
            return "已写入内容\n" + data["content_preview"]

        # ── #22 which result — 1 tool: which ──
        if "paths" in data:
            return _format_which_result(data)

        # ── #0 空data — 1 tool: mouse_click（走第 72 行 if not data: return ""）────
        # ── #21 fallback — 34 tools（排除which/edit/write） ──
        #   question: data={answers,questions} 走本分支 _format_scalar_data(答案真值在 llm_data.summary, 不另立专属 formatter) — 小欧-2026-11-19
        #   move, copy, delete, rename, extract,
        #   download, ping_port, write_docx, write_xlsx, write_pdf, write_pptx,
        #   timenow, timeadd, timediff, calendar, notify, execute_sql, generate_chart,
        #   create_task, delete_task, timer_set, timer_clear,
        #   registry_read, registry_write, registry_delete,
        #   window_focus, window_resize, set_window_state,
        #   mouse_move, mouse_scroll, mouse_position,
        #   keyboard_control, screen_capture
        return _format_scalar_data(data)
    except Exception as e:
        # 已兜底恢复, 非致命: 降级为DEBUG避免噪声(原WARNING) — 小欧 2026-07-13
        logger.debug(f"[observation_formatter] format_data_detail handler failed({type(e).__name__}): {e}")
        try:
            return json.dumps(data, ensure_ascii=False, indent=2)
        except Exception:
            return str(data)


# #10 raw text 样式:
#   输入: {"text": "这是文档正文...", "page_count": 5, "metadata": {...}}
#   输出: 这是文档正文...\npage_count=5, metadata={'author': '...'}
def _format_text_content(data: dict, llm_data: dict = None) -> str:
    """#10 text handler 分发 — 2026-07-20 自然单位治理: 废除原单串盲截 content[:OBS_MAX_STRING_LENGTH](1000字符腰斩文档结构)
    按 tool 路由到自然单位 handler: read_pdf→页感知 / read_docx→段落窗口 / clipboard→文本行窗口
    — 小欧 2026-07-20"""
    content = data.get("text", "")
    tool = safe_sub_dict(llm_data, "action").get("tool", "")
    if tool == "read_pdf":
        return _format_pdf_result(content, data, llm_data)
    if tool == "read_docx":
        # 2026-10-05 小欧 [10]5.1.1: total_lines 改走统计段通用渲染, hint 去「共 N 行」防双出
        hint = "用 offset/limit 分段读取剩余" if (((llm_data or {}).get("metrics", {}) or {}).get("total_lines", {}) or {}) else ""
        return _format_prose_result(content, data, hint)
    # clipboard 等纯文本: 文本行窗口(复用 read 行数/单行上限)
    return _format_prose_result(content, data, "")


def _format_pdf_result(content: str, data: dict, llm_data: dict = None) -> str:
    """#10a PDF 页感知 handler — 适用于工具: read_pdf(专属) — 2026-07-20 自然单位治理: 按行×列窗口(≈前3页)展示, 保留 "--- 第 N 页 ---" 页标记;
    两态提示用 page=N 取指定页(原盲截1000字符致 LLM 只见片段且无法翻页)
    — 小欧 2026-07-20"""
    lines = content.split("\n")
    total = len(lines)
    max_rows = OBS_PDF_MAX_ROWS
    max_chars = OBS_PDF_MAX_ROW_CHARS
    shown = []
    truncated = total > max_rows
    for ln in lines[:max_rows]:
        shown.append(ln[:max_chars] if len(ln) > max_chars else ln)
    shown_pages = sum(1 for ln in shown if ln.startswith("--- 第"))
    extra = {k: v for k, v in data.items() if k != "text"}
    extra_parts = []
    for k, v in extra.items():
        extra_parts.append(f"{k}: {len(v)}项" if isinstance(v, list) else f"{k}={v}")
    if extra_parts:
        shown.append(" | ".join(extra_parts))
    total_pages = ((llm_data or {}).get("metrics", {}) or {}).get("page_count", {}) or {}
    total_pages = total_pages.get("value") if isinstance(total_pages, dict) else None
    if truncated:
        shown.append("⚠ 已截断")
        shown.append(f"截断情况：已显示前 {max_rows} 行(约 {shown_pages} 页), 实际 {total} 行；单行上限 {max_chars} 字符")
        shown.append(f"共 {total_pages} 页，用 page=N 读取指定页(如 page=50)" if total_pages else "用 page=N 读取指定页")
    else:
        shown.append("✓ 无截断-完整")
    return "\n".join(shown)


def _format_prose_result(content: str, data: dict, retrieval_hint: str = "") -> str:
    """#10b 纯文本/段落窗口 handler — 适用于工具: read_docx(段落窗口, offset/limit翻页) / clipboard_ctl(文本行窗口) — 2026-07-20 自然单位治理: 行×列窗口(复用 read 上限), 两态 + 取回提示;
    保留段落/换行结构, 不再盲截1000字符
    — 小欧 2026-07-20"""
    lines = content.split("\n")
    total = len(lines)
    max_rows = OBS_READ_MAX_ROWS
    max_chars = OBS_READ_MAX_ROW_CHARS
    shown = []
    truncated = total > max_rows
    for ln in lines[:max_rows]:
        if len(ln) > max_chars:
            shown.append(f"{ln[:max_chars]} …(该行超宽已截断, 原{len(ln)}字符)")
        else:
            shown.append(ln)
    extra = {k: v for k, v in data.items() if k != "text"}
    for k, v in extra.items():
        if isinstance(v, list):
            shown.append(f"{k}: {len(v)}项")
        else:
            v_str = str(v)
            shown.append(f"{k}={v_str[:max_chars]}" if len(v_str) > max_chars else f"{k}={v_str}")
    if truncated:
        shown.append("⚠ 已截断")
        shown.append(f"截断情况：保留{max_rows}行,实际 {total} 行，截断 {total - max_rows} 行；单行上限 {max_chars} 字符")
        if retrieval_hint:
            shown.append(retrieval_hint)
    else:
        shown.append("✓ 无截断-完整")
    return "\n".join(shown)


# #11 shell stdout 样式:
#   输入: {"stdout": "total 42\n-rw-r--r-- 1 root root 1024 ...", "stderr": ""}
#   输出: total 42\n-rw-r--r-- 1 root root 1024 ...\n⚠ 已截断(或 ✓ 无截断-完整)
#   注: shell_type/duration_ms/returncode 为结构化信息, 已由 llm_data(_format_llm_data)呈现给LLM;
#       data 详情仅渲染 stdout/stderr 原始输出 + 两态截断说明, 严禁重复显示(避免与 llm_data 段重复且取错 data 默认值)
def _format_shell_result(data: dict, llm_data: dict = None) -> str:
    """#11 shell handler — 行×列(200×1000): 自由文本档, 长日志/JSON 原样保头部, 不盲截尾部
    小欧 2026-07-05 初版; 小欧 2026-07-06 returncode从llm_data.metrics取;
    小欧 2026-07-20 改行×列(200×1000)+截断说明行两态(Tool 输出不截断, 仅显示域按行×列收口)
    小欧 2026-07-20 门限复查: #11 不再渲染 meta(shell_type/duration_ms/rc), 该结构化信息归 llm_data 段(_format_llm_data 统一呈现), data 详情仅 stdout/stderr + 两态, 严禁重复"""
    stdout = data.get("stdout", "") or ""
    stderr = data.get("stderr", "") or ""
    # 2026-12-14 小欧: 截断标记与编码注记是本形状自有键, 此前 handler 未渲染(北京老陈令补齐):
    #   _truncated 且正文无内嵌截断说明时补一行(工具层期望 formatter 读该标记); 编码注记在
    #   warning/error 态已由 llm_data.detail 呈现故不重复, 仅 success 态附为注记行 — 小欧-2026-12-14
    _notes = []
    _tool_truncated = bool(data.get("_truncated"))  # 2026-12-14 小欧 三审整改: 两态单选须认工具层标志本身(正文内嵌标记时注记虽不附, 完整标记亦不得同现) — 小欧-2026-12-14
    if data.get("_truncated") and "[shell输出截断" not in stdout and "[shell输出截断" not in stderr:
        _notes.append("⚠ 输出已截断，内容不完整")
    _enc = str(data.get("_encoding_warning") or "")
    if _enc:
        _exec = safe_sub_dict(llm_data, "status").get("exec_code", "") if isinstance(llm_data, dict) else ""
        if _exec not in ("error", "warning"):
            _notes.append(f"注记: {_enc}")
    if not stdout and not stderr:
        return "\n".join(_notes)
    max_rows = OBS_SHELL_MAX_ROWS
    max_chars = OBS_SHELL_MAX_ROW_CHARS
    # 第一遍：按行构建全部渲染行，并统计超宽行数（用于截断说明行）
    all_rows = []
    overwide = 0

    def _clip(text: str) -> str:
        nonlocal overwide
        if len(text) > max_chars:
            overwide += 1
        return text[:max_chars]

    if stdout:
        for line in stdout.split("\n"):
            all_rows.append(_clip(line))
    if stderr:
        for line in stderr.split("\n"):
            all_rows.append(_clip(f"⚠ {line}"))
    total = len(all_rows)
    truncated = total > max_rows
    shown = all_rows[:max_rows]
    # 注: shell_type/duration_ms/returncode 已由 llm_data 段呈现, data 详情不重复显示
    if truncated:
        shown.append("⚠ 已截断")
        shown.append("截断情况：保留%d行,实际 %d 行，截断 %d 行；单行上限 %d 字符（超宽 %d 行尾部截断）" % (max_rows, total, total - max_rows, max_chars, overwide))
    elif not _tool_truncated:
        shown.append("✓ 无截断-完整")
    shown += _notes  # 2026-12-14 小欧: 截断/编码注记附在两态行之后(北京老陈令); 工具层截断时完整标记单选让位(截断注记在 _notes 内) — 小欧-2026-12-14
    return "\n".join(shown)


def _format_which_result(data: dict) -> str:
    """#22 which handler — 路径逐行展示 — 小欧 2026-07-06"""
    paths = data.get("paths", [])
    lines = [f"  路径[{i+1}]: {p}" for i, p in enumerate(paths) if p]
    return "\n".join(lines)


# #12 tree 样式:
#   输入: {"tree": {"name": "project", "children": [{"name": "src", "children": [{"name": "main.py", "size": 1024}]}]}, ...}
#   输出: project\n  └── src\n      └── main.py  (1024 bytes)\n---\n[1 files, 1 dirs, 1024 bytes total]
def _format_tree(data: dict) -> str:
    """#12 tree handler — 适用于工具: tree(专属) — 小欧 2026-07-05
    2026-07-20 自然单位治理: 层级感知截断(非盲目行数) — 每节点子项封顶 OBS_TREE_MAX_CHILDREN + 总行数封顶 OBS_TREE_MAX_ROWS;
    两态基于 statistics(文件/目录计数), 提示用更深的 max_depth 或对子目录再次调用 tree 展开(类资源管理器导航)
    — 小欧 2026-07-20"""
    tree = data.get("tree", {})
    stats = data.get("statistics", {})
    if not tree or not isinstance(tree, dict):
        return ""
    lines = []
    total_cap = OBS_TREE_MAX_ROWS
    child_cap = OBS_TREE_MAX_CHILDREN

    def _render(node: dict, prefix: str = "", is_last: bool = True) -> None:
        if len(lines) >= total_cap:
            return
        if not node or not isinstance(node, dict):
            return
        name = node.get("name", "?")
        size = node.get("size")
        label = "/" if size is None else f"  ({size} bytes)"
        children = node.get("children", []) or []
        lines.append(f"{prefix}{'└── ' if is_last else '├── '}{name}{label}")
        if children:
            shown = children[:child_cap]
            child_prefix = prefix + ("    " if is_last else "│   ")
            for i, child in enumerate(shown):
                if len(lines) >= total_cap:
                    break
                _render(child, child_prefix, i == len(shown) - 1)
            if len(children) > child_cap:
                lines.append(f"{child_prefix}... 还有 {len(children) - child_cap} 个子项")

    root_name = tree.get("name", "root") if isinstance(tree, dict) else str(tree)
    lines.append(f"{root_name}")
    children = tree.get("children", []) or []
    shown_top = children[:child_cap]
    for i, child in enumerate(shown_top):
        if len(lines) >= total_cap:
            break
        _render(child, "", i == len(shown_top) - 1)
    if len(children) > child_cap:
        lines.append(f"... 还有 {len(children) - child_cap} 个顶级子项")
    capped = len(lines) >= total_cap

    if stats:
        fc = stats.get("file_count", 0)
        dc = stats.get("dir_count", 0)
        ts = stats.get("total_size", 0)
        lines.append(f"---\n[{fc} files, {dc} dirs, {ts} bytes total]")
        if capped or len(children) > child_cap:
            lines.append("⚠ 已截断（层级/子项封顶）: 用更深的 max_depth 或对子目录再次调用 tree 展开")
        else:
            lines.append("✓ 无截断-完整")
    else:
        if capped:
            lines.append("⚠ 已截断（层级/子项封顶）")
        else:
            lines.append("✓ 无截断-完整")
    if len(lines) == 1 and not children and not stats:
        return ""
    return "\n".join(lines)


# #13 readmedia 样式:
#   输入: {"file_name": "photo.jpg", "mime_type": "image/jpeg", "file_size": 204800, "base64_data": "/9j/4AAQ..."}
#   输出: photo.jpg [image/jpeg, 204800 bytes] [base64: 273104 chars]
def _format_readmedia_result(data: dict, llm_data: dict = None) -> str:
    """readmedia 媒体文件 — 2026-07-20 门限治理: 仅元数据 + base64 字符数摘要
    base64 为二进制编码, 非可读文本, 不可按文本行×列处理(LLM 无法消费截断 base64, 且体积大浪费 token);
    Tool 输出零截断; observation 仅渲染元数据摘要, 不展开 base64。"""
    name = data.get("file_name", "?")
    mime = data.get("mime_type", "?")
    size = data.get("file_size", 0)
    b64 = data.get("base64_data", "")
    if name == "?" and mime == "?" and size == 0 and not b64:
        return ""
    b64_summary = f" [base64: {len(b64)} chars]" if b64 else ""
    return f"{name} [{mime}, {size} bytes]{b64_summary}"


# format_llm_observation 精简输出样式 — 小沈 2026-07-06
#   输入: data={...工具返回data...}, llm_data={"status":{"exec_code":"success","message":"文件已保存"},"action":{"tool_zh":"写文本文件"},"summary":"已写入 test.txt"}
#   输出: 观察: 写文本文件 - 文件已保存 - 已写入 test.txt\n  详情: \n  path: /tmp/test.txt\n  size: 1024
# 【旧版 v1 — 观察+结果+统计+建议 — 小欧 2026-07-06 → 2026-07-06 注释保留】
# def _format_llm_data(llm_data: Dict) -> str:
#     status = llm_data.get("status", {})
#     action = llm_data.get("action", {})
#     summary = llm_data.get("summary", "")
#     exec_code = status.get("exec_code", "success")
#     message = status.get("message", "")
#     tool_zh = action.get("tool_zh", "")
#     err_code = status.get("code", "")
#     metrics = llm_data.get("metrics", {}) if isinstance(llm_data.get("metrics"), dict) else {}
#     duration_ms = llm_data.get("duration_ms", 0)
#
#     if exec_code == "success":
#         text = f"观察: {message} - {tool_zh}"
#     elif exec_code == "warning":
#         code_suffix = f" [{err_code}]" if err_code else ""
#         text = f"观察: {message} - {tool_zh}{code_suffix}\n⚠ 警告: {status.get('detail', '')}"
#     else:
#         code_suffix = f" [{err_code}]" if err_code else ""
#         text = f"观察: {message} - {tool_zh}{code_suffix}\n✖ 错误: {status.get('detail', '')}"
#
#     if summary:
#         action_info = " ".join(
#             f"{k}={json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v}"
#             for k, v in action.items()
#         )
#         text += f"\n结果: {summary} | {action_info}"
#
#     metric_lines = []
#     for k, v in metrics.items():
#         metric_lines.append(f"  {k}: {v}")
#     if duration_ms:
#         metric_lines.append(f"  耗时: {duration_ms}ms")
#     if metric_lines:
#         text += "\n统计:\n" + "\n".join(metric_lines)
#
#     diff = llm_data.get("diff", "")
#     if diff:
#         text += f"\n差异:\n{diff}"
#
#     if exec_code in ("error", "warning"):
#         hint = status.get("hint", "")
#         if hint:
#             text += f"\n建议: {hint}"
#
#     return text

def _format_llm_data(llm_data: Dict) -> str:
    """格式化llm_data为observation文本（精简版: 合并观察+结果为一行,去掉统计,保留建议）— 小沈 2026-07-06 — 小沈 2026-07-08 修复空target/前置空格/缺空格/空parts
    2026-08-18 小健 修复: status/action 可能为 str(工具实现不规范), 防御防 AttributeError(实测 build_observation 链路因 status='FAILED_STR' 崩溃)
    2026-08-18 小欧 补全: llm_data 顶层非 dict 时入口归一为空 dict, 防后续 summary/action 等 .get 崩(与 type_utils.safe_sub_dict 同源防御)"""
    if not isinstance(llm_data, dict):
        llm_data = {}
    status = safe_sub_dict(llm_data, "status")
    action = safe_sub_dict(llm_data, "action")
    summary = llm_data.get("summary", "")
    exec_code = status.get("exec_code", "success")
    message = status.get("message", "")
    tool = action.get("tool", "")
    tool_zh = action.get("tool_zh", "")
    # 小欧 2026-07-12: 防御性转换 — action.target可能为非str类型(如文档工具泄漏的WindowsPath),
    # 直接len()会触发TypeError,统一str()化兜底
    # 2026-08-18 小健 target展示截断收敛到公共 truncate_text(复用优先); 原两处手写截断(此处200/action侧120)消除,
    #   action侧按设计不截断(保留完整入参值), 此处统一200截断供LLM观察; target 取值收敛到 _tool_target
    target = _tool_target(llm_data)
    if target:
        target, _ = truncate_text(target, 200, suffix="...")

    # 第1行: 工具执行结果 — 小欧 2026-07-07 — 北京老陈 2026-07-07
    _target_part = f",处理对象-{target}" if target else ""
    _st = f"{tool_zh} 调用工具-{tool}{_target_part}"
    status_line = {
        "success": f"工具执行: {_st} - 执行结果: 成功",
        "error": f"工具执行: {_st} - 执行结果: 失败",
        "warning": f"工具执行: {_st} - 执行结果: 完成-[有警告]",
    }.get(exec_code)
    if status_line is None:
        logger.warning(f"[observation_formatter] unknown exec_code={exec_code!r} in _format_llm_data")
        status_line = f"工具执行: {_st} - 执行结果: 未知({exec_code})"

    # 第2行: 观察: {message} - {summary} — 小沈 2026-07-06
    # 2026-10-05 小欧 summary 以 message 开头时只取其一带内容, 去叠字; 语义不同保双段 — 小欧 2026-10-05
    # 2026-12-08 小欧: message 归一化为三态词后与首行"执行结果"完全重复, 三态词丢弃不拼;
    #   非三态词(未收敛返回)保留并沿用原 startswith 去叠字
    _msg = "" if message in ("成功", "完成但有警告", "失败") else message
    parts = [p for p in [_msg, summary] if p]
    if len(parts) == 2 and summary.startswith(_msg):
        parts = [summary if summary[len(_msg):].lstrip(" -—:：,，") else _msg]
    obs_text = ' - '.join(parts) if parts else '(无额外信息)'
    text = f"{status_line}\n观察: {obs_text}"

    # 失败/警告: 附加详情（不重复message）
    detail = status.get("detail", "")
    if exec_code == "error" and detail:
        text += f"\n✖ 错误: {detail}"
    elif exec_code == "warning" and detail:
        text += f"\n⚠ 警告: {detail}"

    # 建议: error/warning 给纠错方向, success 给后续可做动作; 空串一律不渲染(单通道, 不硬塞无内容行)
    if exec_code in ("error", "warning", "success"):
        hint = status.get("hint", "")
        if hint:
            text += f"\n建议: {hint}"

    # 2026-10-05 小欧 metrics 此前不渲染, 未拼进summary的数字LLM拿不到; 现补通用渲染(取text/标量, 限项数与单值长) — 小欧 2026-10-05
    metrics = llm_data.get("metrics")
    if isinstance(metrics, dict) and metrics:
        _lines = []
        for _mk, _mv in list(metrics.items())[:OBS_METRICS_MAX_ITEMS]:
            if _mk in _METRICS_RENDERED_BY_HANDLER:
                continue
            if isinstance(_mv, dict):
                _val = _mv.get("text")
                if _val is None:
                    _val = _mv.get("value")
            else:
                _val = _mv
            if _val is None or isinstance(_val, (dict, list, tuple, set)):
                continue
            _s = str(_val).replace("\n", " ")[:OBS_METRICS_VALUE_MAX_CHARS]
            if _s:
                _lines.append(f"  {_mk}: {_s}")
        if len(metrics) > OBS_METRICS_MAX_ITEMS:
            _lines.append(f"  ⚠ 另有 {len(metrics) - OBS_METRICS_MAX_ITEMS} 项指标未显示")
        if _lines:
            text += "\n统计:" + "\n".join(_lines)

    diff = llm_data.get("diff", "")
    if diff:
        # diff 为文本改动对照, 行×列收口 + 两态(与 #24 edit 一致), 防 observation 撑爆且 LLM 知是否完整
        max_rows = OBS_EDIT_MAX_ROWS
        max_chars = OBS_EDIT_MAX_ROW_CHARS
        rows = diff.split("\n")
        total = len(rows)
        truncated = total > max_rows
        shown = [r[:max_chars] for r in rows[:max_rows]]
        text += "\n差异:\n" + "\n".join(shown)
        if truncated:
            text += "\n⚠ 已截断"
            text += f"\n截断情况：保留{max_rows}行,实际 {total} 行，截断 {total - max_rows} 行；单行上限 {max_chars} 字符"
        else:
            text += "\n✓ 无截断-完整"

    return text


def format_llm_observation(data: Any, llm_data: Dict) -> str:
    """格式化工具结果为LLM observation文本 — 小欧 2026-06-21 — 小欧 2026-07-06 拆分_format_llm_data
    【精简改版】合并观察+结果行,去掉统计+建议 — 小沈 2026-07-06
    【去详情】error时不追加详情段(原始dict混淆LLM),详情已含在✖错误/建议中 — 小欧 2026-07-07

    llm_data → _format_llm_data（观察行+error/warning详情+diff）
    data     → 详情行（通过 format_data_detail）——success/warning 走详情段, error 走错误详情段 — 小欧-2026-12-14

    设计原则：工具的统计数据（total_matches/total_files等）已通过
    llm_data.metrics → summary → _format_llm_data 嵌入"观察:"行，
    最终给LLM的文本中必然包含。data中不再重复存放这些字段。
    — 小欧 2026-07-06 18:39:02
    """
    # 2026-08-18 小欧 补全: 顶层 llm_data 非 dict(工具实现不规范) 时入口归一为空 dict,
    #   防下游 _format_llm_data 与自身 status 取值等多处 .get 崩(与 type_utils.safe_sub_dict 同源防御)
    if not isinstance(llm_data, dict):
        llm_data = {}
    text = _format_llm_data(llm_data)

    # error 统一兜底: 主通道是 llm_data.status.detail(各工具已构造);
    # 仅当 detail 为空且 data 含诊断信息时,受控渲染 data(复用既有 format_data_detail),
    # 收敛 build_error(data={}) 不一致且不退化已有 detail 的工具 — 小欧 2026-07-13
    # 2026-08-18 小健 修复: status 可能为 str, .get 前防御
    # 2026-10-05 小欧 detail非空时data被跳过会遮蔽deleted_files等部分成功信息, 故补未覆盖键;
    # 2026-12-14 小欧: 补段改走错误详情文本通道(北京老陈令), 不再另起 JSON 段 — 小欧-2026-12-14
    _status = llm_data.get("status") if isinstance(llm_data.get("status"), dict) else {}
    if _status.get("exec_code") == "error":
        _detail = _status.get("detail", "")
        _extra = ""  # 2026-12-14 小欧 代码复核: 两分支共用同一追加点(DRY) — 小欧-2026-12-14
        _is_supplement = False  # 2026-12-14 小欧 三审整改: 总量帽只罩补段(detail 非空分支), 唯一详情不截 — 小欧-2026-12-14
        if (not _detail or not str(_detail).strip()) and data:
            _extra = format_data_detail(data, llm_data)
        elif data and isinstance(data, dict):
            # detail 非空: 仅补充 data 中"未被 detail 文本覆盖"的键, 防重复又防遮蔽
            _dtext = str(_detail)
            # 2026-12-14 小欧: 覆盖判据改完整值比对, 原 str(v)[:40] 在前缀命中时会把长值尾部静默丢弃
            #   (尾部已呈现时又会重复补段); 宁可多补也不丢信息。键名子串判据同废(detail 含键名即整键被吞, 三审整改) — 小欧-2026-12-14
            _miss = {
                k: v for k, v in data.items()
                if k not in ("success", "params", "hint") and v not in (None, "", [], {})
                and str(v) not in _dtext
            }
            if _miss:
                _extra = format_data_detail(_miss, llm_data)
                _is_supplement = True
        if _extra:
            # 2026-12-14 小欧: 补段总量帽(常量归 tool_constants 单源), 超限截断并标注省略字符数;
            #   帽只罩补段分支——detail 空分支的 _extra 是唯一错误详情, 截断即丢诊断(晚间两分支合流后误罩, 三审整改收回)。
            #   省略数按实际截断(注记占位后)迭代校准, 不再用原长减帽的近似值。 — 小欧-2026-12-14
            if _is_supplement and len(_extra) > OBS_ERROR_SUPPLEMENT_MAX_CHARS:
                _keep = OBS_ERROR_SUPPLEMENT_MAX_CHARS
                for _ in range(3):
                    _note = f"\n... (补段超限, 省略 {len(_extra) - _keep} 字符)"
                    _new_keep = OBS_ERROR_SUPPLEMENT_MAX_CHARS - len(_note)
                    if _new_keep == _keep:
                        break
                    _keep = _new_keep
                _extra = _extra[:_keep] + f"\n... (补段超限, 省略 {len(_extra) - _keep} 字符)"
            text += f"\n错误详情:\n{_extra}"
        return text

    if data:
        detail = format_data_detail(data, llm_data)
        if detail:
            text += f"\n详情:\n{detail}"
        else:
            text += "\n详情: 结果已在观察中完整说明"

    return text


# #2b flat table 样式:
#   输入: headers=["name", "age", "city"], rows=[["Alice", 30, "NY"], ["Bob", 25, "LA"]]
#   输出: name=Alice | age=30 | city=NY\nname=Bob | age=25 | city=LA
def _format_table(headers: list, rows: list) -> str:
    """格式化表格数据 — 小欧 2026-06-21"""
    if not headers or not rows:
        return ""
    lines = []
    for row in rows[:OBS_MAX_DISPLAY_ITEMS]:
        if isinstance(row, (list, tuple)):
            parts = [f"{h}={v}" if v is not None else f"{h}=" for h, v in zip(headers, row)]
            lines.append(" | ".join(parts))
        elif isinstance(row, dict):
            parts = [f"{h}={row.get(h, '')}" if row.get(h) is not None else f"{h}=" for h in headers]
            lines.append(" | ".join(parts))
    if len(rows) > OBS_MAX_DISPLAY_ITEMS:
        lines.append(f"  ... 还有 {len(rows) - OBS_MAX_DISPLAY_ITEMS} 行")
    return "\n".join(lines)


# #3 entries 样式:
#   输入: [{"name": "src", "type": "dir", "size": null}, {"name": "readme.md", "type": "file", "size": 2048}]
#   输出:   src [目录]\n  readme.md [文件, 2048字节]
def _format_entries(data: dict, llm_data: dict = None) -> str:
    """格式化目录列表 — 小欧 2026-06-21 — 小沈 2026-07-08 加列表已展示提示（避免LLM重复请求）
    门限治理: Tool层零截断(返回全部条目), 显示域改专属 OBS_LISTDIR_MAX_ROWS/CHARS 行×列收口;
    两态说明(⚠已截断/✓无截断-完整): truncated = 显示域行×列截断 或 Tool层deadline截断(data.truncated); 空目录独立分支不显示两态行"""
    entries = data.get("entries", []) if isinstance(data, dict) else (data or [])
    tool_truncated = bool(data.get("truncated", False)) if isinstance(data, dict) else False
    if not entries:
        return "(空目录)"
    total = len(entries)
    lines = []
    for entry in entries[:OBS_LISTDIR_MAX_ROWS]:
        if isinstance(entry, str):
            suffix = " [目录]" if entry.endswith("/") or entry.endswith("\\") else " [文件]"
            line = f"  {entry}{suffix}"
        elif isinstance(entry, dict):
            name = entry.get("name", "")
            etype_lower = (entry.get("type") or "").lower()
            size = entry.get("size")
            label = "目录" if etype_lower in ("dir", "directory") else "文件"
            size_str = f", {size}字节" if size not in (None, "") else ""
            line = f"  {name} [{label}{size_str}]"
        else:
            line = f"  {entry}"
        if len(line) > OBS_LISTDIR_MAX_ROW_CHARS:
            line = line[:OBS_LISTDIR_MAX_ROW_CHARS] + "...(截断)"
        lines.append(line)
    format_truncated = total > OBS_LISTDIR_MAX_ROWS
    if format_truncated:
        remaining = total - OBS_LISTDIR_MAX_ROWS
        lines.append(f"  ... 还有 {remaining} 项（使用 offset={OBS_LISTDIR_MAX_ROWS} 查看下一页）")
    truncated = format_truncated or tool_truncated
    lines.append("⚠ 已截断" if truncated else "✓ 无截断-完整")
    return "\n".join(lines)


# #4 items 样式:
#   输入: [{"title": "Python教程", "snippet": "学习Python编程...", "url": "https://...", "source": "web"}]
#   输出:   Python教程: 学习Python编程... [web]
def _format_items(items: list) -> str:
    """格式化搜索结果/列表项(行×列: OBS_SEARCHWEB_MAX_ROWS/CHARS) — 小欧 2026-07-20"""
    if not items:
        return ""
    lines = []
    truncated = False
    for i, item in enumerate(items):
        if i >= OBS_SEARCHWEB_MAX_ROWS:
            truncated = True
            break
        if isinstance(item, str):
            s = item
            if len(s) > OBS_SEARCHWEB_MAX_ROW_CHARS:
                s = s[:OBS_SEARCHWEB_MAX_ROW_CHARS] + "...(截断)"
            lines.append(f"  {s}")
        elif isinstance(item, dict):
            name = item.get("name", item.get("title", item.get("path", "")))
            desc = item.get("snippet", item.get("description", item.get("desc", "")))
            if desc and len(desc) > OBS_SEARCHWEB_MAX_ROW_CHARS:
                desc = desc[:OBS_SEARCHWEB_MAX_ROW_CHARS] + "...(截断)"
            url = item.get("url", "")
            source = item.get("source", "")
            tag = f" [{source}]" if source else ""
            # 2026-07-17 - 小欧 - 修复url丢弃: desc与url并存输出(url非空时附在desc下方一行), url为fetchpage必需入参, 保留
            if desc:
                line = f"  {name}: {desc}{tag}"
                if url:
                    line += f"\n    URL: {url}"
                lines.append(line)
            elif url:
                lines.append(f"  {name}: {url}{tag}")
            else:
                lines.append(f"  {name}{tag}")
    total = len(items)
    if truncated:
        lines.append(f"  ... 还有 {total - OBS_SEARCHWEB_MAX_ROWS} 项（输入已全部返回, 仅展示前 {OBS_SEARCHWEB_MAX_ROWS} 项）")
        lines.append("⚠ 已截断")
    else:
        lines.append("✓ 无截断-完整")
    return "\n".join(lines)



# memory 样式:
#   输入(search_memory): {"results": [{"mem_handle","title","entity_type","content","tags","importance","confidence",...}]}
#   输出: 每条逐行展示, 正文按行×列收口; 两态说明(⚠已截断/✓无截断-完整)
def _memory_content_block(text: str, max_lines: int) -> tuple:
    """memory 正文行×列收口, 返回(渲染行列表, 是否截断) — 小欧 2026-11-30"""
    src = (text or "").split("\n")
    truncated = len(src) > max_lines
    out = []
    for ln in src[:max_lines]:
        if len(ln) > OBS_MEMORY_MAX_ROW_CHARS:
            truncated = True
            out.append(ln[:OBS_MEMORY_MAX_ROW_CHARS] + " …(该行超宽已截断)")
        else:
            out.append(ln)
    if len(src) > max_lines:
        out.append(f"... 还有 {len(src) - max_lines} 行未显示（已按行数上限收口）")
    return out, truncated


def _format_memory_results(data: dict) -> str:
    """search_memory 命中条目逐块展示(条目×正文行×列) — 小欧 2026-11-30

    记忆正文是结果主体, 不走 fallback(整 list repr 成一行再截 1000 会腰斩正文)。
    条目用 OBS_MEMORY_MAX_ROWS, 单条正文行数用 OBS_MEMORY_SEARCH_ROW_LINES, 单行字符用 OBS_MEMORY_MAX_ROW_CHARS。
    """
    results = data.get("results") or []
    if not results:
        return "未命中记忆"
    total = len(results)
    truncated = total > OBS_MEMORY_MAX_ROWS
    lines = []
    for i, item in enumerate(results[:OBS_MEMORY_MAX_ROWS], 1):
        if not isinstance(item, dict):
            _s = str(item)
            if len(_s) > OBS_MEMORY_MAX_ROW_CHARS:
                _s = _s[:OBS_MEMORY_MAX_ROW_CHARS] + "...(截断)"
                truncated = True
            lines.append(f"  [{i}] {_s}")
            continue
        title = item.get("title") or "(无标题)"
        meta = []
        if item.get("entity_type"):
            meta.append(str(item["entity_type"]))
        if item.get("importance") is not None:
            meta.append(f"重要度{item['importance']}")
        if item.get("confidence") is not None:
            meta.append(f"置信{item['confidence']}")
        lines.append(f"  [{i}] {title}" + (f" ({', '.join(meta)})" if meta else ""))
        if item.get("mem_handle"):
            lines.append(f"      mem_handle: {item['mem_handle']}")
        if item.get("tags"):
            _tags = str(item["tags"])
            if len(_tags) > OBS_MEMORY_MAX_ROW_CHARS:
                _tags = _tags[:OBS_MEMORY_MAX_ROW_CHARS] + "...(截断)"
                truncated = True
            lines.append(f"      标签: {_tags}")
        block, _t = _memory_content_block(item.get("content", ""), OBS_MEMORY_SEARCH_ROW_LINES)
        truncated = truncated or _t
        for ln in block:
            lines.append(f"      {ln}")
    if total > OBS_MEMORY_MAX_ROWS:
        lines.append(f"  ... 还有 {total - OBS_MEMORY_MAX_ROWS} 条未显示（缩小 query 或调小 top_k）")
    lines.append("⚠ 已截断" if truncated else "✓ 无截断-完整")
    return "\n".join(lines)


# #5 rows 样式:
#   输入: columns=["name","age"], rows=[["Alice",30],["Bob",25]]
#   输出: name=Alice | age=30\nname=Bob | age=25
def _format_rows(rows: list, columns: list = None, truncated_reason: str = "", warnings: list = None) -> str:
    """格式化数据库行 — 小欧 2026-06-21; 2026-12-14 小欧: 附带工具层截断原因与筛选警告(同属 rows 形状键, 北京老陈令此前被丢弃) — 小欧-2026-12-14"""
    _notes = []
    if truncated_reason:
        _notes.append(f"⚠ {truncated_reason}")
    # 2026-12-14 小欧: warnings 非 list 时整体作为一条(防字符串被逐字迭代) — 小欧-2026-12-14
    if isinstance(warnings, str):
        _warn_items = [warnings]
    elif isinstance(warnings, (list, tuple, set)):
        _warn_items = list(warnings)
    else:
        _warn_items = []
    _warns = [str(w) for w in _warn_items if str(w).strip()]
    _notes += [f"⚠ {w}" for w in _warns[:20]]
    if len(_warns) > 20:
        _notes.append(f"⚠ ...还有 {len(_warns) - 20} 条警告未显示")
    if not rows:
        return "\n".join(_notes)
    lines = []
    for row in rows[:OBS_MAX_DISPLAY_ITEMS]:
        if isinstance(row, (list, tuple)):
            if columns:
                parts = [f"{columns[i]}={v}" if v is not None else f"{columns[i]}=" for i, v in enumerate(row)]
            else:
                parts = [str(v) for v in row]
            lines.append(" | ".join(parts))
        elif isinstance(row, dict):
            parts = [f"{k}={v}" if v is not None else f"{k}=" for k, v in row.items()]
            lines.append(" | ".join(parts))
    if len(rows) > OBS_MAX_DISPLAY_ITEMS:
        lines.append(f"  ... 还有 {len(rows) - OBS_MAX_DISPLAY_ITEMS} 行")
    lines += _notes  # 2026-12-14 小欧: 截断原因/警告附在行表之后(北京老陈令) — 小欧-2026-12-14
    return "\n".join(lines)


# #6 schema 样式:
#   输入: [{"table":"users","columns":["id","name","email"]}, {"table":"orders","columns":["id","user_id","total"]}]
#   输出:   users: id, name, email\n  orders: id, user_id, total
def _col_display(c) -> str:
    """列显示统一处理 — 小沈 2026-07-08"""
    if isinstance(c, str):
        return c
    if isinstance(c, dict):
        return c.get('name', c.get('field', str(c)))
    return str(c)


def _format_schema(tables: list) -> str:
    """格式化Schema信息 — 小欧 2026-06-21"""
    if not tables:
        return ""
    lines = []
    for table in tables[:OBS_MAX_DISPLAY_ITEMS]:
        if isinstance(table, str):
            lines.append(f"  {table}")
        elif isinstance(table, dict):
            name = table.get("name", table.get("table", ""))
            cols = table.get("columns", [])
            if cols:
                col_str = ", ".join(_col_display(c) for c in cols)
                lines.append(f"  {name}: {col_str}")
            else:
                lines.append(f"  {name}")
    if len(tables) > OBS_MAX_DISPLAY_ITEMS:
        lines.append(f"  ... 还有 {len(tables) - OBS_MAX_DISPLAY_ITEMS} 张表")
    return "\n".join(lines)


# #8 events 样式:
#   输入: [{"time":"2026-07-05 10:00:00","message":"用户登录成功"}, {"message":"文件已保存"}]
#   输出:   [2026-07-05 10:00:00] 用户登录成功\n  文件已保存
def _format_events(events: list) -> str:
    """格式化事件日志 — 小欧 2026-06-21"""
    if not events:
        return ""
    lines = []
    for event in events[:OBS_MAX_DISPLAY_ITEMS]:
        if isinstance(event, str):
            lines.append(f"  {event}")
        elif isinstance(event, dict):
            ts = event.get("timestamp", event.get("time", ""))
            msg = event.get("message", event.get("event", str(event)))
            if ts:
                lines.append(f"  [{ts}] {msg}")
            else:
                lines.append(f"  {msg}")
    if len(events) > OBS_MAX_DISPLAY_ITEMS:
        lines.append(f"  ... 还有 {len(events) - OBS_MAX_DISPLAY_ITEMS} 条事件")
    return "\n".join(lines)


# 列宽计算样式: items=[{"name":"backup","status":"ready"},...], columns=[("name","名称"),("status","状态")]
#   输出: [10, 8]  # 每列最大宽度(上限40)
def _calc_col_widths(items: list, columns: list) -> list:
    """计算列宽度（取字段最长值, 上限40）— 小欧 2026-07-05"""
    widths = []
    for key, header in columns:
        max_w = len(header)
        for item in items:
            v = item.get(key, "")
            if isinstance(v, str) and len(v) > max_w:
                max_w = min(len(v), 40)
        widths.append(max_w)
    return widths


# 表格块样式: items=[{name:"backup",status:"ready"}], columns=[("name","名称"),("status","状态")], widths=[10,8]
#   输出: ["   名称      状态 ", "  ────────────────", "   backup    ready"]
def _format_table_block(items: list, columns: list, widths: list, indent: str = "") -> list:
    """格式化表格块：表头 + 分隔线 + 数据行 — 小欧 2026-07-05"""
    lines = []
    hdr = indent + "  ".join(f"{hdr:<{w}}" for (_, hdr), w in zip(columns, widths))
    sep = indent + "  ".join("─" * w for w in widths)
    lines.append(hdr)
    lines.append(sep)
    for i, item in enumerate(items):
        if i >= OBS_MAX_DISPLAY_ITEMS:
            lines.append(indent + f"... 还有 {len(items) - OBS_MAX_DISPLAY_ITEMS} 个")
            break
        row = indent + "  ".join(
            _fmt_cell(item.get(key, ""), w) for (key, _), w in zip(columns, widths)
        )
        lines.append(row)
    return lines


# 单元格格式化样式: val="backup", width=10
#   输出: "    backup"
def _fmt_cell(val: Any, width: int) -> str:
    """截断并右对齐单元格值 — 小欧 2026-07-05"""
    s = str(val) if val is not None else ""
    if len(s) > width:
        s = s[:width - 3] + "..."
    return f"{s:<{width}}"


# #14 tasks 样式:
#   输入: {"tasks": [{"name":"backup","next_run":"2026-07-06 03:00","status":"ready","command":"backup.bat"}], ...}
#   输出:   名称     下次运行          状态   命令\n  ──────────────────────────\n     backup  2026-07-06 03:00  ready  backup.bat\n  ---\ntasks: 1, platform: windows
def _format_tasks(data: dict) -> str:
    """#14 tasks handler — list_tasks 表格 — 小欧 2026-07-05"""
    items = data.get("tasks", [])
    if not items:
        return ""
    cols = [("name", "名称")]
    if any(t.get("next_run") for t in items):
        cols.append(("next_run", "下次运行"))
    if any(t.get("status") for t in items):
        cols.append(("status", "状态"))
    if any(t.get("command") for t in items):
        cols.append(("command", "命令"))
    widths = _calc_col_widths(items, cols)
    lines = _format_table_block(items, cols, widths)
    meta = f"tasks: {len(items)}"
    if data.get("total", 0) > len(items):
        meta += f", total: {data['total']}"
    meta += f", platform: {data.get('platform', '?')}"
    lines.append(f"---\n{meta}")
    return "\n".join(lines)


# #15 windows 样式:
#   输入: {"windows": [{"hwnd":123456,"title":"记事本","state":"visible","position":{"left":0,"top":0,"width":800,"height":600}}]}
#   输出:     HWND    标题    状态    位置\n  ────────────────────────────────\n   123456  记事本  visible  x=0,y=0 800x600\n---\nwindows: 1
def _format_windows(data: dict) -> str:
    """#15 windows handler — window_info 表格 — 小欧 2026-07-05 — 小欧 2026-07-10 fix: 不修改原始数据"""
    items = data.get("windows", [])
    if not items:
        return ""
    augmented = []
    for w in items:
        pos = w.get("position")
        if pos and isinstance(pos, dict):
            _pos_val = f"x={pos.get('left','?')},y={pos.get('top','?')} {pos.get('width','?')}x{pos.get('height','?')}"
        elif pos is None:
            _pos_val = "[hidden]"
        else:
            _pos_val = "?"
        augmented.append({**w, "_pos": _pos_val})
    cols = [("hwnd", "HWND"), ("title", "标题"), ("state", "状态"), ("_pos", "位置")]
    widths = _calc_col_widths(augmented, cols)
    lines = _format_table_block(augmented, cols, widths)
    meta = f"windows: {len(items)}"
    if data.get("total", 0) > len(items):
        meta += f", total: {data['total']}"
    lines.append(f"---\n{meta}")
    return "\n".join(lines)


# #16 slides 样式:
#   输入: {"slide_count":3,"slides":[{"slide_num":1,"text":"封面\n副标题","tables_count":0},{"slide_num":2,"text":"内容页","tables_count":1}]}
#   输出:   幻灯片 1/3\n    封面\n    副标题\n   幻灯片 2/3\n    内容页  [1个表格]\n---\n[slide_count: 3]
def _format_slides(data: dict, llm_data: dict = None) -> str:
    """#16 slides handler — 适用于工具: read_pptx(专属) — 小欧 2026-07-05 — 小欧 2026-07-10 fix: 加llm_data参数统一截断消息 — 小欧 2026-07-20 自然单位治理: 单页行×列(OBS_PPTX_MAX_ROWS/CHARS)截断+整体两态说明, 提示 slide=N 翻页"""
    items = data.get("slides", [])
    if not items:
        return ""
    lines = []
    truncated = False
    total = data.get("slide_count", len(items))
    for i, slide in enumerate(items):
        if i >= OBS_MAX_DISPLAY_ITEMS:
            lines.append(f"  ... 还有 {len(items) - OBS_MAX_DISPLAY_ITEMS} 页")
            truncated = True
            break
        num = slide.get("slide_num", i + 1)
        lines.append(f"  幻灯片 {num}/{total}")
        text = slide.get("text", "")
        if text:
            tlines = text.split("\n")
            if len(tlines) > OBS_PPTX_MAX_ROWS:
                truncated = True
                shown_tlines = tlines[:OBS_PPTX_MAX_ROWS]
                lines.append(f"    (该页正文过长, 仅显示前 {OBS_PPTX_MAX_ROWS} 行, 共 {len(tlines)} 行)")
            else:
                shown_tlines = tlines
            for line in shown_tlines:
                lines.append(f"    {line[:OBS_PPTX_MAX_ROW_CHARS]}" if len(line) > OBS_PPTX_MAX_ROW_CHARS else f"    {line}")
        tables = slide.get("tables")
        if tables:
            lines.append(f"    表格: {len(tables)}个")
    notes = data.get("notes")
    if notes:
        lines.append(f"  ---\n  备注: {len(notes)}条")
    if truncated:
        lines.append("⚠ 已截断（单页行×列 OBS_PPTX_MAX_ROWS/CHARS）: 单页超 OBS_PPTX_MAX_ROWS 行 或 单行超 OBS_PPTX_MAX_ROW_CHARS 字符，请使用 slide=N 参数查看指定页")
    else:
        lines.append("✓ 无截断-完整")
    lines.append(f"---\n[slide_count: {total}]")
    return "\n".join(lines)


# #17 sysinfo 样式:
#   输入: {"basic":{"hostname":"PC","os":"Windows 11","uptime":"2h"},"cpu":{"cores":8,"usage":35.5}}
#   输出:   [基本]\n    hostname: PC\n    os: Windows 11\n    uptime: 2h\n  [CPU]\n    cores: 8\n    usage: 35.5
def _format_sysinfo(data: dict) -> str:
    """#17 sysinfo handler — 分节展示 — 小欧 2026-07-05"""
    sections = {
        "basic": "基本",
        "cpu": "CPU",
        "memory": "内存",
        "disk": "磁盘",
        "network": "网络",
    }
    lines = []
    for sec_key, sec_label in sections.items():
        sec_data = data.get(sec_key)
        if sec_data is None:
            continue
        if isinstance(sec_data, list):
            for i, entry in enumerate(sec_data):
                if i >= OBS_MAX_DISPLAY_ITEMS:
                    lines.append(f"  [{sec_label} ... 还有 {len(sec_data) - OBS_MAX_DISPLAY_ITEMS} 个]")
                    break
                lines.append(f"[{sec_label} #{i + 1}]")
                for k, v in entry.items():
                    v_str = str(v)
                    if len(v_str) > OBS_SYSINFO_FIELD_MAX_CHARS:
                        v_str = v_str[:OBS_SYSINFO_FIELD_MAX_CHARS] + "..."
                    lines.append(f"  {k}: {v_str}")
        elif isinstance(sec_data, dict):
            lines.append(f"[{sec_label}]")
            for k, v in sec_data.items():
                v_str = str(v)
                if len(v_str) > OBS_SYSINFO_FIELD_MAX_CHARS:
                    v_str = v_str[:OBS_SYSINFO_FIELD_MAX_CHARS] + "..."
                lines.append(f"  {k}: {v_str}")
    return "\n".join(lines) if lines else ""


# fallback(key:val) 实际输出样式:
#   输入: {"name": "test.txt", "size": 1024, "path": "/tmp/test.txt"}
#   输出:
#     name: test.txt
#     size: 1024
#     path: /tmp/test.txt
def _format_scalar_data(data: dict) -> str:
    """键值对展示，每行一个 key: value — 小欧 2026-07-05 — 小沈 2026-07-08 _note 特殊处理 — 小欧 2026-07-10 fix: pop→get 防副作用 + OBS_DICT_MAX_KEYS — 小欧 2026-07-13 防御: 非dict直接序列化"""
    if not isinstance(data, dict):
        try:
            return json.dumps(data, ensure_ascii=False, indent=2)
        except Exception:
            return str(data)
    _note = data.get("_note", "")
    keys = [k for k in data if k != "_note"]
    lines = []
    for i, k in enumerate(keys):
        if i >= OBS_DICT_MAX_KEYS:
            remaining = len(keys) - OBS_DICT_MAX_KEYS
            if remaining > 0:
                lines.append(f"  ... 还有 {remaining} 个键未显示")
            break
        v = data[k]
        v_str = str(v)
        if len(v_str) > OBS_MAX_STRING_LENGTH:
            v_str = v_str[:OBS_MAX_STRING_LENGTH] + "... (截断)"
        lines.append(f"  {k}: {v_str}")
    if _note:
        lines.append(f"  {_note}")
    return "\n".join(lines)


# #9b find 样式:
#   输入: [{"name":"main.py","type":"file","size":2048,"path":"/project/src/main.py"}, {"name":"test","type":"dir","path":"/project/test"}]
#   输出:   main.py [文件, 2048字节]\n    /project/src/main.py\n  test [目录]\n    /project/test
def _format_find_results(matches: list, truncated_reason: str = "") -> str:
    """格式化 find 文件搜索结果(行×列: OBS_FIND_MAX_ROWS/CHARS) — 小欧 2026-07-20
    2026-12-14 小欧: 工具层截断原因随形状渲染(与其他 matches 子形状同口径) — 小欧-2026-12-14"""
    # 2026-12-14 小欧 三审整改: 空列表与 matches 同口径保留截断原因 — 小欧-2026-12-14
    if not matches:
        return f"⚠ 工具层截断: {truncated_reason}" if truncated_reason else ""
    lines = []
    truncated = False
    for i, m in enumerate(matches):
        if i >= OBS_FIND_MAX_ROWS:
            truncated = True
            break
        name = str(m.get("name", ""))
        if len(name) > OBS_FIND_MAX_ROW_CHARS:
            name = name[:OBS_FIND_MAX_ROW_CHARS] + "...(截断)"
        etype = m.get("type", "")
        size = m.get("size")
        size_str = f", {size}字节" if size is not None else ""
        lines.append(f"  {name} [{etype}{size_str}]")
        p = str(m.get("path", ""))
        if len(p) > OBS_FIND_MAX_ROW_CHARS:
            p = p[:OBS_FIND_MAX_ROW_CHARS] + "...(截断)"
        if p:
            lines.append(f"    {p}")
    total = len(matches)
    # 两态单选: 显示截断或工具层截断任一成立即整体截断态, 不再同现「完整」与「工具层截断」 — 小欧-2026-12-14
    if truncated:
        lines.append(f"  ... 还有 {total - OBS_FIND_MAX_ROWS} 个匹配项（输入已全部返回, 仅展示前 {OBS_FIND_MAX_ROWS} 项）")
        lines.append("⚠ 已截断")
    if truncated_reason:
        lines.append(f"⚠ 工具层截断: {truncated_reason}")
    if not truncated and not truncated_reason:
        lines.append("✓ 无截断-完整")
    return "\n".join(lines)


# #9c searchtool 样式:
#   输入: [{"name":"http_request","category":"network"}, {"name":"read_file","category":"file"}]
#   输出:   http_request [network]\n  read_file [file]
def _format_searchtool_results(matches: list, truncated_reason: str = "") -> str:
    """格式化 searchtool 工具搜索结果 — 小欧 2026-07-05
    2026-10-14 小欧(北京老陈定案): 每项 = 工具名 + 能力描述, 不带分类 ——
      LLM 只关心"搜到的这些能干什么、要不要换词重搜"; 分类对其无意义(注入后 tools schema
      里本就带分类), 反而挤占描述的显示宽度。data.matches 仍保留 category(注入链路依赖它)。
    2026-12-14 小欧: 工具层截断原因随形状渲染(与其余 matches 子形状同口径) — 小欧-2026-12-14
    """
    # 2026-12-14 小欧 三审整改: 空列表与 matches 同口径保留截断原因 — 小欧-2026-12-14
    if not matches:
        return f"⚠ 工具层截断: {truncated_reason}" if truncated_reason else ""
    lines = []
    display_truncated = False
    for i, m in enumerate(matches):
        if i >= OBS_MAX_DISPLAY_ITEMS:
            lines.append(f"  ... 还有 {len(matches) - OBS_MAX_DISPLAY_ITEMS} 个匹配项")
            display_truncated = True
            break
        name = m.get("name", "")
        desc = str(m.get("description") or "").strip()
        lines.append(f"  {name}: {desc}" if desc else f"  {name}")
    # 两态单选(searchtool 此前无原因时无标记, 与 find/matches 不齐) — 小欧-2026-12-14
    if truncated_reason:
        lines.append(f"⚠ 工具层截断: {truncated_reason}")
    if not display_truncated and not truncated_reason:
        lines.append("✓ 无截断-完整")
    return "\n".join(lines)


# #9 matches 样式:
#   输入: [{"file":"src/main.py","line":42,"matched":["import"],"content":"import os"}, {"file":"src/utils.py","line":10,"matched":["import"],"content":"import sys"}]
#   输出:   src/main.py:42: [import] import os\n  src/utils.py:10: [import] import sys
def _is_files_mode(m: dict) -> bool:
    """判断是否为 files_with_matches 模式 — 小沈 2026-07-08"""
    return "lines" in m and "line" not in m


def _format_matches(matches: list, truncated_reason: str = "") -> str:
    """格式化 grep 内容匹配结果 — 行×列: OBS_GREP_MAX_ROWS 行 / OBS_GREP_MAX_ROW_CHARS 列
    小欧 2026-07-04 初版; 小欧 2026-07-20 改行×列(200×150)+截断说明行两态(Tool 输出不截断, 仅显示域按行×列收口)"""
    # 2026-12-14 小欧: 空匹配时截断原因仍须呈现(与 rows 空行口径一致) — 小欧-2026-12-14
    if not matches:
        return f"⚠ 工具层截断: {truncated_reason}" if truncated_reason else ""
    if isinstance(matches[0], str):
        # 2026-12-14 小欧: 与其余分支同口径补两态(原因存在即工具层已截断) - 小欧-2026-12-14
        # 2026-12-14 小欧 三审整改: str 分支补行列帽(OBS_GREP_MAX_ROWS/CHARS, 与 dict 分支同尺), 不再无帽全量且误打完整 — 小欧-2026-12-14
        _total = len(matches)
        _over = sum(1 for m in matches if len(str(m)) > OBS_GREP_MAX_ROW_CHARS)
        _shown = [f"  {str(m)[:OBS_GREP_MAX_ROW_CHARS]}" for m in matches[:OBS_GREP_MAX_ROWS]]
        if _total > OBS_GREP_MAX_ROWS:
            _shown.append("⚠ 已截断")
            _shown.append("截断情况：保留%d行,实际 %d 行，截断 %d 行；单行上限 %d 字符（超宽 %d 行尾部截断）" % (OBS_GREP_MAX_ROWS, _total, _total - OBS_GREP_MAX_ROWS, OBS_GREP_MAX_ROW_CHARS, _over))
        if truncated_reason:
            _shown.append(f"⚠ 工具层截断: {truncated_reason}")
        elif _total <= OBS_GREP_MAX_ROWS and _over == 0:  # 列截断(_over>0)同为截断态, 不得打完整标记 — 小欧-2026-12-14 三审收口
            _shown.append("✓ 无截断-完整")
        return "\n".join(_shown)
    max_rows = OBS_GREP_MAX_ROWS
    max_chars = OBS_GREP_MAX_ROW_CHARS
    is_files_mode = _is_files_mode(matches[0]) if matches else False
    # 第一遍：构建全部渲染行，并统计超宽行数（用于截断说明行）
    all_rows = []
    overwide = 0

    def _clip(text: str) -> str:
        nonlocal overwide
        if len(text) > max_chars:
            overwide += 1
        return text[:max_chars]

    if is_files_mode:
        all_rows.append("文件 : 行号")
    for m in matches:
        file_path = m.get("file", "")
        file_lines = m.get("lines")
        if file_lines:
            all_rows.append(_clip(f"  {file_path}: 行号{file_lines}"))
            continue
        matched = m.get("matched", [])
        matched_str = ", ".join(matched) if isinstance(matched, list) else str(matched)
        content = m.get("content", "")
        line_no = m.get("line", "")
        if line_no:
            # context上下文:before在命中行之前,after在之后,命中行加>标记 — 小欧 2026-07-11
            before = m.get("before")
            after = m.get("after")
            if before or after:
                for ctx in (before or []):
                    all_rows.append(_clip(f"       {ctx.get('line')}| {(ctx.get('text', '') or '')}"))
                all_rows.append(_clip(f"  >  {file_path}:{line_no}: [{matched_str}] {content}"))
                for ctx in (after or []):
                    all_rows.append(_clip(f"       {ctx.get('line')}| {(ctx.get('text', '') or '')}"))
            else:
                all_rows.append(_clip(f"  {file_path}:{line_no}: [{matched_str}] {content}"))
        else:
            all_rows.append(_clip(f"  {file_path}"))
    total = len(all_rows)
    truncated = total > max_rows
    shown = all_rows[:max_rows]
    # 两态单选: 显示截断与工具层截断任一成立即整体截断态, 不再同现「完整」与「工具层截断」 — 小欧-2026-12-14
    if truncated:
        shown.append("⚠ 已截断")
        shown.append("截断情况：保留%d行,实际 %d 行，截断 %d 行；单行上限 %d 字符（超宽 %d 行尾部截断）" % (max_rows, total, total - max_rows, max_chars, overwide))
    if truncated_reason:
        shown.append(f"⚠ 工具层截断: {truncated_reason}")
    if not truncated and not truncated_reason:
        shown.append("✓ 无截断-完整")
    return "\n".join(shown)


# #18 compress(JSON) 样式:
#   输入: {"compression_ratio":0.45,"original_size":1024000,"compression_level":6,"encrypted":true,"compressed_files":["doc1.txt","doc2.txt"]}
#   输出: ── 压缩完成 ── | 压缩比: 45.00% 原始: 1024000 bytes 级别: 6 已加密\n压缩文件: ["doc1.txt", "doc2.txt"]
def _format_compress_result(data: dict) -> str:
    """compress 压缩结果 — 小欧 2026-07-05; 2026-07-20 ratio/original_size归llm_data,data仅呈独有信息"""
    level = data.get("compression_level", "")
    encrypted = " 已加密" if data.get("encrypted") else ""
    lines = [f"── 压缩完成 ── | 级别: {level}{encrypted}"]
    files = data.get("compressed_files", [])
    if files:
        lines.append(f"压缩文件: {json.dumps(files, ensure_ascii=False)}")
    return "\n".join(lines)


def _extract_html_summary(html: str, max_len: int = OBS_HTML_SUMMARY_MAX_CHARS) -> str:
    """从 HTML 中提取纯文本摘要 — 小沈 2026-07-08"""
    text = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL)
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:max_len]


# #19 httpget(body+headers) 样式:
#   输入: {"status_code":200,"body":{"userId":1,"title":"hello"},"headers":{"content-type":"application/json","date":"2026-07-05"}}
#   输出: ── HTTP GET ── 200\n── Body ──\n{\n  "userId": 1,\n  "title": "hello"\n}\n── Headers ──\n  content-type: application/json\n  date: 2026-07-05
def _format_httpget_result(data: dict) -> str:
    """httpget HTTP 响应 — 小欧 2026-07-05; 2026-07-20 门限治理: 专属行×列 OBS_HTTPGET_MAX_ROWS/CHARS + 两态说明; 2026-07-20 门限复查②: 识别 _truncated 模式, 醒目标示 _reason+⚠(零错觉)"""
    lines = [f"── HTTP GET ── {data.get('status_code', '?' )}"]
    truncated = False

    body = data.get("body")
    if body is not None:
        if isinstance(body, dict) and body.get("_truncated"):
            truncated = True
            lines.append("── Body (安全截断) ──")
            lines.append(f"  ⚠ {body.get('_reason', '响应体过大')}")
            preview = body.get("_preview", "")
            if preview:
                lines.append(preview)
        else:
            lines.append("── Body ──")
            if isinstance(body, (dict, list)):
                body_str = json.dumps(body, ensure_ascii=False, indent=2)
            elif isinstance(body, str):
                body_str = _extract_html_summary(body)
            else:
                body_str = str(body)
            # 行×列截断收口: OBS_HTTPGET_MAX_ROWS 行 / OBS_HTTPGET_MAX_ROW_CHARS 字符
            body_lines = body_str.split("\n")
            total_lines = len(body_lines)
            if total_lines > OBS_HTTPGET_MAX_ROWS:
                truncated = True
                body_lines = body_lines[:OBS_HTTPGET_MAX_ROWS]
            for ln in body_lines:
                if len(ln) > OBS_HTTPGET_MAX_ROW_CHARS:
                    truncated = True
                    lines.append(ln[:OBS_HTTPGET_MAX_ROW_CHARS] + "...(截断)")
                else:
                    lines.append(ln)
            if total_lines > OBS_HTTPGET_MAX_ROWS:
                lines.append(f"  ... 还有 {total_lines - OBS_HTTPGET_MAX_ROWS} 行（仅展示前 {OBS_HTTPGET_MAX_ROWS} 行）")

    headers = data.get("headers")
    if headers:
        lines.append("── Headers ──")
        for k, v in sorted(headers.items()):
            lines.append(f"  {k}: {v}")

    lines.append("⚠ 已截断" if truncated else "✓ 无截断-完整")
    return "\n".join(lines)


def _format_fetchpage_result(content: str, llm_data: dict = None) -> str:
    """fetchpage 网页正文 — 2026-07-20 门限治理: 专属行×列 OBS_FETCHPAGE_MAX_ROWS/CHARS + 两态说明"""
    _act = (llm_data or {}).get("action", {}) if llm_data else {}
    _url = _tool_target(llm_data)
    _fmt = _act.get("params", {}).get("extract_format", "")
    lines = [f"── 网页正文 ── {_url}"]
    if _fmt:
        lines[-1] += f" ({_fmt})"
    truncated = False
    content_lines = content.split("\n")
    total_lines = len(content_lines)
    if total_lines > OBS_FETCHPAGE_MAX_ROWS:
        truncated = True
        content_lines = content_lines[:OBS_FETCHPAGE_MAX_ROWS]
    for ln in content_lines:
        if len(ln) > OBS_FETCHPAGE_MAX_ROW_CHARS:
            truncated = True
            lines.append(ln[:OBS_FETCHPAGE_MAX_ROW_CHARS] + "...(截断)")
        else:
            lines.append(ln)
    if total_lines > OBS_FETCHPAGE_MAX_ROWS:
        lines.append(f"  ... 还有 {total_lines - OBS_FETCHPAGE_MAX_ROWS} 行（仅展示前 {OBS_FETCHPAGE_MAX_ROWS} 行）")
    lines.append("⚠ 已截断" if truncated else "✓ 无截断-完整")
    return "\n".join(lines)


def _format_read_result(content: str, llm_data: dict = None, truncated_by_tool: bool = False) -> str:
    """read 文件内容 — 2026-07-20 门限治理: 专属行×列 OBS_READ_MAX_ROWS/CHARS + 两态说明

    2026-10-30 小欧 - 补 truncated_by_tool: 工具层截断(READ_OUTLIMIT_CHARS/读入闸门)此前只有
    正文尾部的标记说明, 若截断后剩余行数 < OBS_READ_MAX_ROWS, 页脚仍会打 "✓ 无截断-完整",
    与正文标记自相矛盾(读到的内容看起来完整)。现由调用方透传 data["truncated"] 参与页脚判定。
    """
    _path = _tool_target(llm_data)
    lines = [f"── 文件内容 ── {_path}"]
    truncated = bool(truncated_by_tool)
    content_lines = content.split("\n")
    total_lines = len(content_lines)
    if total_lines > OBS_READ_MAX_ROWS:
        truncated = True
        content_lines = content_lines[:OBS_READ_MAX_ROWS]
    for ln in content_lines:
        if len(ln) > OBS_READ_MAX_ROW_CHARS:
            truncated = True
            lines.append(f"{ln[:OBS_READ_MAX_ROW_CHARS]} …(该行超宽已截断, 原{len(ln)}字符)")
        else:
            lines.append(ln)
    if total_lines > OBS_READ_MAX_ROWS:
        lines.append(f"  ... 还有 {total_lines - OBS_READ_MAX_ROWS} 行（仅展示前 {OBS_READ_MAX_ROWS} 行）")
    lines.append("⚠ 已截断" if truncated else "✓ 无截断-完整")
    return "\n".join(lines)


def _format_edit_result(diff: str, llm_data: dict = None) -> str:
    """edit 编辑差异 — 2026-07-20 门限治理: 专属行×列 OBS_EDIT_MAX_ROWS/CHARS + 两态说明
    Tool 输出 diff 不截断; 仅显示域按行×列收口。无 diff 时回退标量摘要。"""
    _path = _tool_target(llm_data)
    lines = [f"── 编辑差异 ── {_path}"]
    if not diff:
        lines.append("(无差异)")
        lines.append("✓ 无截断-完整")
        return "\n".join(lines)
    truncated = False
    diff_lines = diff.split("\n")
    total_lines = len(diff_lines)
    if total_lines > OBS_EDIT_MAX_ROWS:
        truncated = True
        diff_lines = diff_lines[:OBS_EDIT_MAX_ROWS]
    for ln in diff_lines:
        if len(ln) > OBS_EDIT_MAX_ROW_CHARS:
            truncated = True
            lines.append(ln[:OBS_EDIT_MAX_ROW_CHARS] + "...(截断)")
        else:
            lines.append(ln)
    if total_lines > OBS_EDIT_MAX_ROWS:
        lines.append(f"  ... 还有 {total_lines - OBS_EDIT_MAX_ROWS} 行（仅展示前 {OBS_EDIT_MAX_ROWS} 行）")
    lines.append("⚠ 已截断" if truncated else "✓ 无截断-完整")
    return "\n".join(lines)





def _format_xlsx_result(data: dict, llm_data: dict = None) -> str:
    """read_xlsx 表格预览 — 2026-07-20 门限治理
    read_xlsx 无 offset 分页, 显示域行/列均不截断(否则 LLM 永久丢失数据且无法翻页取回);
    仅展示 Tool 已读出的全量数据(由硬安全网 XLSX_OUTLIMIT_ROWS_MAX 兜底防 OOM);
    两态说明仅反映 Tool 层 truncated(命中硬安全网时 ⚠, 否则 ✓)。"""
    # 2026-12-14 小欧: 多 sheet 形状复用同一专属分支逐表渲染(北京老陈令: 已有类型优先, 不走标量兜底) — 小欧-2026-12-14
    _sheets = data.get("sheets") or []
    if _sheets:
        _names = data.get("sheet_names") or [s.get("sheet_name", "") for s in _sheets]
        _head = " | ".join(
            p for p in (f"── xlsx 表格预览 ── {_tool_target(llm_data)}",
                        f"工作表: 共{len(_names)}个: {'、'.join(str(n) for n in _names if str(n))}" if _names else "")
            if p)
        return "\n\n".join([_head] + [_format_xlsx_result(s, llm_data) for s in _sheets])
    headers = data.get("headers", []) or []
    rows = data.get("rows", []) or []
    tool_truncated = bool(data.get("truncated", False))
    _path = _tool_target(llm_data)
    lines = [f"── xlsx 表格预览 ── {_path}"]
    # 2026-12-14 小欧: 工作表名是本形状自有键, 此前 handler 未渲染导致表名无处呈现(北京老陈令) — 小欧-2026-12-14
    _sheet_name = str(data.get("sheet_name") or "")
    _sheet_names = [str(n) for n in (data.get("sheet_names") or []) if str(n)]
    if len(_sheet_names) > 1:
        lines.append(f"工作表: {_sheet_name}（共{len(_sheet_names)}个: {'、'.join(_sheet_names)}）" if _sheet_name
                     else f"工作表: 共{len(_sheet_names)}个: {'、'.join(_sheet_names)}")
    elif _sheet_name:
        lines.append(f"工作表: {_sheet_name}")
    if not headers or not rows:
        # 分支一: 空表/无数据 —— 仅占位提示, 不显示两态说明行
        lines.append("(空表或无数据)")
        return "\n".join(lines)
    lines.append(" | ".join(str(h) for h in headers))
    # 不截断行/列: 展示 Tool 读出的全部行(上限由 XLSX_OUTLIMIT_ROWS_MAX 硬安全网约束)
    for row in rows:
        if isinstance(row, (list, tuple)):
            parts = ["" if v is None else str(v) for v in row]
        elif isinstance(row, dict):
            parts = ["" if row.get(h) is None else str(row.get(h)) for h in headers]
        else:
            parts = [str(row)]
        lines.append(" | ".join(parts))
    if tool_truncated:
        reason = data.get("truncated_reason", "")
        lines.append("⚠ 已截断" + (f"（{reason}）" if reason else ""))
    else:
        lines.append("✓ 无截断-完整")
    return "\n".join(lines)


# #20 analyze_data(转置表) 样式:
#   输入: {"row_count":100,"columns":["price","quantity"],"statistics":{"mean":{"price":29.99,"quantity":150.25},"sum":{"price":2999.0,"quantity":15025.0},"min":{"price":5.99,"quantity":1},"max":{"price":99.99,"quantity":500}}}
#   输出: ── 数据分析 ── 100行, 2列\n         price       quantity\n  ────────────────────────\n        mean    29.9900    150.2500\n         sum  2999.0000  15025.0000\n         min     5.9900      1.0000\n         max    99.9900    500.0000
def _format_analyze_data(data: dict) -> str:
    """analyze_data 描述统计，转置表格 — 小欧 2026-07-05"""
    lines = [f"── 数据分析 ── {data.get('row_count', '?')}行"]
    cols = data.get("columns", [])
    if cols:
        lines[-1] += f", {len(cols)}列"
    if "top_n" in data:
        lines[-1] += f" (top {data['top_n']})"

    stats = data.get("statistics")
    grouped = data.get("grouped_statistics")

    if grouped:
        for gk, gs in grouped.items():
            lines.append(f"\n── 分组: {gk} ──")
            lines.extend(_build_transposed_table(gs, cols))
    elif stats:
        lines.extend(_build_transposed_table(stats, cols))
    else:
        lines.append("(无统计结果)")

    return "\n".join(lines)


# 转置表样式: stats={"mean":{"price":29.99,"qty":150.25},"sum":{"price":2999,"qty":15025}}, columns=["price","qty"]
#   输出: ["         price         qty ", " ────────────────────────", "   mean   29.9900   150.2500", "    sum 2999.0000 15025.0000"]
def _build_transposed_table(stats: dict, columns: list) -> list:
    """转置统计量字典为文本表格 — 小欧 2026-07-05"""
    if not columns:
        for op in ("mean", "sum", "min", "max", "count", "std"):
            v = stats.get(op)
            if isinstance(v, dict):
                columns = list(v.keys())
                break
    if not columns:
        return ["(无数据列)"]

    ops = [op for op in ("mean", "sum", "min", "max", "count", "std")
           if op in stats and isinstance(stats[op], dict)]
    if not ops:
        return ["(无可用统计)"]

    col_w = max(12, *(len(str(c)) for c in columns))
    op_w = max(6, *(len(op) for op in ops))

    lines = []
    h = " " * op_w
    for c in columns:
        h += f"  {str(c):>{col_w}}"
    lines.append(h)
    lines.append("─" * len(h))

    for op in ops:
        row = f"{op:>{op_w}}"
        for c in columns:
            v = stats[op].get(c)
            if v is None:
                s = "-"
            elif isinstance(v, float):
                s = f"{v:.4f}"
            else:
                s = str(v)
            row += f"  {s:>{col_w}}"
        lines.append(row)

    return lines


def build_observation_text(execution_result, tool_name: str = "", tool_params: Optional[dict] = None) -> str:
    """根据工具执行结果构建observation文本 — 小欧 2026-06-21

    从result中拆包data/llm_data，直接调format_llm_observation(data, llm_data)

    Args:
        execution_result: 工具执行结果（新格式dict或Exception）
        tool_name: 工具名称（仅异常时用）
        tool_params: 工具参数（仅异常时用）

    Returns:
        observation文本
    """
    if isinstance(execution_result, dict):
        data = execution_result.get("data")
        llm_data = execution_result.get("llm_data")
        if llm_data is not None:
            return format_llm_observation(data, llm_data)
        if data is not None:
            detail = format_data_detail(data)
            return f"Observation: {detail[:500]}" if len(detail) > 500 else f"Observation: {detail}"
        try:
            result_str = json.dumps(execution_result, ensure_ascii=False, separators=(',', ':'))
        except (TypeError, ValueError):
            result_str = str(execution_result)
        return f"Observation: {result_str[:500]}" if len(result_str) > 500 else f"Observation: {result_str}"
    result_str = str(execution_result)
    return f"Observation: {result_str[:500]}" if len(result_str) > 500 else f"Observation: {result_str}"
