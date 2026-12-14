# -*- coding: utf-8 -*-
"""shell_parse.parse_delete — 删动作解析(删套 · ps/cmd/bash 三型动词表, 含递归/强制开关) — 小欧 2026-10-18

编辑历史:
2026-10-18 - 小欧 - 新建: 删套 · ps/cmd/bash 三型动词表(含递归/强制开关)。
2026-10-18 - 小欧 - 动词表按「套×型」重排: 本文件即删套, 内含
  DELETE_VERBS_PS / DELETE_VERBS_CMD / DELETE_VERBS_BASH 三型; 并正则由 verb_table.build_verb_re 承担。
  递归/强制判据(shell_has_recursive_delete / SHELL_FORCE_DELETE_RES)随动作绑定为 flags。
2026-10-18 - 小欧 - 补删动词缺口: 补 bash unlink/shred 删动词; 补不可逆批量删特例 `find ... -delete`
  (原被判纯读) 与 `robocopy /MIR|/PURGE`(镜像删除, 原无 delete 动作)。
2026-10-18 - 小欧 - 剔除重定向目标(lexer.redirect_targets), 防 `> log.txt` 误落删线。
2026-10-18 - 小欧 - 递归/强制判据收紧: `-Recurse:$false` 不再误判递归; 补 bash `rm -r`(无 -f)递归判据;
  Force 必须是开关 `-Force`, 路径名里的 "Force" 不再误设。
2026-10-18 - 小欧 - DRY: 删私有 `_has_force`(与 `shell_has_force_delete` 函数体逐字重复),
  parse_delete_action 改用公开口 `shell_has_force_delete`(单一真源)。
2026-12-14 - 小欧 - 块内删除下钻: parse_delete_action 递归块内语句逐条解析(if/foreach 块整条时
  首词闸门恒空致块内删除漏检), 去重合并; 全量测试块内删除红项修复(北京老陈令)。
2026-12-14 - 小欧 - 删除特例路径直取: find -delete 取根路径、robocopy /MIR 取目标端, 原被抽取首词闸门拦空恒无动作(北京老陈令范围保证)。
2026-12-14 - 小欧 - 确定性原则成文并收紧特例提取(北京老陈令): 只提取能确定归属的动作与路径,
  似是而非或拿不定的构造一律跳过不猜(宁漏勿错); robocopy 仅双操作数确定时取目标端并跳过单个,
  find 只取谓词前的操作数根路径。
2026-12-14 - 小欧 - 头部补支持解析范围成文(北京老陈令): 承诺边界与不支持范围标注在下方, 无逻辑变更。
2026-12-14 - 小欧 - 按北京老陈确定性原则收口(定案重申: 只解析能够确定解析的, 搞不清楚的就放过; 宁可放过, 不能错误解析): 块下钻只下确定执行块(executable_block_inners), 跨语句 flags 并集合并废止(各语句原样保留, 精确重复才去重), 递归下钻深度封顶(超限放行不崩), 特例仅确定形态直取(robocopy 目标端独立确定、find 限 bash 型 GNU 语法且操作数边界确定)。
2026-12-14 - 小欧 - 严格模式重构(北京老陈令: 能100%解析正确的才解析, 其余全部放过): 废止形态扫描抽路径, 改参数归属解析五式(PS平铺/CMD平铺/bash平铺/robocopy规范形/find的GNU规范形, 块下钻只下确定执行块且内层同口径); token/语句任一不定(表达式、重定向、逗号粘连、未知参数、$残留)整条放过。
2026-12-14 - 小欧 - 按北京老陈令删繁就简: 删形态扫描主路径(全语句路径扫描+重定向剔除+闸门预筛), 只留五式直取(M1 PS平铺/M2 CMD平铺/M3 bash平铺/M4 robocopy规范形/M5 find的GNU规范形)与确定执行块下钻, 其余整条放过。

分层: 本文件只出 delete 动作, 不判权限。

支持解析范围(承诺边界 — 小欧-2026-12-14 北京老陈令成文):

北京老陈定案(2026-12-14): 只解析能够确定解析的, 搞不清楚的就放过; 宁可放过, 也不能错误解析和处理。
落法: 执行上下文不确定(赋值脚本块/函数定义体/注释内块)不下钻; 操作数位置或工具语义不确定(开关夹杂、跨壳同名异义工具)整条放行; 深度超限放行。各语句 flags 按原文绑定, 不跨语句猜测合并。
确定性原则: 只提取能确定归属的动作与路径; 似是而非、拿不定的构造(动态拼路径、表达式赋值、
相对位置不定的操作数、引号怪例)一律跳过不猜测, 防假路径误拦正常命令。

严格支持五式(入口 parse_shell_action 口径; 五式之外一律放过, 命中项内承诺路径与 flags 提取正确):
- P1 PS 平铺: 首词 Remove-Item/ri/rm/del/erase/rd/rmdir, 其后仅严格形态操作数、-Recurse/-Force 开关与
  -Path/-LiteralPath 单值参数(值即操作数); 其余任何 token(未知参数/表达式/逗号粘连/$残留)整条放过;
- P2 CMD 平铺: 首词 del/erase/rd/rmdir, 开关仅已知无值集(del: /f /s /q /p /a; rd: /s /q), 未知开关整条放过;
- P3 bash 平铺: 首词 rm/rmdir/unlink(shred 不在严格式内), 选项仅短簇已知集(rm: rRfvdiI; rmdir: pv; unlink: 无)
  与 -- 终止符, 长选项与未知选项整条放过;
- P4 robocopy 规范形: 操作数在首开关前连取两个且含 /MIR|/PURGE 时目标端(dst)为删, 源可否解析不影响;
- P5 find 的 GNU 规范形(仅 bash 型): -H/-L/-P 引导选项与 -D 参数对之后、首个谓词标记前的根路径,
  无根时缺省 '.'(cwd 已知时); PS/cmd 型 find 是另一工具, 不认;
- 块形态: PowerShell 大括号块中执行上下文确定的块(if/foreach/while/try/catch/finally/else/do/& 调用, 含嵌套,
  深度 ≤32)内的语句按同一五式递归解析; 赋值脚本块、函数定义体等执行不定的块不下钻(放行);
- 路径形态: 操作数 token 须严格形态——盘符绝对(引号内带空格、通配符原文)、严格相对多段、cwd 已知时单文件名;
  无 cwd 的相对操作数整条放过;
- 变量形态: 上游字面量代入已完成者可解析(残留 $ 整条放过; 同文本 $env: 赋值在先时 prepare 不展开、残留 $ 放过);
  同文本以 function/Set-Alias/New-Alias 覆盖删动词名的跨语句情形不承诺(单语句口径);
- 开关绑定: flags 只由本语句开关原文绑定(-Recurse:$false 字面形含 $ 整条放过), 不跨语句合并猜测。
  单独直调 parse_delete_action 不含变量代入与管道继承, 不在本承诺内。

不支持(不承诺提取正确):
- bash then/do 块、cmd (...) 块;
- 含重定向(>、<)、反引号、逗号粘连、未知参数/选项的语句(整条放过, 不做部分解析);
- 块内管道段(段首非删动词)及块内管道路径继承; 管道路径继承(白名单定例下读段放行, 继承不生效);
- Unix 绝对路径(/tmp/... 形态, 本机以盘符路径为准);
- 动态拼路径(字符串拼接、Join-Path、子表达式、运行时变量值);
- 动态执行(Invoke-Expression、EncodedCommand、网络拉取脚本);
- 极端引号怪例(反引号转义、单引号双写、here-string)导致的块边界误判。
静态解析对动态构造原理上不可完备, 本层为多层防线中的路径提取层。
"""
import re
from typing import Dict, List

