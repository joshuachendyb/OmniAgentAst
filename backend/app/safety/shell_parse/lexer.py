# -*- coding: utf-8 -*-
r"""shell_parse.lexer — shell 命令词法/预处理层(零权限判定) — 小欧 2026-10-18

编辑历史:
2026-10-18 - 小欧 - 新建: shell 命令词法/预处理层(换行归一 / $env 展开 / 引号涂空 / 语句拆分 /
  管道拆分 / 分词 / 路径归一)。文本级原子复用 shell_text_atoms 单一真源(shell_blank_out_quotes /
  shell_resolve_env_fragment), 不在本层重复实现(DRY)。
2026-10-18 - 小欧 - 二次迁移: 路径抽取原子整体自 shell_command_process 迁入本文件
  (shell_extract_abs_win_paths 及私有 _SHELL_ABS_WIN_PATH_RES); 引号涂空/环境变量展开仍复用 shell_text_atoms。

分层: 本文件只做词法, 识别"动作性质"与"抽路径"在 parse_* 各文件, 判定在 shell_path_check。
2026-10-18 - 小欧 - DRY: 新增 pathish / split_source_target(源/目标按文本顺序切分),
  供搬移套与复制套共用, 消除 parse_move 私有重复实现; 新增 redirect_targets(重定向目标剔除);
  _split_respect_quotes 非字符串入参安全返回 []。
2026-10-18 - 小欧 - 源/目标切分修正: 新增 refpath_like 识别"形似相对路径却未解析出"的词条。
  缺陷: pathish 要求 cwd 已知, 故 cwd 缺失时 `Copy-Item a.txt C:\Windows\b.txt` 的源 `a.txt`
  被整条跳过, 其后唯一解析出的绝对路径被当成源 —— 写系统目录的目标被降级成读, 漏拦。
  改法: split_source_target 在无 dest 开关时, 若未解析出的相对路径词条排在已解析路径之前,
  则判定源落空, 已解析的那些全属目标(返回 ([], paths)); 有 dest 开关的分支不受影响。
2026-10-18 - 小欧 - 词法增强: 换行作语句分隔(prepare 保 \n + _STMT_SEPS 补 \n); 盘符相对 `C:xxx`
  按盘根解析不再并入 cwd; 裸路径支持 `\\?\` 前缀、反斜杠/正斜杠 UNC、裸根 `C:\`、含逗号文件名;
  版本号/纯数字点串不再当相对路径。
2026-10-19 - 小欧 - 撤销 UNC 抽取(网络类不纳入覆盖, 维持 2026-10-14 口径):
  _SHELL_ABS_WIN_PATH_RES 删去反斜杠/正斜杠 UNC 两条正则, 裸路径只保留盘符路径(含 \\?\ 前缀);
  \\server\share 不再被抽为受控路径。注: shell_sandbox_tables.SHELL_OUTSIDE_TARGET_RE 的 UNC 分支
  属沙箱"越界写扫描"口径(判路径是否落在沙箱外), 与"权限覆盖"关注点不同, 未随本改。
2026-10-19 - 小欧 - 新增跨段变量表(build_var_map/substitute_vars): 本层逐段解析, 而
  `$base="E:\x"; if(Test-Path $base){ Remove-Item $base -Recurse -Force }` 里赋值与使用分属两段,
  使用段抽不出路径 → 整条判不出删动作, 被 shell_path_check 当缺库误杀。改为整条建表后逐段代入。
  只收纯字面量赋值, 表达式赋值不入表(算不出真值, 猜值会把删除指向错误目标)。
2026-10-20 - 小欧 - 重定向识别收口 _iter_file_redirects(单一扫描器): 排除 fd 复制
  (`2>&1`/`>&2`/`>&-`)与空设备(nul //dev/null / $null); 支持 `>&file`(bash 真文件)、
  `&>file`、`>|file`; has_file_redirect / redirect_targets 同源, 删/写两侧口径一致。
2026-10-28 - 小欧 - 误杀整改(北京老陈令「确定的才拦截, 搞不定的解析去掉, 不能错杀」):
  相对路径候选含 shell 元字符(> < |, Windows 路径保留字符)即非路径, 必是 grep/sed/awk
  正则模式串或解析污染。三处判据(_relative_tokens/pathish/refpath_like)对相对候选排除之,
  防拼 cwd 出假路径被 _malformed 误拦(实测 5 起 grep 交替正则全部误拦)。
  绝对路径(盘符开头)不排除 —— 真路径含污染(如 del "C:\Windows\a|b")保留交 _malformed 兜底硬拦。
2026-11-15 - 小欧 - 严格测试整改: build_var_map 值部正则遇引号即截断, `$v='Stop'+'-Process'`
  只捕到 'Stop' 且错值照填代回(动词被拆没, 漏拦自杀命令)。值部扩为字面量拼接链并折叠
  (_flatten_concat_literal): 拼接字面量仍是确定性字面量, 折叠后入表; 表达式赋值仍不入表。
2026-11-26 - 小欧 - 语句切分块感知(根治): _split_respect_quotes 跟踪 `{}` 块深度, 块内不切
  `;`/`&&`/`||`/换行/`|`; `${name}` 变量语法整段吞下, 不参与块计数。
  【病根】此前只跟踪引号不跟踪块, `foreach($p in @(1,2)){ "x"; $p.Kill() }` 被块内 `;`/换行切碎,
  foreach 头与 Kill 分属两段: 危险全杀的 foreach 信号丢失(漏拦), 显式列表则因 foreach 头留在
  上一段被误判无界(误拦)。块内属单一语句, 分隔符归块内, 外层不得切。
2026-12-04 - 小欧 - 路径抽取收口: 只抽取删除命令的路径, 其他命令(读/写/未知/脚本等)一律不解析
  直接放行。引号词条跨行与"含点即路径"的泛化是误杀根源, 改为严格形态判据:
  盘符绝对或严格相对多段, 不含引号/换行/空字符; 相对候选不得含 shell 元字符。
2026-12-12 - 小欧 - 白名单恢复确认: _PATH_VERBS 删除命令白名单与 is_path_command 闸门恢复至抽取层与段分派层(北京老陈定例, 只拦截白名单删除命令); 严格形态判据不变。
2026-12-14 - 小欧 - _PATH_VERBS 核查保留原白名单: remove-itemproperty/rp 属注册表属性删除, 按 2026-12-12 定例只入删识别不抽文件路径(交沙箱侧), 与删套动词表分工不同, 不补入(北京老陈令范围核实)。
2026-12-14 - 小欧 - 花括号扫描收口单源: 新增 _brace_events 块外花括号事件扫描口(引号/${} 跳过规则唯一实现), _split_respect_quotes 深度计数与 brace_block_inners 改共用该事件口, 删除 brace_block_inners 自带扫描循环(此前两份扫描器可静默漂移); 行为由 case 回归(嵌套块/变量花括号/引号内花括号/块内不切分)前后对照不变。
2026-12-14 - 小欧 - 按北京老陈确定性原则收口: 引号扫描补注释态(# 边界起始整行跳过, 注释内撇号/花括号不再污染块边界); 新增 executable_block_inners 只出块前上下文确定执行的块(控制头/try-catch-finally-else-do/& 调用), 赋值与定义等执行不定块不下钻; is_path_command 认子表达式开括号前缀。拿不准一律不产出(交上层放过), 不猜。
2026-12-14 - 小欧 - 三审P3-1收口: 壳识别线索注释订正(find 特例已删, shell 形参只作三型分派透传), 代码不变。
2026-12-20 - 小欧 - cmd/bash 单 & 语句分隔补齐: 新增 _STMT_SEPS_CMD_BASH 与 & 重定向守卫(2>&1/>&/&> 不切), split_statements 改 shell 必填三型分派(ps 不切保调用符), 调用方三处(parse_shell_action/parse_kill/parse_delete)同步传 shell。
"""
import os
import re
from typing import Dict, Iterator, List, Optional


