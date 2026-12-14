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

分层: 本文件只出 delete 动作, 不判权限。

支持解析范围(承诺边界 — 小欧-2026-12-14 北京老陈令成文):

确定性原则: 只提取能确定归属的动作与路径; 似是而非、拿不定的构造(动态拼路径、表达式赋值、
相对位置不定的操作数、引号怪例)一律跳过不猜测, 防假路径误拦正常命令。

支持(入口 parse_shell_action 口径, 命中项内承诺删除动作与路径提取正确):
- 三型删动词表: PS Remove-Item 等 7 个入路径白名单(Remove-ItemProperty/rp 为注册表属性删除,
  只入删识别不抽文件路径, 按白名单定例交沙箱侧)、CMD del/erase/rd/rmdir、bash rm/rmdir/unlink/shred,
  外加 find -delete、robocopy /MIR|/PURGE 特例;
- 语句形态: 分号与换行、&& 与 || 平铺分隔(引号内与大括号块内不切), 块外管道分段
  (段首删动词正常提取);
- 块形态: 仅 PowerShell 大括号块(if/foreach/while/try/脚本块, 含嵌套)内的平铺语句,
  递归下钻逐条解析;
- 路径形态: 盘符绝对路径(含引号内带空格)、相对路径(有 cwd 时补全)、~ 与环境变量开头、
  盘符相对(C:xxx);
- 变量形态: 同一条命令文本内的字面赋值, 拆分前整条代入;
- 开关绑定: -Recurse/-Force(PS)、-r/-rf(bash)、/s(cmd) 随动作记录, 重定向目标剔除。
  单独直调 parse_delete_action 不含变量代入与管道继承, 不在本承诺内。

不支持(不承诺提取正确):
- bash then/do 块、cmd (...) 块;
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


def _special_delete_paths(statement: str, cwd) -> List[str]:
    """删除特例目标路径(确定性直取, 拿不定跳过): robocopy 仅双操作数皆可解析时取目标端(dst),
    find 只取谓词(-/!/( 开头)之前的根操作数 — 小欧-2026-12-14"""
    toks = lexer.tokenize(statement)
    if not toks:
        return []

    def _resolve(tok: str):
        p = lexer.to_absolute(tok, cwd)
        return p if p and lexer.pathish(p, cwd) else None

    if toks[0].lower() == "robocopy":
        ops = []
        for tok in toks[1:]:
            if tok.startswith(("/", "-")) or len(ops) == 2:
                break  # src/dst 已确定即停, 后续文件规格不猜
            resolved = _resolve(tok)
            if resolved is None:
                return []  # 操作数对不上确定位置, 整条跳过不猜
            ops.append(resolved)
        return ops[1:2]
    if toks[0].lower() == "find":
        out = []
        for tok in toks[1:]:
            if tok.startswith(("-", "!", "(")):
                break
            resolved = _resolve(tok)
            if resolved is not None:
                out.append(resolved)
        return out
    return []


def _brace_block_inners(text: str) -> List[str]:
    """顶层 {} 块内层文本清单(引号与 ${} 变量花括号不计数, 与 lexer 块感知同口径) — 小欧-2026-12-14"""
    s = text or ""
    inners: List[str] = []
    depth = 0
    start = None
    quote = None
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if quote:
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "$" and i + 1 < n and s[i + 1] == "{":
            j = s.find("}", i + 2)
            i = j + 1 if j != -1 else n
            continue
        if ch == "{":
            if depth == 0:
                start = i + 1
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                inners.append(s[start:i])
                start = None
        i += 1
    return inners


def parse_delete_action(statement: str, shell: str, cwd) -> List[PathAction]:
    """解析一条语句中的删动作, 返回 delete 动作清单 — 小欧 2026-10-18

    无删动词且无删除特例 → 空清单。递归/强制开关随每个 delete 动作绑定。
    支持与不支持的解析范围见模块头承诺边界 — 小欧-2026-12-14
    """
    intent = lexer.blank_quotes(statement)
    if not (SHELL_DELETE_RE.search(intent) or _has_delete_special(statement)):
        return []
    flags = {"recursive": shell_has_recursive_delete(statement),
             "force": shell_has_force_delete(statement)}
    # 2026-10-18 小欧: 重定向目标(`> log.txt`)是写动作, 不该落删线;
    #   从抽取结果中剔除, 交 _parse_segment 追加的写套动作判定。
    redirect = {p.lower() for p in lexer.redirect_targets(statement, cwd)}
    _paths = lexer.extract_paths(statement, cwd)
    if _has_delete_special(statement) and not _paths:
        # 2026-12-14 小欧: 特例首词非删动词被抽取闸门拦空, 目标路径按特例语义直取(北京老陈令范围保证) — 小欧-2026-12-14
        _paths = _special_delete_paths(statement, cwd)
    actions = [PathAction(DELETE_KIND, path, dict(flags), origin="delete")
               for path in _paths
               if path.lower() not in redirect]
    # 2026-12-14 小欧: 块内下钻 — if/foreach 块整条进来时首词非删动词, extract_paths 首词闸门恒空,
    #   块内删除须逐条递归解析才不漏检; 内层语句自带开关绑定。
    # 2026-12-14 小欧: 同路径合并改 flags 并集(任一为真即真), 原按路径去重只留先到者, 兄弟块
    #   (try/catch、if/else)后块的 -Force/-Recurse 被丢弃, 高危删除被降级为普通确认。 — 小欧-2026-12-14
    merged = {a.path.lower(): a for a in actions}
    for inner in _brace_block_inners(statement):
        for sub in lexer.split_statements(inner):
            for act in parse_delete_action(sub, shell, cwd):
                kept = merged.get(act.path.lower())
                if kept is None:
                    merged[act.path.lower()] = act
                    actions.append(act)
                    continue
                for fname, val in act.flags.items():
                    if val and not kept.flags.get(fname):
                        kept.flags[fname] = True
    return actions


__all__ = ["parse_delete_action", "SHELL_DELETE_RE", "DELETE_VERBS_PS", "DELETE_VERBS_CMD",
           "DELETE_VERBS_BASH", "DELETE_VERBS_BY_SHELL",
           "SHELL_RECURSIVE_DELETE_RES", "SHELL_FORCE_DELETE_RES", "SHELL_DESTRUCTIVE_DELETE_RES",
           "shell_has_recursive_delete", "shell_has_destructive_delete", "shell_has_force_delete"]