from app.safety.shell_parse import lexer
from app.safety.shell_parse.action import DELETE_KIND, PathAction
from app.safety.shell_parse.verb_table import BASH, CMD, PS, build_verb_re

# ── 删套 · 三型动词表(单一真源) ─────────────────────────────────────────
DELETE_VERBS_PS = ("Remove-Item", "Remove-ItemProperty", "ri", "rp", "rm", "del", "erase", "rd", "rmdir")
DELETE_VERBS_CMD = ("del", "erase", "rd", "rmdir")
DELETE_VERBS_BASH = ("rm", "rmdir", "unlink", "shred")

DELETE_VERBS_BY_SHELL: Dict[str, tuple] = {PS: DELETE_VERBS_PS, CMD: DELETE_VERBS_CMD, BASH: DELETE_VERBS_BASH}
SHELL_DELETE_RE = build_verb_re(DELETE_VERBS_BY_SHELL)

# 删套特例: 无独立删动词但确实不可逆删除: 批量删/镜像删
#   2026-10-18 小欧: `find C:\\work -name *.tmp -delete` 原被判纯读;
#   `robocopy src dst /MIR` 镜像会删除目标多余文件, 原只出 write 无 delete。
_DELETE_SPECIAL_RE = re.compile(
    r"\bfind\b[^|;&]*?\s-delete\b|\brobocopy\b[^|;&]*?\s/(?:mir|purge)\b", re.IGNORECASE)