#   2026-10-18 小欧: 文本原子已拆入 app.safety.shell_text_atoms(SRP);
#   本文件的依赖改**惰性**(调用期导入), 导入期 lexer 不触发该模块, 与沙箱宽表(shell_sandbox_tables
#   → parse_* → lexer)之间的潜在环彻底解除。原子仍是单一真源(零复制)。
def _blank_out(text: str) -> str:
    from app.safety.shell_text_atoms import shell_blank_out_quotes
    return shell_blank_out_quotes(text)


def _resolve_env(text: str) -> str:
    from app.safety.shell_text_atoms import shell_resolve_env_fragment
    return shell_resolve_env_fragment(text)

# 三壳标识(与 execute_shell_command 的 shell_type 取值一致)
PS7 = "ps7"
PS5 = "ps5"
CMD = "cmd"
BASH = "bash"
SHELLS = (PS7, PS5, CMD, BASH)

_DRIVE_ABS_RE = re.compile(r"^[a-zA-Z]:[\\/]")

# 2026-10-28 小欧 - 误杀整改(北京老陈令「确定的才拦截, 搞不定的解析去掉, 不能错杀」):
#   shell 元字符(> < |)是 Windows 路径保留字符, 合法路径永不含 —— 含任一即非路径,
#   必是 grep/sed/awk 正则模式串或切词粘连的解析污染, 不得当相对路径候选(否则拼 cwd 出假路径,
#   被 shell_path_check._malformed 硬拦, 实测 5 起 grep 交替模式全部误拦)。
#   注: 仅用于「相对路径候选」判据; 绝对路径(盘符开头)不在此排除 —— 真路径含污染(如
#   带引号的系统目录删除)须保留交 _malformed 兜底硬拦(安全侧, 不可因改而漏拦)。
_PATH_UNLIKELY_CHARS = (">", "<", "|")

