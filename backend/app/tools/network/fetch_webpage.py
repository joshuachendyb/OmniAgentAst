# -*- coding: utf-8 -*-
# 2026-10-04 小欧 - obs方案A: 删action.target(params承载目标)+document params file_path→path
# 编辑历史:
# 2026-07-15 - 小欧 - fetchpage异常日志修复: 某些httpx底层异常__str__返回空串, 致logger.error("未知错误:")后空白, 开发排查丢失异常类型。LLM侧detail(line 672)早已用type(e).__name__: str(e) or repr(e)正确传递, 本次仅增强开发日志可读性, 非功能缺陷。
# 2026-07-15 - 小欧 - 常量归一化治理: 网页正文提取上限改引用 tool_constants.WEB_FETCH_MAX_CHARS(原 max_tokens=8000→32000字符, 现对齐 OBS 10000字符), 功能零退化
# 2026-07-17 - 小欧 - HTTPStatusError hint 按状态码精化(4xx/5xx/429)
# 2026-07-17 - 小欧 - fetchpage架构增强: ①提取正文trafilatura优先(html2text/SSR兜底保留) ②Playwright改独立Proactor子循环隔离运行(消Windows Selector NotImplementedError红字) ③SPA回退加外部API(Jina Reader)兜底, 三级降级HTTP→Playwright→外部API→友好提示, 功能零退化
# 2026-07-17 - 小欧 - 异常捕获增强: httpx.InvalidURL 不经 RequestError/HTTPError 继承链, 原先落入 except Exception 打印全量堆栈造成日志噪声; 在 except RequestError 前新增 except InvalidURL 专捕, 走受控 warning 并返回受控错误结构, 功能零退化
# 2026-07-18 - 小欧 - 【病根】page.set_default_timeout() 是 Playwright 异步 API 中的同步方法, 原代码 `await page.set_default_timeout(...)` 对同步返回值(None)做 await 抛 TypeError, 致 JS 渲染回退分支崩溃。
#            【解决思路】去掉误加的 await, 保留同步调用, 功能零退化。
# 2026-07-20 - 小欧 - fetchpage 门限治理(章10.4): 去除 Tool 层正文截断(max_tokens/max_len 全链删除, _extract_html_content 返回完整正文 truncated=False); WEB_FETCH_MAX_CHARS 删除(常量移出 tool_constants, 由 OBS_FETCHPAGE 取代显示域截断); MAX_READ_BYTES=5_242_880/MAX_CONTENT_LENGTH=100MB 依3.5改名 FETCHPAGE_OUTLIMIT_BODY_BYTES/FETCHPAGE_INPUT_MAX_CONTENT_LENGTH 迁 tool_constants(保留为3.4硬安全网防OOM/巨文件)
# 2026-07-24 - 小欧 - d[:300] → FETCH_WEBPAGE_OUTPARM_LIMIT_DESC(魔数→命名常量)
# 2026-07-25 - 小欧 - 新增非ASCII URL转码: fetch_webpage 支持中文域名/路径, 转码后走validate_url做DNS/SSRF检查
# 2026-07-29 - 小欧 - fetchpage URL验证增强: 添加url is None强制防御, 排除对抗测试test_adversarial_batch*.py对None URL的故意利用, 修复或清除对抗测试always_fail/capture_wait_for抛异常对traceback统计影响
# 2026-07-29 - 小欧 - 反爬增强(方案A+B): A-新增_build_browser_headers()完整浏览器头(sec-ch-ua/sec-fetch-*+br+image/avif), B-403优先降级Jina Reader再cf-mitigated, 解决知乎/CSDN等403问题
# 2026-08-06 - 小欧 - 核查未实现项修复: url=None由try内raise ValueError(落入except打traceback)改为函数入口直接build_error(ERR_INVALID_URL), 与timeout/proxy校验同级, 不再泄漏traceback
# 2026-08-06 - 小欧 - 三堂会审修复: url=None时summary传空串""代替None
# 2026-08-12 - 小欧 - 三堂会审DRY: InvalidURL识别统一改用http_client_sdk.is_ssrf_blocked_error公用函数(httpget/fetch_webpage/download三工具一致)
# 2026-08-13 - 小欧 - 三堂会审修复#11: cf_resp分支(L697)字符切片`:N`与流式分支字节截断口径不一(UTF-8多字节字符下字符≠字节)
#   【病根】FETCHPAGE_OUTLIMIT_BODY_BYTES=2MB是字节预算, 但cf_resp.text为str, `:N`按字符切, 多字节页面可超字节预算且与L716-723字节流截断行为不一致
#   【改法】改`cf_resp.content[:FETCHPAGE_OUTLIMIT_BODY_BYTES]`字节切片后再decode("utf-8", errors="replace"), 与流式分支同一口径
# 2026-08-13 - 小欧 - 三堂会审修复#32: js_render成功后L728仍重判_needs_browser可能二次Playwright渲染
#   【病根】SPA空壳自检(原L726-728)对静态GET产物设计, 但js_render成功时html_content已是渲染产物, 无条件重判会对已渲染产物再渲染一次(浪费+可能发散)
#   【改法】新增js_render_ok标志(js_render且playwright无error), 静态GET门控与SPA回退均以`not js_render_ok`为前提; js_render失败回落静态的路径仍保留自动回退, 无退化
# 2026-10-12 小欧 - tool_zh改短名词（北京老陈令）: 获取网页→读网页
# 2026-10-20 15:22 小欧 - FIX: prompt 死参数生效化(原实现只把 prompt 塞进展示元数据, schema 承诺的
#   "指定时精准提取"从未落地, 恒回完整内容)。新增 _extract_by_prompt: 取全局AI服务快照(snapshot),
#   以 system(提取助手规则)+user(提取指令+正文, 正文经 smart_truncate_text 限 6 万字符预算)双消息
#   交 LLM 精简提取, 外层 wait_for 限时 min(timeout,60)s 下限 30s; 成功 → 返回提取结果;
#   任何失败(无AI配置/异常/LLM报错/空输出) → 恒降级返回完整内容不报错。提取注记经 builder 的
#   detail 口径进 summary(原 success 分支 detail 传了但硬编码 "" 未消费, 一并修复) | py_compile ✓
# 2026-10-20 15:45 小欧 - 北京老陈令重构: _extract_by_prompt 弃 snapshot()/svc.request() 直连方案(越层+旁路),
#   改走 tool_executor 注入的 _current_text_task 回调(get_current_text_task 消费, A1 hooks 同款 ContextVar
#   管道), 回调闭包内部即压缩摘要同源公用函数 call_llm_text_task(callTextForTask 适配钩子 + FC兜底
#   call_llm_with_fallback 双通道) — 与 start 压缩完全同一调LLM方法, 任何 provider/model 通用;
#   未注入(直调工具/无agent)或失败恒降级返完整原文, 三处调用点(:712/:750/:833)接口零变化
# 2026-10-26 小沈 - Jina优先重构+save_to落盘+notice消息(LLM提取前/后通知)+LLM timeout精确计算(P1:remaining<10s降级、min(remaining,120));
#   BUG修复:save_text_to_file None/空content拒绝、路径穿越(has_path_traversal)、write None处理;
#   schema:extract_format描述加MD守护、timeout默认30→60 | py_compile+118回归测试全过
# 2026-11-12 - 小欧 - check_network 导入从 network_register 改为 http_client_sdk: 消除循环导入
# 2026-11-21 小欧 - 产物声明迁出 tool_response: save_to 落盘时才 declare_artifact_file 挂
#   other_data["artifacts"](未落盘不塞空清单), success/warning 两态都声明 — 小欧-2026-11-21
# 2026-11-23 商量 - P1抓取链(8.2): 新增 _fetch_via_exa/_fetch_via_firecrawl 外部API兜底(补 Jina 单点, keyless);
#   三个接入点(Jina优先分支/js_render失败分支/403降级分支) Jina失败后追加 Exa→Firecrawl, 成功即返回(同 Jina 成功规则) — 商量-2026-11-23
# 2026-11-24 商量 - 抓取链整改: 三个接入点合并为 _fetch_via_external_providers(Jina→Exa→Firecrawl 逐家,
#   每家只拿剩余预算, 不再预热后续 provider/full timeout) + 主函数闭包统一包装响应(消三份重复, 403分支补 save_to);
#   MCP 传输细节收敛到 mcp_client(限体/末帧/error信封), 外部腿透传 proxy; 清洗与 200 字符门槛各只留一处 — 商量-2026-11-24

