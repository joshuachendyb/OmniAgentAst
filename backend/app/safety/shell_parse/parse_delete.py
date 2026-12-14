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
- M1 PS平铺(动词+严格操作数+-Recurse/-Force+-Path/-LiteralPath单值) / M2 CMD平铺(动词+已知开关集) /
  M3 bash平铺(rm/rmdir/unlink/shred+已知短簇与--, shred仅无选项形态): 全 token 可归类才出, 任一不定整条放过;
- M4 robocopy规范形(双操作数在开关前连取且/MIR|/PURGE时取目标端) / M5 find的GNU规范形(仅bash型, 引导选项后谓词前根路径, 无根缺省'.');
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
from typing import Dict, List

from app.safety.shell_parse import lexer
from app.safety.shell_parse.action import DELETE_KIND, PathAction
from app.safety.shell_parse.verb_table import BASH, CMD, PS

# ── 删套 · 三型动词表(单一真源) ─────────────────────────────────────────
# 北京老陈定案(2026-12-14): 就解析这些动词, 务必百分之百正确; 留下的代码不能有一点含糊和错误 —— 宁可不能解析, 也不能解析错误(归类不定的整条放过)。严格式 verb 集由本表派生。 — 小欧-2026-12-14
DELETE_VERBS_PS = ("Remove-Item", "Remove-ItemProperty", "ri", "rp", "rm", "del", "erase", "rd", "rmdir")
DELETE_VERBS_CMD = ("del", "erase", "rd", "rmdir")
DELETE_VERBS_BASH = ("rm", "rmdir", "unlink", "shred")
DELETE_VERBS_BY_SHELL: Dict[str, tuple] = {PS: DELETE_VERBS_PS, CMD: DELETE_VERBS_CMD, BASH: DELETE_VERBS_BASH}
_PS_FLAT_VERBS = {v.lower() for v in DELETE_VERBS_PS}
_CMD_FLAT_VERBS = {v.lower() for v in DELETE_VERBS_CMD}
_BASH_FLAT_VERBS = {v.lower() for v in DELETE_VERBS_BASH}

# 特例正则路由 _DELETE_SPECIAL_RE/_has_delete_special 已删(北京老陈令删繁: 直调 _special_delete_paths 严格提取, 不做正则预筛) — 小欧-2026-12-14

# 块下钻递归深度上限: 超限视为解析不了, 整条放行(北京老陈确定性原则: 搞不清楚就放过, 不猜不崩) — 小欧-2026-12-14
_MAX_BLOCK_DEPTH = 32

# 谓词正则表与 shell_has_* 已删(北京老陈令删繁: flags 只由严格式开关原文绑定, 不做命令级正则扫描) — 小欧-2026-12-14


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
        if verb not in _PS_FLAT_VERBS:
            return None
        i = 1
        seen_target = False  # -Path/-LiteralPath 重复指定运行时报错, 解析收双收即错 → 整条放过(见下收口) — 小欧-2026-12-14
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
                if i + 1 >= len(toks) or toks[i + 1].startswith("-") or seen_target:
                    return None  # 值缺失/值位是开关/目标参数重复指定: 归属不定整条放过 — 小欧-2026-12-14
                seen_target = True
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
        if verb not in _CMD_FLAT_VERBS:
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
        if verb not in _BASH_FLAT_VERBS:
            return None
        short = {"rm": set("rRfvdiI"), "rmdir": set("pv"), "unlink": set(), "shred": set()}[verb]  # shred 仅无选项形态(带 -n 等值选项整条放过)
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
    _special = _special_delete_paths(statement, shell, cwd)  # 直调严格提取(正则预筛已删, 提取器内部守卫定夺) — 小欧-2026-12-14
    if _special:
        return [PathAction(DELETE_KIND, path, {"recursive": False, "force": False}, origin="delete")
                for path in _special]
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


__all__ = ["parse_delete_action", "DELETE_VERBS_PS", "DELETE_VERBS_CMD",
           "DELETE_VERBS_BASH", "DELETE_VERBS_BY_SHELL"]