# 壳识别线索(动词识别取三壳并集, 识别偏差不影响取全)
#   2026-10-18 小欧 订正: 原注释称"仅用于 flags 语义与 origin 标注"不实; origin 由各解析器硬编码
#     (delete/pipe/read/write), flags 取自各自的开关判据, 二者均不读 shell; detect_shell 的返回值
#     仅作 parse_shell_action 的 shell 形参透传(各解析器据此选 ps/cmd/bash 三型 verb 集与开关集);
#     原删除特例 find 的跨壳工具语义判读已随特例删除(2026-12-14 减少功能), 不再有此消费。
_BASH_HINT_RE = re.compile(
    r"(?:^|[;&|]\s*)(?:rm|ls|cat|grep|chmod|chown|cp|mv|sed|awk|touch|mkdir|sudo|bash|sh)\b",
    re.IGNORECASE)
_CMD_HINT_RE = re.compile(
    r"%[a-zA-Z_][a-zA-Z0-9_]*%|\b(?:del|rd|rmdir|copy|move|ren|dir|findstr|where|type|attrib)\b"
    r"|\bfor\s+/f\b|/s\b|/q\b", re.IGNORECASE)

# 语句分隔 / 管道分隔 / 分词
#   2026-10-18 小欧: 补 "\n" 作语句分隔; 换行在 ps/cmd/bash 三壳都终结一条命令,
#   原 prepare 把 \n 压成空格, 使 `cd C:\safe\nrmdir C:\Windows\Temp` 合并成一条而漏判后者。
_STMT_SEPS = (";", "&&", "||", "\n")
# 2026-12-20 小欧 - cmd/bash 下单 & 亦为语句分隔(cmd 顺序执行 / bash 后台), 单列分隔符集;
#   "&&" 排在 "&" 之前保证优先匹配; ps 的 & 是调用运算符, 仍用 _STMT_SEPS。
_STMT_SEPS_CMD_BASH = (";", "&&", "||", "&", "\n")
_PIPE_SEP = "|"
_TOKEN_RE = re.compile(r'"[^"]*"|\'[^\']*\'|[^\s"\'<>|;&]+')


def detect_shell(command: str) -> str:
    """识别 shell 类型: ps7/ps5/cmd/bash — 小欧 2026-10-18

    缺省 ps7(与 execute_shell_command 默认一致)。bash 线索优先, 次 cmd, 否则 ps7。
    """
    text = command or ""
    if _BASH_HINT_RE.search(text):
        return BASH
    if _CMD_HINT_RE.search(text):
        return CMD
    return PS7


def prepare(command: str) -> str:
    """流水线 [1] 预处理: 换行归一 + $env 展开, 产出"抽取用文本" — 小欧 2026-10-18

    抽取用文本保留引号原样与真实路径; 判动作用引号涂空另在
    blank_quotes 内联(保偏移), 由各 parse_* 在动词识别时调用。
    2026-10-18 小欧: 换行归为语句边界(保留 \n), 不再压成空格(防两条命令合并漏判)。
    """
    normalized = (command or "").replace("\r\n", "\n")
    # 文本内先有 env 赋值($env:/${env:}/Set-Item Env:/任意大小写 与 CMD set)时按进程 env 展开会错径: 跳过展开, 残留由严格解析整条放过(北京老陈确定性原则) — 小欧-2026-12-14
    if re.search(r"(?i)\$env:[A-Za-z_]\w*\s*\+?=|\$\{env:[A-Za-z_]\w*\}\s*\+?=|\bSet-Item\b[^;|&\n]*\benv:|\bset\s+\"?[A-Za-z_]\w*=", normalized):
        return normalized
    return _resolve_env(normalized)


def blank_quotes(text: str) -> str:
    """引号内容涂成等长空格(判动作动词专用, 保偏移) — 小欧 2026-10-18"""
    return _blank_out(text or "")


def _is_comment_start(text: str, i: int) -> bool:
    """# 是否注释起点(行首或空白/分隔符后; 引号外由调用方保证): PS/bash 注释到行尾, 其内引号与花括号均不计数 — 小欧-2026-12-14 北京老陈确定性原则"""
    return text[i] == "#" and (i == 0 or text[i - 1] in " \t\r\n;{}()|&")


def _brace_events(text: str) -> Iterator[tuple]:
    """块外花括号事件唯一扫描口(引号内、注释内与 ${} 内不产事件) — 小欧-2026-12-14

    _split_respect_quotes 的深度计数与 brace_block_inners 共用本口产出的事件:
    引号/${}/注释跳过规则只此一份, 两处不再各写一份扫描器而静默漂移。
    """
    if not isinstance(text, str):
        return
    quote = None
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
            i += 1
            continue
        if _is_comment_start(text, i):
            j = text.find("\n", i)
            i = n if j == -1 else j + 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "$" and i + 1 < n and text[i + 1] == "{":
            j = text.find("}", i + 2)
            i = j + 1 if j != -1 else n
            continue
        if ch in ("{", "}"):
            yield i, ch
        i += 1