# 2026-11-24 商量 - KISS: run_prompt 布尔透传消除 — _external_api_fallback 去 prompt/timeout/t0/run_prompt 四参,
#   只负责"抓取+clean+落盘"(SRP); run_prompt 决策收口到 fetchpage 闭包内单点使用, 不再向下透传 — 商量-2026-11-24
# 2026-11-24 商量 - 云端代抓前置: 外部链重排 Firecrawl→Tavily→Jina→Exa(反反爬最强的云端代抓打头, keyless 补位后置);
#   新增 _fetch_via_tavily_extract(REST /extract, key 复用 searchweb 的 tool_websearch_Tavily_key) — 商量-2026-11-24
# 2026-11-24 商量 - DRY修复: SPA回退分支单点直调 Jina 改走 _fetch_via_external_providers 统一链,
#   消除绕链第二实现, 反爬 SPA 站 Firecrawl/Tavily 云端代抓得以出场 — 商量-2026-11-24
# 2026-12-03 17:12:50 小欧 - file:// 被拒时 detail/hint 点名 readmedia 与已注入附件: 2026-12-02
#   实测模型连试 file/回环/内网四次失败、绕8分钟, 只因错误文案未指明本地工具 — 小欧-2026-12-03
# 2026-12-06 00:00 小欧 - 网页正文解码走 app/utils/text_codec 单源, 按字节截断后的非 UTF-8 页面不再乱码
# 2026-12-06 小欧 - 正文解码补 HTTP charset / meta charset 优先(HTML 规范顺序), 声明编码严格解码失败时回落内容判定;
#   两处 decode 收口到 _decode_html_bytes, 声明与实际不符的页面不再整页乱码。
# 2026-12-07 小欧 - charset 归一: iso-8859-1/latin-1 声明按 HTML5 规则升为 cp1252, 防弯引号/欧元变 C1 控制符。
"""
N3: fetchpage — 获取和处理网页内容

从network_tools.py拆分而来 — 小欧 2026-06-22
内聚: _extract_html_content / _build_media_result / _fetch_via_playwright 辅助函数
"""
# 【铁规1】helper/被调函数(以下划线_开头的函数)只返回raw dict，严禁调用build_success/build_error/build_warning和构建llm_data。
# build3+llm_data只能在tool的main函数(对外公开的函数)中包装。违反此规则的代码视为不合规。
# 【铁规2】工具返回原始data，禁止调用truncate_data_for_frontend。截断只能在前端yield层。
# 【铁规3】计时(duration_ms计算)只能在tool的主函数中，严禁在子函数/helper中计时。
# 2026-12-08 小欧 - Phase1补漏: status.message 三态词尾部按三态化提交diff补回丢失信息(前端观察行不丢关键信息); 明细仍在summary/detail/hint/metrics
# 2026-12-08 小欧 - Phase2: warning summary 状态词统一完成但有警告
# 2026-12-08 小欧 - Phase3: success detail 保留(summary 之外仍有独立说明, 旧测试亦依赖)
import asyncio
import base64
import codecs
import json
import re
import sys
import time as _time_mod
import traceback
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

import html2text
import httpx

try:
    import trafilatura as _TRAFILATURA
except ImportError:
    _TRAFILATURA = None

from app.constants import (
    HTML_TAG_PATTERN,
    MULTI_WHITESPACE_PATTERN,
    SCRIPT_TAG_PATTERN,
    STYLE_TAG_PATTERN,
)
from app.logger import logger
from app.tools.context import (  # 纯文本任务LLM回调 + notice回调(tool_executor注入) — 小欧 2026-10-20 / 小沈 2026-10-26
    get_current_notice_callback,
    get_current_text_task,
)
from app.tools.network.http_client_sdk import (
    check_network,
    create_http_client,
    is_ssrf_blocked_error,
)
from app.tools.network.mcp_client import call_tool, result_structured, result_text
from app.tools.tool_constants import (
    ERR_INVALID_URL,
    ERR_NET_UNKNOWN,
    ERR_NETWORK_DOWN,
    ERR_NETWORK_HTTP_ERROR,
    ERR_NETWORK_JS_RENDER,
    ERR_NETWORK_REQUEST_ERROR,
    ERR_NETWORK_TIMEOUT,
    FETCH_WEBPAGE_OUTPARM_LIMIT_DESC,
    FETCHPAGE_INPUT_MAX_CONTENT_LENGTH,
    FETCHPAGE_OUTLIMIT_BODY_BYTES,
    TOOL_BROWSER_UA,
)
from app.tools.tool_response import build_error, build_success, build_warning
from app.tools.toolhelper.tool_utils import save_text_to_file
from app.tools.validate.timeout_validator import validate_timeout
from app.tools.validate.url_validator import transcode_url, validate_proxy, validate_url
from app.utils.artifacts import declare_artifact_file  # 产物声明(五字段契约) — 小欧 2026-11-21
from app.utils.text_codec import decode_text_normalized, decode_with_encoding
from app.utils.text_utils import smart_truncate_text

_VOID_ELEMENTS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img",
    "input", "link", "meta", "param", "source", "track", "wbr",
})

# prompt 提取的正文预算(字符) — 防巨页全文直灌 LLM 爆上下文(保留头尾省略中间) — 小欧 2026-10-20
FETCHPAGE_PROMPT_EXTRACT_BUDGET = 60_000

# 外部抓取API兜底内容的最短可用长度(字符): 低于此值视为导航壳/空页, 继续降级 — 商量 2026-11-24
EXTERNAL_FETCH_MIN_CHARS = 200