# 块下钻递归深度上限: 超限视为解析不了, 整条放行(北京老陈确定性原则: 搞不清楚就放过, 不猜不崩) — 小欧-2026-12-14
_MAX_BLOCK_DEPTH = 32

# 递归删除类(删目录树, 抹除不可逆): 工作区外递归硬拦的判据 — 小欧 2026-10-17
SHELL_RECURSIVE_DELETE_RES = (
    # PS: Remove-Item/rm/del + -Recurse + -Force; -Recurse:$false 不算递归
    re.compile(r"(?:Remove-Item|rm|del|ri|erase)\s+.*?-Recurse\b(?!:\$false\b).*\b-?Force\b", re.IGNORECASE),
    # PS: Remove-Item/rm + -Recurse(排除显式 -Recurse:$false)
    re.compile(r"(?:Remove-Item|rm|del|ri|erase)\s+(?:.*?-Recurse\b(?!:\$false\b))", re.IGNORECASE),
    # PS 字母flag: rm -rf(等价于 -Recurse -Force)
    re.compile(r"(?:Remove-Item|rm|ri|erase|del)\s+.*?-[rR][fF]\b", re.IGNORECASE),
    # PS 字母flag 分离形态: rm -r -f
    re.compile(r"(?:Remove-Item|rm|ri|erase|del)\s+.*?-[rR]\b.*?-[fF]\b", re.IGNORECASE),
    # bash: rm -r(递归删目录树, 无 -f 也算)
    re.compile(r"\brm\b.*?-[rR]\b", re.IGNORECASE),
    # CMD: del /s(递归删文件)
    re.compile(r"\bdel\b.*?/s\b", re.IGNORECASE),
    # CMD: rd /s(递归删目录)
    re.compile(r"\brd\b.*?/s\b", re.IGNORECASE),
    # CMD: rmdir /s(递归删目录)
    re.compile(r"\brmdir\b.*?/s\b", re.IGNORECASE),
    # bash: rm -rf /(递归删根路径)
    re.compile(r"\brm\b.*?-rf\s+/", re.IGNORECASE),
)

# 强制删除类(仅 Force, 非递归): 只供 shell_has_destructive_delete 使用, 不作递归判据
#   2026-10-18 小欧: Force 必须是开关(-Force), 否则路径名里的 "Force" 会误设标志。
SHELL_FORCE_DELETE_RES = (
    re.compile(r"(?:Remove-Item|rm|del|ri|erase)\s+.*?-Force\b", re.IGNORECASE),
    re.compile(r"\bdel\b.*?/f\b", re.IGNORECASE),
)

# 高危删除全集(递归 + 强制): shell_has_destructive_delete 的判据
SHELL_DESTRUCTIVE_DELETE_RES = SHELL_RECURSIVE_DELETE_RES + SHELL_FORCE_DELETE_RES


def shell_has_recursive_delete(command: str) -> bool:
    r"""这条命令是否含"递归删除"(删目录树) — 小欧 2026-10-17

    用途: 本模块把 recursive 随动作绑定, 最终喂入 delete_path_check.delete_permission,
          使"工作区外递归=硬拦"在 shell 通道生效。
    口径: 只认递归开关(Recurse / -rf / -r -f / del|rd|rmdir /s / rm -rf /);
          不含 Force 单开关(-Force/del /f 非递归, 应落普通确认, 不得误升为递归硬拦)。
    """
    return any(rx.search(command or "") for rx in SHELL_RECURSIVE_DELETE_RES)


def shell_has_destructive_delete(command: str) -> bool:
    r"""这条命令是不是高危删除(递归/强制/带开关) — 小欧 2026-10-16

    干什么用: 供 shell_path_check.check_shell_permission 做 fail-closed 处理:
              高危删除若解析不出任何删路径(如 `rm -rf /`, 路径提取只认 Windows 绝对路径),
              说明无从判权限, 一律硬拦 system。判据成立才拒, 不是"高危即拒"。
    口径    : 只认"删除动词 + 递归/强制/s 开关"组合; 普通 `rm C:\x` 不算(走普通删线)。
    """
    return any(rx.search(command or "") for rx in SHELL_DESTRUCTIVE_DELETE_RES)


def shell_has_force_delete(command: str) -> bool:
    """这条命令是否含强制删除开关(-Force / del /f) — 小欧 2026-10-18

    公开口: 供 parse_shell_action 管道继承的 delete 动作绑定 force 标志。
    """
    return any(rx.search(command or "") for rx in SHELL_FORCE_DELETE_RES)