def _split_respect_quotes(text: str, seps) -> List[str]:
    """按给定分隔符在"引号外 + 块外"切分文本(引号内/大括号块内的分隔符不算) — 小欧 2026-10-18

    手写扫描而非正则: 正则无法可靠区分引号内外; 涂空引号会连路径一起抹掉,
    故在此按位置切分(保留路径原文), 动词识别由各 parse_* 另对片段涂空。
    2026-10-18 小欧: 非字符串入参原抛 TypeError(len(None)), 改为安全返回 []。
    2026-11-26 小欧 - 块感知: 跟踪 `{}` 深度, 块内不切 `;`/`&&`/`||`/换行/`|`。
      块内属单一语句, 分隔符归块内, 外层不得切; `${name}` 变量语法整段吞下, 不参与块计数。
    """
    if not isinstance(text, str):
        return []
    # 深度只认 _brace_events 产出的块外花括号(引号/${} 口径单源) — 小欧-2026-12-14
    brace_at = dict(_brace_events(text))
    out: List[str] = []
    buf: List[str] = []
    i, n, quote, depth = 0, len(text), None, 0
    while i < n:
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if _is_comment_start(text, i):
            # 注释整段入 buf 保原文, 其内引号/分隔符/花括号不参与切分与深度(与 _brace_events 同口径) — 小欧-2026-12-14
            j = text.find("\n", i)
            if j == -1:
                buf.append(text[i:])
                break
            buf.append(text[i:j])
            i = j
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "$" and i + 1 < n and text[i + 1] == "{":
            # ${name} 变量语法: 整段吞下(变量名不含分隔符), 不参与块计数
            j = text.find("}", i + 2)
            if j == -1:
                buf.append(text[i:])
                break
            buf.append(text[i:j + 1])
            i = j + 1
            continue
        if ch == "{" and i in brace_at:
            depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch == "}" and i in brace_at:
            if depth > 0:
                depth -= 1
            buf.append(ch)
            i += 1
            continue
        matched = None
        if depth == 0:  # 只在块外切; 块内分隔符属内部语句
            for s in seps:
                if text.startswith(s, i):
                    matched = s
                    break
        if matched == "&":
            # 句柄复制(2>&1 / >&)与 &> 重定向中的 & 不是语句分隔 — 小欧-2026-12-20
            prev = next((c for c in reversed(buf) if not c.isspace()), "")
            nxt = text[i + 1] if i + 1 < n else ""
            if prev in (">", "<") or nxt == ">":
                matched = None
        if matched:
            out.append("".join(buf))
            buf = []
            i += len(matched)
            continue
        buf.append(ch)
        i += 1
    out.append("".join(buf))
    return [x.strip() for x in out if x.strip()]


def split_statements(text: str, shell: str) -> List[str]:
    """流水线 [2] 语句拆分: 按 ; && || 与引号外切分 — 小欧 2026-10-18

    shell 必填三型分派: cmd/bash 时单个 & 也作分隔(cmd 顺序 / bash 后台, 重定向内 & 除外);
      ps 的 & 是调用运算符不切。shell 取值见 SHELLS(detect_shell 产出); 旧可选缺省已删, 调用方必须传型 — 小欧 2026-12-20。
    """
    seps = _STMT_SEPS_CMD_BASH if shell in (CMD, BASH) else _STMT_SEPS
    return _split_respect_quotes(text, seps)


def split_pipeline(statement: str) -> List[str]:
    """把一条语句按单竖线拆成管道各段(引号外) — 小欧 2026-10-18"""
    return _split_respect_quotes(statement, (_PIPE_SEP,))


def brace_block_inners(text: str) -> List[str]:
    """顶层 {} 块内层文本清单(只认 _brace_events 块外事件, 与 _split_respect_quotes 共用同一扫描口) — 小欧-2026-12-14"""
    s = text if isinstance(text, str) else ""
    inners: List[str] = []
    depth = 0
    start = None
    for idx, ch in _brace_events(s):
        if ch == "{":
            if depth == 0:
                start = idx + 1
            depth += 1
        elif depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                inners.append(s[start:idx])
                start = None
    return inners


def _block_prefix_executes(text: str, brace_idx: int) -> bool:
    """块前上下文是否确定执行该块: 空前缀/控制头收尾括号/块续接符/try-catch-finally-else-do 词尾 — 小欧-2026-12-14 北京老陈确定性原则(赋值 '=值 {'、参数位、函数定义头等执行不定一律 False)"""
    prefix = text[:brace_idx].rstrip()
    if not prefix:
        return True
    if prefix[-1] in "){;&":
        return True
    return prefix.rsplit(None, 1)[-1].lower() in ("try", "catch", "finally", "else", "do")