# HTML meta charset 只在前 4KB 内声明才有效(浏览器同规) — 小欧 2026-12-06
_META_SCAN_BYTES = 4096
_META_CHARSET_RE = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_-]+)""", re.I
)


def _normalize_charset(name: str) -> Optional[str]:
    """规范化 charset 名称, 不可用返回 None — 小欧 2026-12-06

    HTML 里常见 gb2312/gbk 声明而实际是 gb18030 超集, 统一提升到 gb18030 才能
    解出全部字符; utf8 等简写补上连字符。
    """
    if not name:
        return None
    charset = name.strip().strip('"\'')
    if not charset:
        return None
    lowered = charset.lower().replace("_", "-")
    if lowered in ("gb2312", "gbk", "gb18030", "x-gbk"):
        return "gb18030"
    # HTML5: iso-8859-1 声明的网页实际按 Windows-1252 解码, 否则弯引号/欧元变 C1 控制符 — 小欧 2026-12-07
    if lowered in ("iso-8859-1", "iso8859-1", "latin1", "latin-1", "l1"):
        return "cp1252"
    if lowered in ("utf8", "utf-8"):
        return "utf-8"
    if lowered in ("utf16", "utf-16", "utf16le"):
        return "utf-16"
    try:
        codecs.lookup(charset)
    except LookupError:
        return None
    return charset


def _charset_from_content_type(content_type: Optional[str]) -> Optional[str]:
    """从 Content-Type 响应头取 charset — 小欧 2026-12-06"""
    if not content_type:
        return None
    for part in content_type.split(";")[1:]:
        key, _, value = part.partition("=")
        if key.strip().lower() == "charset":
            return _normalize_charset(value)
    return None


def _charset_from_meta(raw: bytes) -> Optional[str]:
    """从 HTML 头部 meta 标签取 charset — 小欧 2026-12-06

    按 latin-1 无损映射成 str 后匹配, 只碰 ASCII 结构不碰正文, 不会引入解码错误。
    """
    m = _META_CHARSET_RE.search(raw[:_META_SCAN_BYTES])
    if not m:
        return None
    return _normalize_charset(m.group(1).decode("latin-1"))


def _decode_html_bytes(raw: bytes, content_type: Optional[str] = None) -> str:
    """网页正文解码 — 小欧 2026-12-06

    优先级遵循 HTML 规范: 响应头 charset → meta charset → 内容判定单源。
    声明编码必须能严格解码(无替换符)才采信, 声明错误/过时(常见)时回落判定,
    避免"声明 utf-8 实为 GBK"整页乱码。
    """
    if not raw:
        return ""
    declared = _charset_from_content_type(content_type) or _charset_from_meta(raw)
    if declared:
        text, damaged = decode_with_encoding(raw, declared)
        if text is not None and not damaged:
            return text
    text, _verdict = decode_text_normalized(raw)
    return text


def _match_attrs(attrs: Dict[str, str], required: Dict[str, str]) -> bool:
    """检查HTML属性是否匹配要求的模式 — 小沈 2026-07-08"""
    for key, val in required.items():
        actual = attrs.get(key)
        if actual is None:
            return False
        if val is True:
            continue
        if hasattr(val, "search"):
            if not val.search(actual):
                return False
        elif val != actual:
            return False
    return True


class _ContentExtractor(HTMLParser):
    """用HTMLParser正确提取匹配指定属性的容器内容(处理嵌套标签)—小欧2026-06-23"""

    def __init__(self, tag_matchers: List[tuple]):
        super().__init__(convert_charrefs=False)
        self._tag_matchers = tag_matchers
        self._depth = 0
        self._started = False
        self._parts: List[str] = []
        self._found: Optional[str] = None

    def handle_starttag(self, tag, attrs):
        if self._started:
            if tag not in _VOID_ELEMENTS:
                self._depth += 1
            self._parts.append(self.get_starttag_text())
        elif self._found is None:
            for t, attr_dict in self._tag_matchers:
                if tag == t and _match_attrs(dict(attrs), attr_dict):
                    self._started = True
                    self._depth = 0
                    self._parts = []
                    break

    def handle_endtag(self, tag):
        if self._started:
            if self._depth == 0 and any(tag == t for t, _ in self._tag_matchers):
                self._found = "".join(self._parts)
                self._started = False
            else:
                if self._depth > 0:
                    self._parts.append(f"</{tag}>")
                if tag not in _VOID_ELEMENTS:
                    self._depth -= 1

    def handle_startendtag(self, tag, attrs):
        if self._started:
            self._parts.append(self.get_starttag_text())

    def handle_data(self, data):
        if self._started:
            self._parts.append(data)

    def handle_entityref(self, name):
        if self._started:
            self._parts.append(f"&{name};")

    def handle_charref(self, name):
        if self._started:
            self._parts.append(f"&#{name};")

    def handle_comment(self, data):
        pass

    def get_content(self) -> Optional[str]:
        return self._found


def _extract_main_content(html: str) -> Optional[str]:
    """提取页面主要内容区域HTML — 小欧 2026-06-23

    用HTMLParser正确提取正文容器(处理嵌套标签):
    1. <article> 语义标签
    2. <main> 语义标签
    3. <div id="main">
    4. <div class~=w3-main> (w3schools典型结构)
    5. <div class/id 含 content/main/article/post/entry
    找不到则返回None。
    """
    id_main = re.compile(r'(?:^|\s)main(?:\s|$)')
    w3_main = re.compile(r'w3-main')
    content_like = re.compile(r'(?:content|main|article|post|entry)')
    tag_matchers = [
        ("article", {}),
        ("main", {}),
        ("div", {"id": "main"}),
        ("div", {"class": w3_main}),
        ("div", {"id": id_main}),
        ("div", {"class": content_like}),
    ]
    extractor = _ContentExtractor(tag_matchers)
    extractor.feed(html)
    content = extractor.get_content()
    if content:
        text_len = len(re.sub(r'<[^>]+>', "", content).strip())
        if text_len > 50:
            return content
    return None


def _convert_html2text(html: str) -> str:
    """html2text转换 — 小欧 2026-07-08"""
    h = html2text.HTML2Text()
    h.body_width = 0
    h.ignore_links = False
    h.ignore_images = False
    h.ignore_tables = False
    h.emphasis_mark = "*"
    h.strong_mark = "**"
    return h.handle(html)


def _extract_via_trafilatura(html: str) -> Optional[str]:
    """trafilatura提取正文Markdown(质量优于html2text), 失败返回None — 小欧 2026-07-17"""
    if _TRAFILATURA is None:
        return None
    try:
        md = _TRAFILATURA.extract(html, output_format="markdown", include_comments=False)
        if md and len(md.strip()) > 50:
            return md.strip()
    except Exception:
        pass
    return None


def _clean_markdown_content(text: str) -> str:
    """清理markdown导航噪音 — 小沈 2026-07-05 (html2text已处理实体和注释，简化)"""
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\bnew\b\s*\|\s*\bpast\b\s*\|\s*\bcomments?\b[^\n]*?(?:login|submit)\b[^\n]*?1\.', '1.', text, flags=re.IGNORECASE)
    text = re.sub(r'\bask\b\s*\|\s*\bshow\b\s*\|\s*\bjobs?\b[^\n]*?(?:login|submit)\b[^\n]*?1\.', '1.', text, flags=re.IGNORECASE)
    text = re.sub(r'\d+\s+points?\s+by\s+\S+[^\n]*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\|?\s*\d+\s+comments?\b', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\|?\s*hide\?id=\S+', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()


def _balanced_braces_extract(text: str, start: int = 0) -> Optional[str]:
    """从start位置找第一个{，返回平衡大括号匹配的完整JSON字符串 — 小沈 2026-07-08

    正确处理嵌套大括号和字符串中的转义引号，
    解决旧版正则{.*?}在嵌套JSON时截断的问题。
    """
    brace_start = text.find('{', start)
    if brace_start == -1:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(brace_start, len(text)):
        ch = text[i]
        if escape:
            escape = False
            continue
        if ch == '\\' and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if not in_string:
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return text[brace_start:i + 1]
    return None


def _extract_ssr_json_content(html: str) -> Optional[str]:
    """从SPA站点的SSR JSON中提取文章内容 — 小欧 2026-07-08
    小沈 2026-07-08: 替换为正则+平衡大括号匹配，支持嵌套JSON

    支持:
      - window.__INITIAL_STATE__ (CSDN等Vue SSR)
      - window.__NUXT__ (掘金等Nuxt.js)
      - <script id="__NEXT_DATA__"> (Next.js)
    递归扫描JSON中所有 title+description/summary 字段对。
    """
    # 各SSR框架：找到前缀后，用平衡大括号匹配提取完整JSON
    prefixes = [
        r'window\.__INITIAL_STATE__\s*=\s*',
        r'window\.__NUXT__\s*=\s*',
        r'<script\s+id="__NEXT_DATA__"[^>]*>\s*',
    ]
    articles = []
    for pat in prefixes:
        m = re.search(pat, html, re.DOTALL)
        if not m:
            continue
        json_str = _balanced_braces_extract(html, m.end())
        if not json_str:
            continue
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError:
            continue
        _scan_json_for_articles(data, articles, max_items=50)
        if articles:
            break

    if not articles:
        return None

    lines = []
    for art in articles:
        t = art.get("title", "").strip()
        d = art.get("desc", "").strip()
        if not t or len(t) < 4:
            continue
        if d:
            lines.append(f"- {t}: {d[:FETCH_WEBPAGE_OUTPARM_LIMIT_DESC]}")
        else:
            lines.append(f"- {t}")
    return "\n".join(lines) if lines else None


def _scan_json_for_articles(obj, results, max_items=50, depth=0):
    """递归扫描JSON找 title+description/summary 文章对 — 小欧 2026-07-08"""
    if depth > 6 or len(results) >= max_items:
        return
    if isinstance(obj, dict):
        title = obj.get("title") or obj.get("articleTitle") or ""
        if isinstance(title, str) and len(title) > 4:
            desc = (obj.get("description") or obj.get("summary")
                    or obj.get("desc") or obj.get("digest") or "")
            if isinstance(desc, str):
                results.append({"title": title.strip(), "desc": desc.strip()})
        for v in obj.values():
            _scan_json_for_articles(v, results, max_items, depth + 1)
    elif isinstance(obj, list):
        for item in obj:
            _scan_json_for_articles(item, results, max_items, depth + 1)


def _html_to_markdown(html: str) -> str:
    """html2text 转换HTML为Markdown — 小沈 2026-07-05
    小欧 2026-07-08: 加入_extract_ssr_json_content兜底
    小欧 2026-07-17: 优先trafilatura提取正文(质量优于html2text), 失败回落原链路"""
    md = _extract_via_trafilatura(html)
    if md:
        return _clean_markdown_content(md)
    main_html = _extract_main_content(html)
    if main_html:
        return _clean_markdown_content(_convert_html2text(main_html))

    ssr_md = _extract_ssr_json_content(html)
    if ssr_md:
        return ssr_md

    return _clean_markdown_content(_convert_html2text(html))


def _has_embedded_state(html: str) -> bool:
    """检查HTML是否含有可在HTTP层提取的SSR JSON — 小沈 2026-07-08 (从rolling-reader借鉴)"""
    patterns = [
        r'window\.__INITIAL_STATE__\s*=\s*\{',
        r'window\.__NUXT__\s*=\s*\{',
        r'<script id="__NEXT_DATA__"',
    ]
    for pat in patterns:
        if re.search(pat, html, re.IGNORECASE):
            return True
    return False


def _needs_browser(html: str, status_code: int, mime: str) -> tuple:
    """检测页面是否需要浏览器渲染 — 小沈 2026-07-08 (从rolling-reader http.py needs_browser() V4借鉴)

    Returns:
        (needs_browser: bool, reason: str)
    """
    if not html:
        return False, ""

    if "application/json" in mime:
        return False, ""

    if status_code in (400, 401, 403, 407):
        return True, f"http_{status_code}"

    if len(html) < 500:
        return True, "short_html"

    # SSR JSON override: 有嵌入state的页面无需浏览器
    if _has_embedded_state(html):
        return False, ""

    # 空标题检测 — 小沈 2026-07-08
    title_match = re.search(r'<title[^>]*>\s*</title>', html, re.IGNORECASE)
    if title_match and len(html) < 20000:
        return True, "empty_title"

    lower_html = html.lower()
    js_markers = ['id="app"', "id='app'", 'id="root"', "id='root'",
                  'id="__next"', "id='__next'",
                  'id="__nuxt"', "id='__nuxt'",
                  "enable javascript", "you need javascript", "javascript is required"]
    for marker in js_markers:
        if marker in lower_html:
            return True, "js_marker"

    # Body 脚本占比检测 — 小沈 2026-07-08
    body_m = re.search(r'<body[^>]*>(.*?)</body>', html, re.DOTALL | re.IGNORECASE)
    if body_m:
        body_html = body_m.group(1)
        scripts = re.findall(r'<script[^>]*>.*?</script>', body_html, re.DOTALL | re.IGNORECASE)
        script_text_len = sum(len(s) for s in scripts)
        if len(body_html) > 0 and script_text_len / len(body_html) > 0.50:
            return True, f"high_script_ratio:{script_text_len/max(len(body_html),1):.0%}"

    # Text ratio 分析
    text_content = re.sub(r'<[^>]+>', ' ', html)
    text_content = re.sub(r'\s+', ' ', text_content).strip()
    text_len = len(text_content)
    html_len = len(html)
    text_ratio = text_len / max(html_len, 1)

    if text_ratio < 0.005:
        return True, f"ratio_near_zero:{text_ratio:.4f}"

    if text_len < 200 and text_ratio < 0.15:
        return True, f"tiny_shell:tlen={text_len}"

    if html_len > 50000 and text_ratio < 0.018 and text_len < 3000:
        return True, f"large_page_low_ratio:{text_ratio:.4f}"

    # 空 main 容器检测（轻量正则，避免调_extract_main_content重复解析）— 小沈 2026-07-08
    main_tags = re.findall(r'<(?:main|article)[^>]*>(.*?)</(?:main|article)>', html, re.DOTALL | re.IGNORECASE)
    for main_html in main_tags:
        main_text = re.sub(r'<[^>]+>', ' ', main_html)
        main_text = re.sub(r'\s+', ' ', main_text).strip()
        if len(main_text) < 50 and text_len > 300:
            return True, "empty_main"

    return False, ""


def _build_fetch_webpage_llm_data(
    exec_code: str, duration_ms: int, url: str = "", extract_format: str = "markdown",
    status_code: int = 0, truncated: bool = False,
    err_code: str = "", detail: str = "", hint: str = "",
    mime_type: str = "",
    prompt: Optional[str] = None, js_render: bool = False, timeout: int = 30,
    proxy: Optional[str] = None,
) -> Dict[str, Any]:
    """fetch_webpage的llm_data构建函数 — 小健 2026-06-21 — 小欧 2026-06-22 — 小欧 2026-07-05 过滤None值"""
    _act_params = {"url": url, "extract_format": extract_format, "js_render": js_render, "timeout": timeout}
    if prompt is not None:
        _act_params["prompt"] = prompt
    if proxy is not None:
        _act_params["proxy"] = proxy
    if exec_code == "error":
        return {
            "summary": f"读网页{url}，失败",
            "action": {"tool": "fetchpage", "tool_zh": "读网页", "params": _act_params},
            "status": {"exec_code": "error", "message": "失败", "code": err_code, "detail": detail, "hint": hint if hint else "请检查URL和网络连接"},
            "duration_ms": duration_ms,
            "metrics": {},
        }
    if exec_code == "warning":
        base_msg = f"读网页{url}，完成但有警告"
        if mime_type:
            base_msg = f"读网页{url}，完成但有警告：{mime_type}，HTTP {status_code}"
        return {
            "summary": base_msg,
            "action": {"tool": "fetchpage", "tool_zh": "读网页", "params": _act_params},
            "status": {"exec_code": "warning", "message": (f"完成但有警告：{mime_type}，HTTP {status_code}" if mime_type else f"完成但有警告：{extract_format}格式，HTTP {status_code}"), "code": "", "detail": detail, "hint": hint},
            "duration_ms": duration_ms,
            "metrics": {"status_code": {"value": status_code, "text": f"HTTP {status_code}"}} if status_code else {},
        }
    if mime_type:
        summary = f"读网页{url}，成功：{mime_type}，HTTP {status_code}"
    else:
        summary = f"读网页{url}，成功：{extract_format}格式，HTTP {status_code}"  # 2026-10-14 小欧 - summary 统一口径: 动词用 tool_zh(读网页) — 小欧-2026-10-14
    if truncated:
        summary += "（内容有部分截断）"
    # 2026-10-20 小欧 - FIX: success 分支原硬编码 detail="" 把 detail 丢弃, 注记(Jina兜底/prompt提取)无法呈现;
    #   现并入 summary/status.detail(空 detail 行为不变) — 小欧-2026-10-20
    if detail:
        summary += f"（{detail}）"
    return {
        "summary": summary,
        "action": {"tool": "fetchpage", "tool_zh": "读网页", "params": _act_params},
        "status": {"exec_code": "success", "message": f"成功：{mime_type}，HTTP {status_code}" if mime_type else f"成功：{extract_format}格式，HTTP {status_code}", "code": "", "detail": detail, "hint": ""},
        "duration_ms": duration_ms,
        "metrics": {"status_code": {"value": status_code, "text": f"HTTP {status_code}"}},
    }


def _extract_html_content(html_content: str, extract_format: str) -> Tuple[str, bool]:
    """3路格式提取(零截断, Tool 层不限制正文长度; 截断收口于 observation_formatter OBS_FETCHPAGE) — 小欧 2026-06-22 — 小欧 2026-07-20 去除 max_len 截断"""
    if extract_format == "html":
        content = html_content
    elif extract_format == "text":
        content = SCRIPT_TAG_PATTERN.sub('', html_content)
        content = STYLE_TAG_PATTERN.sub('', content)
        content = HTML_TAG_PATTERN.sub(' ', content)
        content = MULTI_WHITESPACE_PATTERN.sub(' ', content).strip()
    else:
        content = _html_to_markdown(html_content)
    return content, False


async def _extract_by_prompt(content: str, prompt: str, timeout: int, t0: float = 0.0) -> Tuple[Optional[str], str]:
    """prompt 指令 LLM 精准提取(压缩摘要同源通道, 入口注入) — 小欧 2026-10-20
    2026-10-26 小沈 问题4: 加 t0 参数, LLM提取用总timeout剩余(原独立30-60s计时, 抓取耗时长时LLM可能超总timeout)
    输入: content 全文 / prompt 提取指令 / timeout 总上限(秒) / t0 开始时间戳(perf_counter)。
    输出: (提取文本, 注记detail); 提取文本 None = 提取失败 → 调用方降级使用完整原文。
    通道: tool_executor 注入的 _current_text_task 回调(闭包内部即压缩摘要公用函数
    call_llm_text_task — callTextForTask 适配钩子 + call_llm_with_fallback 兜底,
    任何 provider/model 通用); 未连接(直接调工具/无agent)或任何失败恒降级, 绝不因提取失败让工具报错。"""
    if not content or not prompt or not prompt.strip():
        return None, ""
    _extractor = get_current_text_task()
    if _extractor is None:
        logger.warning("[fetchpage] prompt提取降级: 无可用LLM通道(入口未注入回调) — 小欧 2026-10-20")
        return None, "未连接LLM通道,已降级返回完整内容"
    # 2026-10-26 小沈 问题4: LLM提取用总timeout剩余, 避免抓取耗时长时LLM超总timeout
    # 2026-10-26 小沈: 三堂会审P1修复 — LLM timeout 永远 ≤ 剩余时间; 剩余<10s直接降级不调LLM
    if t0 > 0:
        _elapsed = _time_mod.perf_counter() - t0
        _remaining = float(timeout) - _elapsed
    else:
        _remaining = float(timeout)
    if _remaining < 10.0:
        logger.warning(f"[fetchpage] prompt提取降级: 剩余时间{_remaining:.1f}s不足(总timeout={timeout}s)")
        return None, f"剩余时间{_remaining:.1f}s不足,跳过LLM提取"
    _llm_timeout = min(_remaining, 120.0)
    # 2026-10-26 小沈 三堂会审: system prompt 补禁围栏/禁前缀后缀/截断处理/保持结构化;
    #   user prompt 截断提示改判断式(原固定拼接"中间有省略"在未截断时误导LLM)
    # 2026-10-26 小沈 - notice消息: LLM提取前发start, 成功后发done, 失败发failed(同 installing/summarizing 模式)
    _notice_cb = get_current_notice_callback()
    if _notice_cb:
        await _notice_cb("extracting", "start", "按指令提取内容中...")
    _truncated = len(content) > FETCHPAGE_PROMPT_EXTRACT_BUDGET
    _header = "网页内容(因长度限制已截断, 保留头尾):" if _truncated else "网页内容:"
    try:
        text = (await asyncio.wait_for(
            _extractor([
                {"role": "system", "content": (
                    "你是网页内容提取助手。任务: 从给定的网页内容中, 严格按提取指令提取相关信息。\n"
                    "输出规则(必须严格遵守):\n"
                    "1. 只输出提取结果本身, 以 markdown 格式输出\n"
                    "2. 禁止任何前缀/后缀/解释/寒暄(如\"以下是提取结果:\"\"提取完成\"\"好的\")\n"
                    "3. 禁止用代码块围栏(```)包裹整个输出\n"
                    "4. 保持原文的结构化信息(表格/列表/代码块)原样提取, 不重组不改写\n"
                    "5. 网页内容可能因长度限制被截断(保留头尾、省略中间), 基于已有内容提取, 不得编造未出现的信息\n"
                    "6. 内容截断导致关键信息缺失时, 在输出末尾加一行: [网页内容已截断, 以上为现有部分]\n"
                    "7. 提取的信息与指令完全无关时, 仅输出: 未找到与指令相关的内容\n"
                    "8. 不要复述指令本身, 直接输出提取结果"
                )},
                {"role": "user", "content": (
                    f"提取指令: {prompt.strip()}\n\n"
                    f"{_header}\n"
                    f"{smart_truncate_text(content, FETCHPAGE_PROMPT_EXTRACT_BUDGET)}"
                )},
            ]),
            timeout=_llm_timeout,
        ) or "").strip()
        if not text:   # call_llm_text_task 失败/错误响应约定返空串, 视作提取失败 — 小欧 2026-10-20
            logger.warning("[fetchpage] prompt提取降级: LLM返回空(明细见通道日志)")
            if _notice_cb:
                await _notice_cb("extracting", "failed", "提取失败,返回完整内容")
            return None, "按prompt提取失败,已降级返回完整内容"
        if _notice_cb:
            await _notice_cb("extracting", "done", "内容提取完成")
        return text, "已按prompt完成内容提取"
    except asyncio.TimeoutError:
        logger.warning(f"[fetchpage] prompt提取超时降级: LLM耗时超{_llm_timeout:.0f}s")
        if _notice_cb:
            await _notice_cb("extracting", "failed", "提取超时,返回完整内容")
        return None, "按prompt提取超时,已降级返回完整内容"
    except Exception as e:
        logger.warning(f"[fetchpage] prompt提取异常降级: {type(e).__name__}: {e}")
        if _notice_cb:
            await _notice_cb("extracting", "failed", f"提取失败:{type(e).__name__}")
        return None, "按prompt提取失败,已降级返回完整内容"


def _build_media_result(url: str, mime: str, raw_bytes: bytes) -> Dict[str, Any]:
    """构建图片/PDF的base64附件响应 — 小欧 2026-06-22 — 小欧 2026-07-06 data仅保留content，其余通过summary
    小沈 2026-07-08: 删除未使用的response_status参数"""
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    data = {
        "content": f"[{mime} 文件,大小: {len(raw_bytes)} 字节]",
    }
    other_data = {
        "attachment": {
            "type": "base64",
            "mime": mime,
            "data": b64,
            "filename": url.split("/")[-1].split("?")[0] or "download",
        }
    }
    return {"data": data, "other_data": other_data}


def _pw_run(url: str, proxy: Optional[str], timeout: float,
            extract_format: str) -> Dict[str, Any]:
    """Playwright同步内核: 独立Proactor子循环跑, 规避主循环Selector约束 — 小欧 2026-07-17 — 小欧 2026-07-20 去除 max_tokens(正文零截断)"""
    async def _go() -> Dict[str, Any]:
        loop = asyncio.get_event_loop()
        loop.set_exception_handler(lambda loop, ctx: None)   # 吞掉transport后台Task泄漏(红字)
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return {"error": True, "error_detail": "js_render需要安装Playwright", "params": {"url": url}, "err_code": ERR_NETWORK_JS_RENDER, "detail": "js_render需要安装Playwright"}
        try:
            browser_config = {
                "headless": True,
                "proxy": {"server": proxy} if proxy else None,
            }
            async with async_playwright() as p:
                browser = await p.chromium.launch(**browser_config)
                try:
                    page = await browser.new_page()
                    page.set_default_timeout(timeout * 1000)  # 小欧 2026-07-18: 同步方法, 误加await会TypeError
                    await page.goto(url, wait_until="networkidle", timeout=timeout * 1000)
                    current_url = page.url
                    if current_url and current_url != url:
                        is_valid, err, _ = validate_url(current_url)
                        if not is_valid:
                            return {"error": True, "error_detail": f"重定向到不安全地址: {err or 'URL无效'}", "params": {"url": url}, "err_code": ERR_INVALID_URL, "detail": err}
                    html_content = await page.content()
                finally:
                    await browser.close()
            content, truncated = _extract_html_content(html_content, extract_format)
            return {
                "html_content": html_content,
                "extracted_content": content,
                "truncated": truncated,
                "content_type": "text/html",
                "status_code": 200,
            }
        except Exception as e:
            return {"error": True, "error_detail": str(e), "params": {"url": url}, "err_code": ERR_NETWORK_JS_RENDER, "detail": str(e)}

    if sys.platform == "win32" and hasattr(asyncio, "ProactorEventLoop"):
        loop = asyncio.ProactorEventLoop()
        try:
            return loop.run_until_complete(_go())
        finally:
            loop.close()
    return asyncio.run(_go())


async def _fetch_via_playwright(url: str, proxy: Optional[str], timeout: float,
                                 extract_format: str) -> Dict[str, Any]:
    """Playwright路径封装(隔离执行) — 小欧 2026-07-17 改为子循环隔离 — 小欧 2026-07-20 去除 max_tokens(正文零截断)"""
    try:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: _pw_run(url, proxy, timeout, extract_format))
    except Exception as e:
        return {"error": True, "error_detail": str(e), "params": {"url": url}, "err_code": ERR_NETWORK_JS_RENDER, "detail": str(e)}


# 外部抓取API兜底(免费第三方Jina Reader,无需API key,零本地依赖)
# 特点: 自有IP+指纹, 能绕过Cloudflare等反爬; 缺点是可能也被反爬(稳定性一般)
# 未来可替换为: Firecrawl/Parallel(需API key+费用, 但更稳定) — 小欧 2026-07-29
async def _fetch_via_external_reader(url: str, timeout: float, proxy: Optional[str] = None) -> Optional[str]:
    """外部抓取API兜底(Jina Reader, 零本地浏览器, 可选) — 小欧 2026-07-17
    timeout 为本次预算剩余秒数, 与 Exa/Firecrawl 同一条时间线 — 商量 2026-11-24"""
    try:
        async with create_http_client(timeout_sec=timeout, proxy=proxy) as client:
            r = await client.get(f"https://r.jina.ai/{url}")
            if r.status_code == 200:
                md = r.text.strip()
                if md:
                    return md
    except Exception as exc:
        logger.warning(f"[fetchpage] Jina Reader 失败: {type(exc).__name__}: {str(exc)[:FETCH_WEBPAGE_OUTPARM_LIMIT_DESC]}")
    return None


# 2026-11-23 商量 - 抓取链外部API兜底(补 Jina 单点, keyless):
#   Exa web_fetch_exa(须带浏览器UA实测必需) / Firecrawl firecrawl_scrape(免费层JS渲染+强反爬, 免UA)
#   两者均走 MCP tools/call, 返回干净 markdown; 失败返回 None 不抛(降级链继续)
async def _fetch_via_exa(url: str, timeout: float, proxy: Optional[str] = None) -> Optional[str]:
    """Exa web_fetch_exa 抓取兜底(keyless, 须带浏览器UA) — 商量 2026-11-23"""
    try:
        frame = await call_tool("https://mcp.exa.ai/mcp", "web_fetch_exa", {"urls": [url]}, timeout, proxy)
        return result_text(frame) or None
    except Exception as exc:
        logger.warning(f"[fetchpage] Exa 抓取失败: {type(exc).__name__}: {str(exc)[:FETCH_WEBPAGE_OUTPARM_LIMIT_DESC]}")
        return None


async def _fetch_via_firecrawl(url: str, timeout: float, proxy: Optional[str] = None) -> Optional[str]:
    """Firecrawl firecrawl_scrape 抓取(keyless 免费层, JS渲染+强反爬) — 商量 2026-11-23
    2026-11-24 商量 - 提为外部链首位: 云端代抓反反爬最强, 实测返回干净 markdown(37k字)"""
    try:
        frame = await call_tool(
            "https://mcp.firecrawl.dev/v2/mcp", "firecrawl_scrape",
            {"url": url, "formats": ["markdown"]}, timeout, proxy,
        )
        # 实测 firecrawl_scrape 返回 structuredContent{markdown} 干净文本; text 是 JSON 包裹, 优先 markdown
        md = str(result_structured(frame).get("markdown") or "")
        return md or result_text(frame) or None
    except Exception as exc:
        logger.warning(f"[fetchpage] Firecrawl 抓取失败: {type(exc).__name__}: {str(exc)[:FETCH_WEBPAGE_OUTPARM_LIMIT_DESC]}")
        return None


# 2026-11-24 商量 - 新增 Tavily /extract 云端代抓(同 searchweb 的 key 复用: tool_websearch_Tavily_key /
#   env TAVILY_API_KEY); 实测返回 {results:[{url, raw_content}]} 干净正文(34k字); 无 key/失败返回 None 链续走
async def _fetch_via_tavily_extract(url: str, timeout: float, proxy: Optional[str] = None) -> Optional[str]:
    """Tavily /extract 云端代抓兜底(需 key) — 商量 2026-11-24"""
    from app.config import get_config  # 惰性导入, 与 search_web._search_tavily 同风格

    api_key = (get_config().get("tool_websearch_Tavily_key", "") or "").strip()
    if not api_key:
        return None
    try:
        async with create_http_client(timeout_sec=timeout, proxy=proxy) as client:
            r = await client.post(
                "https://api.tavily.com/extract",
                json={"urls": [url]},
                headers={"Authorization": f"Bearer {api_key}"},
            )
            if r.status_code != 200:
                logger.warning(f"[fetchpage] Tavily extract 失败: HTTP {r.status_code}")
                return None
            results = (r.json() or {}).get("results") or []
            return str(results[0].get("raw_content") or "") if results else None
    except Exception as exc:
        logger.warning(f"[fetchpage] Tavily extract 失败: {type(exc).__name__}: {str(exc)[:FETCH_WEBPAGE_OUTPARM_LIMIT_DESC]}")
        return None


# 2026-11-24 商量 - 外部链重排(Firecrawl→Tavily→Jina→Exa): 云端代抓(反反爬最强)打头,
#   Jina/Exa(keyless)后置补位; 每家失败返回 None 链续走, 首个达标(≥EXTERNAL_FETCH_MIN_CHARS)即用
_EXTERNAL_FETCHERS = (
    ("Firecrawl", _fetch_via_firecrawl),
    ("Tavily", _fetch_via_tavily_extract),
    ("Jina Reader", _fetch_via_external_reader),
    ("Exa", _fetch_via_exa),
)


async def _fetch_via_external_providers(url: str, deadline: float, proxy: Optional[str]) -> Optional[Tuple[str, str]]:
    """外部抓取API降级链(Jina→Exa→Firecrawl): 剩余预算内逐家尝试, 首个达标内容即返回 (来源, 正文)，全失败 None — 商量 2026-11-24"""
    for provider, fetch in _EXTERNAL_FETCHERS:
        left = deadline - _time_mod.perf_counter()
        if left <= 1:
            logger.warning(f"[fetchpage] 外部API兜底预算耗尽(剩余{left:.1f}s), 跳过{provider}")
            return None
        md = await fetch(url, left, proxy)
        if md and len(md) >= EXTERNAL_FETCH_MIN_CHARS:
            return provider, md
    return None


async def _external_api_fallback(
    url: str,
    deadline: float,
    proxy: Optional[str],
    save_to: Optional[str],
) -> Optional[Dict[str, Any]]:
    """外部抓取API兜底: 抓取+clean+落盘, 只回 raw dict; prompt 提取决策上移到调用闭包 — 商量 2026-11-24

    单一职责(SRP): 本函数不承担 LLM 提取, 消除 run_prompt 布尔透传(KISS)。提取由 fetchpage 内闭包决定。
    """
    found = await _fetch_via_external_providers(url, deadline, proxy)
    if not found:
        return None
    provider, md = found
    content = _clean_markdown_content(md)
    save_note = ""
    saved_path = ""
    if save_to:
        save_note, saved_path = await save_text_to_file(save_to, content)
    return {"provider": provider, "content": content, "save_note": save_note, "saved_path": saved_path}


# save_text_to_file 已抽取至 app/tools/toolhelper/tool_utils.py 公用函数 — 小沈 2026-10-26


def _build_browser_headers() -> Dict[str, str]:
    """完整浏览器HTTP头(含sec-ch-ua/sec-fetch-*),模拟真实Chrome请求 — 小欧 2026-07-29"""
    return {
        "User-Agent": TOOL_BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "document",
        "sec-fetch-mode": "navigate",
        "sec-fetch-site": "none",
        "sec-fetch-user": "?1",
    }


async def fetchpage(
    url: str,
    prompt: Optional[str] = None,
    extract_format: str = "markdown",
    js_render: bool = False,
    timeout: int = 30,
    proxy: Optional[str] = None,
    save_to: Optional[str] = None,
) -> Dict[str, Any]:
    """获取网页内容 — 小健 2026-06-21 — 小欧 2026-06-22 独立文件 — 小欧 2026-07-20 去除 max_tokens(正文零截断, 截断收口于 OBS_FETCHPAGE)
    2026-10-26 小沈: format=markdown时Jina优先; save_to指定时自动落盘"""
    if url is None:
        llm_data = _build_fetch_webpage_llm_data("error", 0, "", extract_format, err_code=ERR_INVALID_URL, detail="URL不能为空", hint="请提供要获取的网页URL", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)
    timeout_valid, timeout_err, _ = validate_timeout(timeout, "fetchpage")
    if not timeout_valid:
        llm_data = _build_fetch_webpage_llm_data("error", 0, url, extract_format, err_code=ERR_INVALID_URL, detail=timeout_err, hint="请检查超时设置", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)

    proxy_valid, proxy_err, _ = validate_proxy(proxy)
    if not proxy_valid:
        llm_data = _build_fetch_webpage_llm_data("error", 0, url, extract_format, err_code=ERR_INVALID_URL, detail=proxy_err, hint="请检查代理配置", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)

    t0 = _time_mod.perf_counter()
    # 外部抓取API与静态抓取共享一条时间线: 任何一个网络腿都不得超过声明的 timeout — 商量 2026-11-24
    deadline = t0 + timeout

    async def _external_fallback_result(run_prompt: bool) -> Optional[Dict[str, Any]]:
        """外部API兜底成功即包装成工具响应(Jina→Exa→Firecrawl, 剩余预算内逐家尝试)，全失败 None — 商量 2026-11-24

        run_prompt: markdown 优先分支沿用既有定案(外部API成功不执行 prompt)，其余降级分支执行 prompt 提取。
        """
        fb = await _external_api_fallback(url, deadline, proxy, save_to)
        if not fb:
            return None
        content = fb["content"]
        note = fb["save_note"]
        # run_prompt 决策在闭包内单点收口: markdown 优先分支不提取 prompt, 降级分支执行提取 (KISS 消除透传) — 商量 2026-11-24
        if run_prompt and prompt:
            extracted, pnote = await _extract_by_prompt(content, prompt, timeout, t0)
            if extracted is not None:
                content = extracted
                note = pnote
        detail = f"内容来自外部API({fb['provider']})兜底"
        if prompt and not run_prompt:
            detail += ";prompt因外部API成功未执行"
        if note:
            detail += f"；{note}"
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        artifacts = declare_artifact_file({}, fb["saved_path"]) if fb["saved_path"] else {}
        if len(content) >= 100:
            llm_data = _build_fetch_webpage_llm_data("success", duration_ms, url, extract_format, 200, False, detail=detail, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
            return build_success(data={"content": content}, llm_data=llm_data, other_data=artifacts)
        # 清理后过短 → warning, 与 Jina 成功路径同一口径
        llm_data = _build_fetch_webpage_llm_data("warning", duration_ms, url, extract_format, 200, False, detail=detail, hint="尝试其他的网站地址", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_warning(data={} if len(content) < 30 else {"content": content}, llm_data=llm_data, other_data=artifacts)

    try:
        # 非ASCII URL转码(IDNA+percent-encoding) — 小欧 2026-07-25  — 2026-07-28 小欧: 加 None 防御
        try:
            url.encode("ascii")
        except (UnicodeEncodeError, UnicodeDecodeError):
            url = transcode_url(url)

        is_valid, error_msg, warning_msg = validate_url(url)
        if not is_valid:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            _detail = error_msg or "URL格式无效"
            _hint = "请检查URL格式"
            # 2026-12-03 17:12:50 小欧 - file:// 被拒时点名本地工具: 2026-12-02 实测模型连试
            #   file/回环/内网四次全失败、绕8分钟, 只因错误文案没告诉它该用 readmedia。
            if str(url).strip().lower().startswith("file:"):
                _detail = f"{_detail}；本工具不支持file:m模式读取文件"
                _hint = "读取本地文件用 readmedia 等read工具,或已注入附件；读取网页用 http/https"
            llm_data = _build_fetch_webpage_llm_data("error", duration_ms, url, extract_format, err_code=ERR_INVALID_URL, detail=_detail, hint=_hint, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
            return build_error(data={}, llm_data=llm_data)
        if warning_msg:
            logger.warning(f"[fetchpage] {warning_msg}")

        net_info = check_network()
        if not net_info["connected"]:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            llm_data = _build_fetch_webpage_llm_data("error", duration_ms, url, extract_format, err_code=ERR_NETWORK_DOWN, detail="网络不可用", hint="请检查网络连接", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
            return build_error(data={}, llm_data=llm_data)

        headers = _build_browser_headers()

        # 2026-10-26 小沈 问题1-8重构: format=markdown且js_render=False时Jina优先
        #   外部API直接出MD+绕反爬, 成功则不调LLM(prompt不执行); 失败降级httpx静态+本地库
        if extract_format == "markdown" and not js_render:
            _external_result = await _external_fallback_result(run_prompt=False)
            if _external_result:
                return _external_result
            # 外部API全部失败 → 继续走下方httpx静态抓取(降级)

        playwright_result = None
        js_render_ok = False
        if js_render:
            playwright_result = await _fetch_via_playwright(url, proxy, timeout, extract_format)
            js_render_ok = not playwright_result.get("error")
        if js_render and playwright_result.get("error"):
            # 浏览器渲染失败 → 外部API兜底链(prompt 提取+落盘) — 小欧 2026-07-17
            _external_result = await _external_fallback_result(run_prompt=True)
            if _external_result:
                return _external_result
            logger.warning(f"js_render渲染失败, 外部API兜底失败, 回落静态抓取: {playwright_result.get('detail')}")
            # 不return, 继续下方静态抓取
        elif js_render and not playwright_result.get("error"):
            # js_render成功: 取L1渲染结果, 不进静态抓取 — 小欧 2026-07-17
            html_content = playwright_result["html_content"]
            extracted_content = playwright_result["extracted_content"]
            truncated = playwright_result["truncated"]
            content_type = playwright_result["content_type"]
            status_code = playwright_result["status_code"]
            mime = content_type.split(";")[0].strip().lower() if content_type else ""
        # =============================================================================
        # 静态HTTP GET — 多级降级架构(自上而下):
        #   L0. 正常200 → 提取正文/自动检测图片PDF
        #   L1. 403 → Jina Reader降级(第三方API,免费,绕Cloudflare) — 2026-07-29
        #   L2. cf-mitigated → UA降级重试 — 原逻辑保留
        #   L3. 以上全失败 → raise_for_status → ERR_NETWORK_HTTP_ERROR
        # JS渲染走独立Playwright子循环,不在此链中
        # =============================================================================
        if not js_render_ok:
            async with create_http_client(timeout_sec=timeout, proxy=proxy) as client:
                actual_headers = dict(headers)

                # 流式请求 + 读取硬截断5MB防OOM — 小沈 2026-07-05
                async with client.stream("GET", url, headers=actual_headers) as resp:
                    content_type = resp.headers.get("content-type", "")
                    mime = content_type.split(";")[0].strip().lower() if content_type else ""

                    if resp.status_code == 403:
                        # [L1] 403 → 外部API兜底链降级(免费第三方API, 绕Cloudflare反爬) — 小欧 2026-07-29
                        _external_result = await _external_fallback_result(run_prompt=True)
                        if _external_result:
                            return _external_result
                        # [L2] 外部API失败→尝试cf-mitigated UA降级 — 小欧 2026-07-29
                        if resp.headers.get("cf-mitigated") == "challenge":
                            logger.info(f"[fetchpage] Cloudflare挑战检测,降级UA重试: {url}")
                            actual_headers["User-Agent"] = "Chrome/120.0.0.0"
                            cf_resp = await client.get(url, headers=actual_headers)
                            cf_resp.raise_for_status()
                            content_type = cf_resp.headers.get("content-type", "")
                            mime = content_type.split(";")[0].strip().lower() if content_type else ""
                            if mime and (mime.startswith("image/") or mime in ("application/pdf",)):
                                raw_bytes = cf_resp.content
                                media_result = _build_media_result(url, mime, raw_bytes)
                                duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                                llm_data = _build_fetch_webpage_llm_data("success", duration_ms, url, extract_format, cf_resp.status_code, mime_type=mime, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
                                return build_success(data=media_result["data"], llm_data=llm_data, other_data=media_result["other_data"])
                            raw = cf_resp.content[:FETCHPAGE_OUTLIMIT_BODY_BYTES]
                            html_content = _decode_html_bytes(raw, content_type)
                            status_code = cf_resp.status_code
                        else:
                            resp.raise_for_status()
                    else:
                        resp.raise_for_status()

                        cl = resp.headers.get("content-length")
                        if cl and int(cl) > FETCHPAGE_INPUT_MAX_CONTENT_LENGTH:
                            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                            return build_error(data={}, llm_data=_build_fetch_webpage_llm_data("error", duration_ms, url, extract_format, err_code=ERR_NETWORK_REQUEST_ERROR, detail=f"内容过大({int(int(cl)/1024/1024)}MB)", hint="请使用更具体的URL或减少内容", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy))

                        if mime and (mime.startswith("image/") or mime in ("application/pdf",)):
                            raw_bytes = await resp.aread()
                            media_result = _build_media_result(url, mime, raw_bytes)
                            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
                            llm_data = _build_fetch_webpage_llm_data("success", duration_ms, url, extract_format, resp.status_code, mime_type=mime, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
                            return build_success(data=media_result["data"], llm_data=llm_data, other_data=media_result["other_data"])

                        chunks, total = [], 0
                        async for chunk in resp.aiter_bytes():
                            remaining = FETCHPAGE_OUTLIMIT_BODY_BYTES - total
                            if remaining <= 0:
                                break
                            chunks.append(chunk[:remaining] if len(chunk) > remaining else chunk)
                            total += len(chunk)
                        _raw_body = b''.join(chunks)
                        html_content = _decode_html_bytes(_raw_body, content_type)
                        status_code = resp.status_code

            # 自动Playwright回退 — 小沈 2026-07-08 (从rolling-reader needs_browser() V4借鉴)
            pw_content = None
            if not js_render_ok and _needs_browser(html_content, status_code, mime)[0]:
                logger.info(f"[fetchpage] SPA空壳检测,自动回退Playwright: {url}")
                pw_res = await _fetch_via_playwright(url, proxy, timeout, extract_format)
                if not pw_res.get("error"):
                    pw_content = pw_res
                else:
                    # 2026-11-24 商量 - DRY/退化修复: 原单点直调 Jina(_fetch_via_external_reader)绕过
                    #   _EXTERNAL_FETCHERS 统一链, 反爬 SPA 站时 Firecrawl/Tavily 云端代抓没机会出场;
                    #   改走统一链(Firecrawl→Tavily→Jina→Exa), 首个达标即用
                    found = await _fetch_via_external_providers(url, deadline, proxy)
                    if found:
                        ext_md = found[1]
                        pw_content = {"extracted_content": ext_md, "truncated": False, "content_type": "text/markdown", "status_code": 200}

            if pw_content:
                # HTTP HTML先提取做fallback — 小沈 2026-07-08
                http_extracted, http_truncated = _extract_html_content(html_content, extract_format)
                pw_extracted = pw_content["extracted_content"]
                # Playwright提取内容显著更好才用它,否则回退HTTP HTML
                if len(pw_extracted) >= len(http_extracted) * 1.5:
                    extracted_content = pw_extracted
                    truncated = pw_content["truncated"]
                    content_type = pw_content.get("content_type", content_type)
                    status_code = pw_content.get("status_code", status_code)
                else:
                    extracted_content, truncated = http_extracted, http_truncated
            else:
                extracted_content, truncated = _extract_html_content(html_content, extract_format)

        # =============================================================================
        # 数据设计：data仅保留content纯数据，format/content_type/truncated通过summary传递
        # summary 示例: "读网页http://x，成功：markdown格式，HTTP 200（内容有部分截断）"
        # — 小欧 2026-07-06
        # =============================================================================
        # 2026-10-26 小沈 问题1-7重构: prompt提取接入(主路径), 修吞注记+逻辑倒挂+降级截断
        #   问题4: _extract_by_prompt加t0, LLM提取用总timeout剩余
        _ext, _note = await _extract_by_prompt(extracted_content, prompt, timeout, t0)
        # 问题1+2: 无论成功失败都保留注记(原降级时_note被吞, LLM不知提取失败)
        _detail_note = _note or ""
        _llm_extract_ok = _ext is not None
        if _llm_extract_ok:
            extracted_content = _ext
        else:
            # 问题5: 降级时原文可能超6万字爆LLM上下文, 主动截断(原靠OBS兜底)
            if len(extracted_content) > FETCHPAGE_PROMPT_EXTRACT_BUDGET:
                extracted_content = smart_truncate_text(extracted_content, FETCHPAGE_PROMPT_EXTRACT_BUDGET)
                if _detail_note:
                    _detail_note += f"(原文已截断至{FETCHPAGE_PROMPT_EXTRACT_BUDGET}字符)"

        # 问题8: save_to落盘(走write工具完整安全链路)
        _save_detail = ""
        _saved_path = ""
        if save_to:
            _save_detail, _saved_path = await save_text_to_file(save_to, extracted_content)

        result_data = {"content": extracted_content}
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        content_len = len(extracted_content)

        # 问题3+7: LLM提取成功恒success(短结果是正常的, 如"未找到与指令相关的内容"不应走warning)
        if _llm_extract_ok:
            _detail = _detail_note or "已按prompt完成内容提取"
            if _save_detail:
                _detail += f";{_save_detail}"
            # ---- observation_formatter route -------------------------------------------
            # branch: #2 raw str
            # trigger: "content" in data and isinstance(data["content"], str)
            # handler: inline — 直接返回 data["content"], OBS_MAX_STRING_LENGTH 截断
            # file:    observation_formatter.py:117-122
            # ------------------------------------------------------------------------------
            llm_data = _build_fetch_webpage_llm_data("success", duration_ms, url, extract_format, status_code, truncated, detail=_detail, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
            return build_success(
                data=result_data, llm_data=llm_data,
                other_data=declare_artifact_file({}, _saved_path) if _saved_path else {},
            )

        # 非LLM提取路径(无prompt或降级): 原 content_len 判断
        if content_len >= 100:
            _detail = _detail_note
            if _save_detail:
                _detail = (_detail + ";" + _save_detail) if _detail else _save_detail
            llm_data = _build_fetch_webpage_llm_data("success", duration_ms, url, extract_format, status_code, truncated, detail=_detail, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
            return build_success(
                data=result_data, llm_data=llm_data,
                other_data=declare_artifact_file({}, _saved_path) if _saved_path else {},
            )
        result_data = {} if content_len < 30 else result_data
        llm_data = _build_fetch_webpage_llm_data("warning", duration_ms, url, extract_format, status_code, truncated, detail=_detail_note, hint="尝试其他的网站地址", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_warning(
            data=result_data, llm_data=llm_data,
            other_data=declare_artifact_file({}, _saved_path) if _saved_path else {},
        )

    except (httpx.TimeoutException, asyncio.TimeoutError):
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_fetch_webpage_llm_data("error", duration_ms, url, extract_format, err_code=ERR_NETWORK_TIMEOUT, detail=f"超时({timeout:.1f}秒)", hint="可增大timeout参数重试", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)
    except httpx.HTTPStatusError as e:
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        _sc = e.response.status_code
        if _sc == 429:
            _hint = "请求过于频繁(限流),请稍后重试或降低请求频率"
        elif 400 <= _sc < 500:
            # hint不重复具体状态码(detail已有"HTTP {_sc}"),仅给可行动建议 — 小欧 2026-07-17
            _hint = "客户端请求错误,请检查URL/请求方法与参数"
        elif 500 <= _sc < 600:
            _hint = "服务器暂时不可用,可稍后重试或换用其他地址"
        else:
            _hint = "请检查URL和服务器状态"  # 兜底 — 小欧 2026-07-17
        llm_data = _build_fetch_webpage_llm_data("error", duration_ms, url, extract_format, err_code=ERR_NETWORK_HTTP_ERROR, detail=f"HTTP {_sc}", hint=_hint, prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)
    except (httpx.InvalidURL, httpx.RequestError) as e:
        # InvalidURL 不经 RequestError 继承链, 合并捕获后按类型区分错误码与提示;
        # 专捕 InvalidURL 避免其落入 except Exception 打印全量堆栈造成日志噪声 — 小欧 2026-07-17
        # 三堂会审: SSRF重定向拦截(带前缀)优先用 http_client_sdk.is_ssrf_blocked_error 统一识别; 其余走原逻辑 — 小欧 2026-08-12
        _ssrf_info = is_ssrf_blocked_error(e)
        if _ssrf_info:
            duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
            logger.warning(f"[fetchpage] URL安全拦截(SSRF防护): {e}")
            llm_data = _build_fetch_webpage_llm_data(
                "error", duration_ms, url, extract_format,
                err_code=_ssrf_info["err_code"],
                detail=_ssrf_info["detail"],
                hint=_ssrf_info["hint"],
                prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
            return build_error(data={}, llm_data=llm_data)
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        _is_invalid_url = isinstance(e, httpx.InvalidURL)
        llm_data = _build_fetch_webpage_llm_data(
            "error", duration_ms, url, extract_format,
            err_code=ERR_INVALID_URL if _is_invalid_url else ERR_NETWORK_REQUEST_ERROR,
            detail=f"{type(e).__name__}: {str(e) or repr(e)}",
            hint="请检查URL格式是否正确" if _is_invalid_url else "请检查URL和网络连接",
            prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)
    except Exception as e:
        logger.error(f"[fetchpage] 未知错误: {type(e).__name__}: {e}\n{traceback.format_exc()}")
        duration_ms = int((_time_mod.perf_counter() - t0) * 1000)
        llm_data = _build_fetch_webpage_llm_data("error", duration_ms, url, extract_format, err_code=ERR_NET_UNKNOWN, detail=f"{type(e).__name__}: {str(e) or repr(e)}", hint="请检查URL和网络连接", prompt=prompt, js_render=js_render, timeout=timeout, proxy=proxy)
        return build_error(data={}, llm_data=llm_data)