def _has_delete_special(statement: str) -> bool:
    """语句是否命中不可逆删除特例(find -delete / robocopy /MIR) — 小欧 2026-10-18"""
    return bool(_DELETE_SPECIAL_RE.search(lexer.blank_quotes(statement)))


def _special_delete_paths(statement: str, shell: str, cwd) -> List[str]:
    """删除特例目标路径(确定性直取, 拿不定整条放行): robocopy 仅操作数在开关出现前连取两个时取目标端(dst,
    源可否解析不影响目标确定性); find 仅 bash 型 GNU 语法(-H/-L/-P 引导选项后、首个谓词标记前的根操作数,
    无根时缺省 '.'; PS/cmd 的 find 是另一工具不认), 其余一律空清单 — 小欧-2026-12-14 北京老陈确定性原则"""
    toks = lexer.tokenize(statement)
    if not toks:
        return []
    if any(c in statement for c in "`<>") or any(any(ch in t for ch in '$(){}|;&@"`,') for t in toks):
        return []  # 严格口径: 任一 token 不定整条放过(与平铺式同守卫) — 小欧-2026-12-14

    def _resolve(tok: str):
        p = lexer.to_absolute(tok, cwd)
        return p if p and lexer.pathish(p, cwd) else None

    def _cmd_name(tok: str) -> str:
        # 命令名按基名机械认(& 全路径调用下首词是全路径, 基名仍是确定性语法) — 小欧-2026-12-14
        name = tok.rsplit("\\", 1)[-1].rsplit("/", 1)[-1].lower()
        for ext in (".exe", ".cmd", ".bat"):
            if name.endswith(ext):
                return name[:-len(ext)]
        return name

    cmd = _cmd_name(toks[0])
    if cmd == "robocopy":
        ops = []
        for tok in toks[1:]:
            if tok.startswith(("/", "-")):
                break  # 开关出现在双操作数齐备前 = 位置不确定, 已收集不按序猜语义, 整条放行
            ops.append(tok)
            if len(ops) == 2:
                break  # src/dst 已确定即停, 后续文件规格不猜
        if len(ops) < 2:
            return []
        dst = _resolve(ops[1])
        return [dst] if dst else []
    if cmd == "find" and shell == BASH:
        idx = 1
        while idx < len(toks):
            tok = toks[idx]
            if tok in ("-H", "-L", "-P"):
                idx += 1  # GNU find 路径前全局选项(无参数, 位置确定)
                continue
            if tok == "-D":
                idx += 2  # -D debugopts 带独立参数, 整对跳过
                continue
            if tok.startswith("-D") and len(tok) > 2:
                idx += 1  # -Ddebugopts 附着形态
                continue
            break
        out = []
        saw_expr = False
        while idx < len(toks):
            tok = toks[idx]
            if tok.startswith(("-", "!", "(")) or tok.startswith("\\("):
                saw_expr = True  # 谓词起点(转义括号 \( 同): 操作数边界确定, 此后不取
                break
            resolved = _resolve(tok)
            if resolved is not None:
                out.append(resolved)
            idx += 1
        if not out and saw_expr:
            dot = _resolve(".")  # GNU find 无根操作数时缺省根为 '.'(确定语法, cwd 未知则放行)
            return [dot] if dot else []
        return out
    return []