def executable_block_inners(text: str) -> List[str]:
    """顶层块中确定会执行的内层文本清单(块前上下文确定才出, 拿不准不猜不下钻) — 小欧-2026-12-14 北京老陈确定性原则"""
    s = text if isinstance(text, str) else ""
    inners: List[str] = []
    depth = 0
    start = None
    start_ok = False
    for idx, ch in _brace_events(s):
        if ch == "{":
            if depth == 0:
                start = idx + 1
                start_ok = _block_prefix_executes(s, idx)
            depth += 1
        elif depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                if start_ok:
                    inners.append(s[start:idx])
                start = None
    return inners


def tokenize(statement: str) -> List[str]:
    """按空白/引号/元字符切词(去首尾引号) — 小欧 2026-10-18"""
    return [t.strip("\"'") for t in _TOKEN_RE.findall(statement or "")]


def to_absolute(path: str, cwd: Optional[str]) -> Optional[str]:
    """把路径归一为绝对路径; 无法绝对化(相对且无 cwd)返回 None — 小欧 2026-10-18

    盘符绝对路径(正/反斜杠)直接 normpath; ~ 走 expanduser; 相对需 cwd 基准。
    """
    if not path:
        return None
    p = _resolve_env(path)
    if _DRIVE_ABS_RE.match(p):
        return os.path.normpath(p)
    # 2026-10-18 小欧: 盘符相对路径 `C:xxx`(冒号后无分隔符)不是 cwd 相对; 原被
    #   os.path.join(cwd, "C:xxx") 并进 cwd, 造出 `C:\proj\Windows\...` 假路径而误判/漏判。
    #   按该盘根解析为 `C:\xxx`(该盘当前目录未知, 取盘根为稳妥上界)。
    if re.match(r"^[a-zA-Z]:(?![\\/])", p):
        return os.path.normpath(p[0] + ":\\" + p[2:])
    if p.startswith("~"):
        return os.path.expanduser(p)
    if cwd:
        return os.path.normpath(os.path.join(cwd, p))
    return None


def _relative_tokens(statement: str) -> List[str]:
    """相对路径候选词条: 非开关, 含分隔符(或含点但非纯数字版本号) — 小欧 2026-10-18

    2026-10-18 小欧: 版本号(3.11.4)/纯数字点串原被当相对路径, 造出 cwd 下假路径;
    改为要求含分隔符, 或含点但非 `[\\d.]+` 形态(如 file.txt 保留)。
    2026-10-28 小欧 - 误杀整改: 含 shell 元字符(> < |)的词条非路径(Windows 保留字符),
    必是模式串/解析污染, 不当相对路径候选 —— 原把 grep 交替正则当路径拼出假路径被误拦。
    绝对路径(盘符开头)不在此函数处理(由 shell_extract_abs_win_paths 抽取, 真路径含污染保留兜底)。
    """
    out: List[str] = []
    for tok in tokenize(statement):
        if not tok or tok[0] in "-/":
            continue
        if _DRIVE_ABS_RE.match(tok):
            continue  # 绝对路径交给 shell_extract_abs_win_paths, 本函数只做相对候选
        if any(ch in tok for ch in _PATH_UNLIKELY_CHARS):
            continue  # 含 ><| 非路径(模式串/污染), 排除防假路径误拦
        if "\\" in tok or "/" in tok:
            out.append(tok)
        elif "." in tok and not re.fullmatch(r"[\d.]+", tok):
            out.append(tok)
    return out


# 绝对路径抽取原子(单一真源) — 2026-10-18 小欧 [38] 13.2 自 shell_command_process 迁入
_SHELL_ABS_WIN_PATH_RES = [
    # 引号区先完整取出(三条): 只在**确实位于引号内**时才允许空格, 故用
    #   「非引号字符 + 引号内任意字符」的组合匹配, 避免把裸路径间的空格也当成路径的一部分
    #   (实测 `C:\a C:\b` 曾被吞成 'C:\a C:\b' 一个路径)。
    re.compile(r'"[a-zA-Z]:\\[^"]*"'),          # 双引号内反斜杠盘符路径
    re.compile(r'"[a-zA-Z]:/[^"]*"'),           # 双引号内正斜杠盘符路径(C:/ 同属越界写, 防逃逸)
    re.compile(r"'[a-zA-Z]:\\[^']*'"),          # 单引号内盘符路径
    # 裸盘符路径(引号外) — 2026-10-18 小欧: 允许空尾(裸根 `C:\`); 允许 `\\?\` 扩展长度前缀;
    #   逗号是 Windows 合法文件名字符, 不再排除。
    re.compile(r"(?:[\\][\\]\?[\\])?[a-zA-Z]:[\\/][^\s\"'<>|;)&]*"),
    # 2026-10-19 小欧 - 撤销 UNC 抽取(网络类不纳入覆盖, 维持 2026-10-14 口径): 反斜杠/正斜杠
    #   UNC 两条正则退场, \\server\share 不再被抽为受控路径; 裸路径只留盘符路径(含 \\?\ 前缀)。
]


def shell_extract_abs_win_paths(text: str) -> List[str]:
    r"""抽取命令中的全部绝对路径 — 小欧 2026-10-14

    引号区先完整取出(含首尾引号, 取出后剥掉), 裸路径**只在引号区之外**扫描:
    否则同一段引号路径会被裸正则再截断成 `E:\my`(实测误拦已授权目录 `E:\my proj`,
    且 failed_path 报错路径)。裸路径不得跨空白, 否则 `C:\a C:\b` 会被吞成一个路径。
    去重保序。2026-10-18 小欧: 裸路径支持多模式(盘符含 `\\?\` 前缀 / 反斜杠 UNC / 正斜杠 UNC)。
    2026-10-19 小欧: 撤销 UNC 抽取(网络类不纳入覆盖), 裸路径只留盘符路径。
    2026-11-15 小欧 - 误杀整改(实测 2026-11-13 bash 跑 Python here-string 脚本被硬拦):
      引号区正则 [^"]* 可跨行, 命令内嵌脚本时把多行代码片段吞成"路径"(含换行/管道符),
      被 _malformed 硬拦错杀整条命令。合法 Windows 路径永不含换行(系统保留字符 0x0A/0x0D),
      跨行片段必是解析污染 —— 含 \\r/\\n 的抽取结果一律剔除, 不交判定。
    """
    quoted: List[str] = [m.strip("\"'")
                        for rx in _SHELL_ABS_WIN_PATH_RES[:3] for m in rx.findall(text)]
    masked = _blank_out(text)
    bare: List[str] = []
    for rx in _SHELL_ABS_WIN_PATH_RES[3:]:
        bare.extend(rx.findall(masked))
    found: List[str] = []
    for p in quoted + bare:
        p = p.strip().rstrip("\\")
        if not p:
            continue
        # 2026-11-15 小欧: 跨行片段必是脚本文本污染非路径(合法路径无换行), 剔除防错杀
        if "\n" in p or "\r" in p:
            continue
        # 裸盘符根 `C:\` rstrip 后退化为 `C:`, 补回分隔符(避免与盘符相对 `C:xxx` 混淆)
        if re.fullmatch(r"[a-zA-Z]:", p):
            p += "\\"
        if p.lower() not in [x.lower() for x in found]:
            found.append(p)
    return found


#: 变量赋值形态: $var="字面量" / ${var}="字面量" / $var='字面量'。值只取纯字面量。
#:   值部必须容许反斜杠(Windows 路径全含 \) —— 用 (?:[^"\\]|\\.)* 逐字符吞,
#:   不能写 [^"\\]* 那类"排除反斜杠"的写法, 否则 E:\test_dir\x 永远匹配不上(实测踩过)。
#: 2026-11-15 小欧 严格测试整改: 值部补"字面量拼接链"('Stop'+'-Process') — 旧正则遇引号
#:   即截断, $v='Stop'+'-Process' 只捕到 'Stop' 且错值照填代回(动词被拆没, 漏拦自杀命令);
#:   拼接字面量仍是确定性字面量, 属"纯字面量"范畴, 折叠后入表。
_VAR_LITERAL = r"(?:\"(?:[^\"\\]|\\.)*\"|'[^']*')"
_VAR_ASSIGN_RE = re.compile(
    r"""\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))\s*=\s*"""
    r"""(""" + _VAR_LITERAL + r"(?:\s*\+\s*" + _VAR_LITERAL + r")*)")

_VAR_USE_RE = re.compile(r"\$\{([A-Za-z_]\w*)\}|\$([A-Za-z_]\w*)")


def _flatten_concat_literal(value: str) -> str:
    """'Stop'+'-Process' → Stop-Process(拼接字面量折叠; 单字面量原样去引号) — 小欧 2026-11-15"""
    parts = re.findall(r"\"((?:[^\"\\]|\\.)*)\"|'([^']*)'", value or "")
    return "".join(a or b for a, b in parts) if parts else (value or "")


def build_var_map(command: str) -> Dict[str, str]:
    """抽整条命令里的 $var="字面量" 赋值 — 小欧 2026-10-19

    本层逐段做, 变量赋值与使用分属两段时(如 `$base="E:\\x"; if(..){ Remove-Item $base }`),
    使用段看不到赋值, 路径抽不出 → 整条命令判不出删动作 → 落到 shell_path_check 的放行分支。
    先从整条命令建表、逐段代入, 即可还原这类形态。

    只收纯字面量: 带表达式的赋值(`$x=Get-ChildItem C:\\`)算不出真值, 不入表 ——
    宁可解析不出走放行, 也不猜一个值填进去(猜错会把删除指向错误目标)。
    """
    out: Dict[str, str] = {}
    for braced, bare, value in _VAR_ASSIGN_RE.findall(command or ""):
        out[braced or bare] = _flatten_concat_literal(value)
    return out


def substitute_vars(statement: str, varmap: Dict[str, str]) -> str:
    """把语句里的 $var / ${var} 替换为字面值; 表外变量原样保留(不猜)"""
    if not varmap:
        return statement
    return _VAR_USE_RE.sub(
        lambda m: varmap.get(m.group(1) or m.group(2), m.group(0)), statement)