def _flat_operands(statement: str, shell: str, cwd):
    """严格平铺式(M1 PS/M2 CMD/M3 bash): 全 token 可归类才返回 (路径清单, flags), 任一不定返回 None 整条放过 — 小欧-2026-12-14 北京老陈确定性原则(删形态扫描后唯一平铺口)"""
    if any(c in statement for c in "`<>"):
        return None
    toks = lexer.tokenize(statement)
    if not toks or any(any(ch in t for ch in '$(){}|;&@"`,') for t in toks):
        return None
    verb = toks[0].lower()
    if "\\" in toks[0] or "/" in toks[0]:
        return None

    def _operand(tok: str):
        p = lexer.to_absolute(tok, cwd)
        return p if p is not None and lexer.pathish(p, cwd) else None

    paths: List[str] = []
    flags = {"recursive": False, "force": False}
    if shell in ("ps7", "ps5"):
        if verb not in ("remove-item", "ri", "rm", "del", "erase", "rd", "rmdir"):
            return None
        i = 1
        while i < len(toks):
            tok, low = toks[i], toks[i].lower()
            if low == "-recurse":
                flags["recursive"] = True
                i += 1
                continue
            if low == "-force":
                flags["force"] = True
                i += 1
                continue
            if low in ("-path", "-literalpath"):
                if i + 1 >= len(toks):
                    return None
                p = _operand(toks[i + 1])
                if p is None:
                    return None
                paths.append(p)
                i += 2
                continue
            if tok.startswith("-"):
                return None
            p = _operand(tok)
            if p is None:
                return None
            paths.append(p)
            i += 1
    elif shell == "cmd":
        if verb not in ("del", "erase", "rd", "rmdir"):
            return None
        allowed = {"f", "s", "q", "p", "a"} if verb in ("del", "erase") else {"s", "q"}
        for tok in toks[1:]:
            if tok.startswith("/") and len(tok) > 1 and tok[1].isalpha():
                name = tok[1:].split(":")[0].lower()
                if name not in allowed:
                    return None
                if name == "s":
                    flags["recursive"] = True
                elif name == "f":
                    flags["force"] = True
                continue
            if tok.startswith(("-", "/")):
                return None
            p = _operand(tok)
            if p is None:
                return None
            paths.append(p)
    elif shell == "bash":
        if verb not in ("rm", "rmdir", "unlink"):
            return None
        short = {"rm": set("rRfvdiI"), "rmdir": set("pv"), "unlink": set()}[verb]
        end_opts = False
        for tok in toks[1:]:
            if not end_opts and tok == "--":
                end_opts = True
                continue
            if not end_opts and tok.startswith("-") and len(tok) > 1:
                if tok.startswith("--") or any(c not in short for c in tok[1:]):
                    return None
                if verb == "rm":
                    if "r" in tok or "R" in tok:
                        flags["recursive"] = True
                    if "f" in tok:
                        flags["force"] = True
                continue
            p = _operand(tok)
            if p is None:
                return None
            paths.append(p)
    else:
        return None
    return (paths, flags) if paths else None


def parse_delete_action(statement: str, shell: str, cwd, *, _depth: int = 0) -> List[PathAction]:
    """解析一条语句中的删动作, 返回 delete 动作清单 — 小欧 2026-10-18

    无删动词且无删除特例 → 空清单。递归/强制开关随每个 delete 动作绑定。
    支持与不支持的解析范围见模块头承诺边界 — 小欧-2026-12-14
    _depth 为块下钻递归深度(嵌套块套娃): 超过 _MAX_BLOCK_DEPTH 视为解析不了, 整条放行不崩不猜 — 小欧-2026-12-14 北京老陈确定性原则
    """
    if _depth > _MAX_BLOCK_DEPTH:
        return []
    # 严格平铺式(M1-M3)优先: 全 token 可归类才出动作; 删形态扫描(全语句路径扫描+重定向剔除+闸门预筛已删) — 小欧-2026-12-14 北京老陈令删繁就简
    flat = _flat_operands(statement, shell, cwd)
    if flat is not None:
        paths, flags = flat
        return [PathAction(DELETE_KIND, path, dict(flags), origin="delete") for path in paths]
    actions: List[PathAction] = []
    if _has_delete_special(statement):
        flags = {"recursive": shell_has_recursive_delete(statement),
                 "force": shell_has_force_delete(statement)}
        actions = [PathAction(DELETE_KIND, path, dict(flags), origin="delete")
                   for path in _special_delete_paths(statement, shell, cwd)]
        if actions:
            return actions
    # 2026-12-14 小欧: 块内下钻 — 只下块前上下文确定执行的块(lexer.executable_block_inners), 赋值脚本块/
    #   函数定义体/注释内块等执行不定的块不下钻; 动作按各语句原文 flags 保留, 仅路径+flags 精确重复去重,
    #   不跨语句合并 flags 猜测严重度(北京老陈确定性原则: 搞不清楚的就放过; 下游 _normalize 合并系存量口径)。
    seen = {(a.path.lower(), a.flags.get("recursive", False), a.flags.get("force", False)) for a in actions}
    for inner in lexer.executable_block_inners(statement):
        for sub in lexer.split_statements(inner):
            for act in parse_delete_action(sub, shell, cwd, _depth=_depth + 1):
                key = (act.path.lower(), act.flags.get("recursive", False), act.flags.get("force", False))
                if key not in seen:
                    seen.add(key)
                    actions.append(act)
    return actions


__all__ = ["parse_delete_action", "SHELL_DELETE_RE", "DELETE_VERBS_PS", "DELETE_VERBS_CMD",
           "DELETE_VERBS_BASH", "DELETE_VERBS_BY_SHELL",
           "SHELL_RECURSIVE_DELETE_RES", "SHELL_FORCE_DELETE_RES", "SHELL_DESTRUCTIVE_DELETE_RES",
           "shell_has_recursive_delete", "shell_has_destructive_delete", "shell_has_force_delete"]