# 删除命令白名单: 路径层只抽删除命令的路径 — 小欧 2026-12-04
# 读/写/重定向/未知命令一律不解析放行; 写文件由 write 工具自身权限检查负责。
_PATH_VERBS = frozenset({"rm", "del", "remove-item", "ri", "rmdir", "rd", "unlink", "erase", "shred"})

# 严格路径形态: 盘符绝对 / \\?\ 前缀 / 严格相对多段; 不含引号/换行/空字符 — 小欧 2026-12-04
_STRICT_ABS_RE = re.compile(r"^(?:\\\\\?\\)?[a-zA-Z]:[\\/]")
_STRICT_REL_RE = re.compile(r"^[\w.\-]+(?:[\\/][\w.\-]+)+$")
_PATH_BAD_CHARS = frozenset(';|&<>')


def _is_strict_path(tok: str) -> bool:
    """词条是否是严格形态的路径 — 小欧 2026-12-04
    绝对路径含 shell 元字符仍认(真路径含污染交 _malformed 兜底硬拦);
    仅剔除脚本文本特征(引号/换行/空字符)。相对路径须多段且不含 shell 元字符。
    """
    if not tok or "\n" in tok or "\r" in tok:
        return False
    if any(ch in tok for ch in '"\'\x00'):
        return False
    if _STRICT_ABS_RE.match(tok):
        return True
    if any(ch in tok for ch in _PATH_BAD_CHARS):
        return False
    return bool(_STRICT_REL_RE.match(tok))


def is_path_command(statement: str) -> bool:
    """语句首命令是否是需抽取路径的删除命令 — 小欧 2026-12-04
    单一真源: extract_paths 与 parse_shell_action 前置闸门共用。
    """
    tokens = tokenize(statement)
    if not tokens:
        return False
    head = tokens[0].strip("\"'")
    # 子表达式开括号是确定性执行形态((Remove-Item ...) / $(Remove-Item ...)): 机械剥前缀再判, 不猜其余形态 — 小欧-2026-12-14
    while head.startswith("(") or head.startswith("$("):
        head = head[1:] if head.startswith("(") else head[2:]
    return head.lower() in _PATH_VERBS


def extract_paths(statement: str, cwd: Optional[str]) -> List[str]:
    """抽语句内路径: 绝对路径(盘符)+ 相对路径(cwd 已知时补抽) — 小欧 2026-10-18

    绝对路径复用 shell_extract_abs_win_paths(引号区完整取出, 防截断);
    相对路径仅在 cwd 已知时按基准绝对化, 无 cwd 的相对路径不入清单(交沙箱预检)。
    2026-12-04 小欧 - 收口: 仅删除命令的路径参与抽取, 其余命令直接放行;
    两类抽取结果均须过 _is_strict_path 严格形态判据 —— 脚本文本跨行/泛化词条不得成路径。
    """
    if not is_path_command(statement):
        return []
    found: List[str] = []
    for tok in shell_extract_abs_win_paths(statement):
        if _is_strict_path(tok):
            found.append(tok)
    if cwd:
        lowered = {x.lower() for x in found}
        for tok in _relative_tokens(statement):
            absolute = to_absolute(tok, cwd)
            if not absolute or not _is_strict_path(absolute):
                continue  # 2026-12-04: 拼 cwd 后仍非严格形态 = 脚本文本污染, 剔除防误杀
            if absolute.lower() not in lowered:
                found.append(absolute)
                lowered.add(absolute.lower())
    return found


def pathish(token: str, cwd: Optional[str]) -> bool:
    """词条是否严格形态的路径 — 小欧 2026-10-18
    2026-10-28 小欧 - 误杀整改: 相对候选含 shell 元字符(> < |)非路径(模式串/污染),
    排除防假路径误拦; 绝对路径(盘符开头)保留 —— 真路径含污染须交 _malformed 兜底硬拦。
    2026-12-04 小欧 - 收紧: 去掉"含点即路径"泛化, 一律走 _is_strict_path;
    相对严格形态仅在 cwd 已知时认。
    """
    if not token or token[0] in "-/":
        return False
    if _is_strict_path(token):
        return True
    return bool(cwd) and bool(_STRICT_REL_RE.match(token))


_REFPATH_RE = re.compile(r'^[\w.\-]+(?:[\\/][\w.\-]+)*$')


def refpath_like(token: str) -> bool:
    """词条是否形似**相对路径/文件名**(无盘符, 但有扩展名或分隔符) — 小欧 2026-10-18

    pathish 对"相对路径"要求 cwd 已知, 故 cwd 缺失时 `a.txt` 这类源被整条跳过,
    导致其后唯一解析出的绝对路径被当成**源**(`Copy-Item a.txt C:\\Windows\\b.txt`
    → 目标被判成读 → 写系统目录漏拦)。本函数专用于识别"本应解析出源却因缺 cwd 落空"的词条。
    2026-10-28 小欧 - 误杀整改: 相对候选含 shell 元字符(> < |)非路径(模式串/污染), 排除。
    """
    if not token or token[0] in "-/":
        return False
    if _DRIVE_ABS_RE.match(token):
        return False
    if any(ch in token for ch in _PATH_UNLIKELY_CHARS):
        return False
    return bool(_REFPATH_RE.match(token)) and ("." in token or "\\" in token or "/" in token)


def split_source_target(statement: str, cwd: Optional[str],
                        dest_switches) -> "tuple[List[str], List[str]]":
    """搬移/复制类: 按文本顺序切出 (源清单, 目标清单) — 小欧 2026-10-18

    开关 dest_switches(如 -Destination/-NewName/-Dest)之后为全部目标; 否则首个路径为源、
    余为目标。复用本层 tokenize/to_absolute/pathish 单一真源(搬移与复制两套共用, 消重复)。

    2026-10-18 修复: 源为相对路径且 cwd 缺失时, 源解析不出被跳过, 原本会把其后唯一
    解析出的绝对路径当作**源**(目标被降级成读, 写系统目录漏拦)。故此处识别"形似相对路径
    却未解析出"的词条 —— 若它排在已解析路径之前, 则已解析的那些全是**目标**, 源置空。
    """
    tokens = tokenize(statement)
    paths = []
    for i, token in enumerate(tokens):
        if not pathish(token, cwd):
            continue
        absolute = to_absolute(token, cwd)
        if absolute:
            paths.append((i, absolute))
    if not paths:
        return [], []
    dest_idx = next((i for i, t in enumerate(tokens)
                     if t.lower() in dest_switches), None)
    if dest_idx is None:
        ref_idx = next((i for i, t in enumerate(tokens) if refpath_like(t)), None)
        if ref_idx is not None and ref_idx < paths[0][0]:
            return [], [p for _, p in paths]      # 源落空(相对且无 cwd) → 已解析的全属目标
        return [paths[0][1]], [p for _, p in paths[1:]]
    sources = [p for i, p in paths if i < dest_idx] or [p for _, p in paths]
    targets = [p for i, p in paths if i > dest_idx]
    return sources, targets


_REDIRECT_TOKEN_RE = re.compile(r'\s*("[^"]*"|\'[^\']*\'|[^\s"\'<>|;&]+)')
#: 空设备目标: 不落盘, 不是写目标 — 小欧 2026-10-20
_NULL_TARGETS = frozenset({"nul", "/dev/null", "$null"})


def _iter_file_redirects(statement: str) -> Iterator[str]:
    """逐条产出真实文件重定向的目标词条 — 小欧 2026-10-20

    引号内的 `>` 先涂空(保偏移)排除。`>` 后分支:
      - `&` 后整词为纯数字或 `-` → fd 复制(2>&1 / >&2 / >&-), 无文件;
      - `&` 后其它词 → bash `>&file`, 该词即文件目标(如 `>&1.txt` 是文件, 非 fd 复制);
      - `|` → bash noclobber `>|file`, 去掉 `|` 取目标;
      - 空设备(nul / /dev/null / $null) → 不落盘, 跳过。
    单一扫描器: has_file_redirect 与 redirect_targets 共用, 避免两套正则漂移。
    """
    mask = blank_quotes(statement)
    for m in re.finditer(r">>?", mask):
        rest = statement[m.end():]
        fd_copy = rest.startswith("&")
        if fd_copy:
            rest = rest[1:].lstrip()
        elif rest.startswith("|"):
            rest = rest[1:]
        m2 = _REDIRECT_TOKEN_RE.match(rest)
        if not m2:
            continue
        token = m2.group(1).strip("\"'")
        if fd_copy and (token.isdigit() or token == "-"):
            continue
        if token.lower() in _NULL_TARGETS:
            continue
        yield token


def has_file_redirect(statement: str) -> bool:
    """语句是否存在真实文件重定向(> / >>) — 小欧 2026-10-20"""
    return next(_iter_file_redirects(statement), None) is not None


def redirect_targets(statement: str, cwd: Optional[str]) -> List[str]:
    """抽重定向目标词条并归一为绝对路径 — 小欧 2026-10-18 / 2026-10-20

    用于把重定向目标从删除/搬移抽取里剔除(其性质是写, 不该落删线), 并供写套取目标。
    识别口径统一走 _iter_file_redirects(fd 复制/空设备已排除)。
    """
    out: List[str] = []
    for token in _iter_file_redirects(statement):
        absolute = to_absolute(token, cwd)
        if absolute and absolute.lower() not in [x.lower() for x in out]:
            out.append(absolute)
    return out


__all__ = [
    "PS7", "PS5", "CMD", "BASH", "SHELLS",
    "detect_shell", "prepare", "blank_quotes",
    "split_statements", "split_pipeline", "tokenize", "brace_block_inners", "executable_block_inners",
    "to_absolute", "extract_paths", "shell_extract_abs_win_paths", "is_path_command",
    "pathish", "refpath_like", "split_source_target", "redirect_targets",
    "has_file_redirect",
]
