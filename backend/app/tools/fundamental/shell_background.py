# -*- coding: utf-8 -*-
# 2026-11-13 商量 - 新建: bash 后台执行模块。非阻塞 Popen + 输出重定向临时文件 +
#   主循环 run_coroutine_threadsafe 提交等待协程 + 完成通知唤醒(注入/续跑/降级落盘三分叉)
# 2026-11-13 商量 - 后台输出目录改走 get_output_dir()(= project_root/output, 与 download_file/
#   generate_chart 同一单源): 原 %TEMP%\omni_bg_shell 与工具层输出基准割裂, 统一归口
# 编辑历史:
# (初版)
# 2026-11-13 商量 - 根治: (1)产物路径单源化 bat_sidecar_path, cmd 启动脚本生成/清理共用,
#   消除 outfile[:-4]+".bat" vs output_file+".bat" 两处推导漂移致 .bat 永不被删; (2)结果清理改"先删产物
#   成功后 pop 注册表", 删除失败保留记录下轮重试, 杜绝 pop 后静默吞 OSError 变永久孤儿; (3)success_codes
#   贯通后台成功判定, 与前台语义一致; (4)完成通知按 完成/失败/超时终止 如实表述, 不再一律"已完成"误导;
#   (5)超时杀进程树 offload 线程池, 不再阻塞主事件循环; (6)保留时长改调用时读配置
# 2026-11-13 商量 - 复核·防卡死根治: (1)后台进程等待改走专用 WorkerPool(_BG_MAX 常驻线程), 与
#   tool-sync 共享池彻底隔离 —— 后台默认无超时, 原 run_in_executor(None) 会让卡死后台永久霸占工具线程池,
#   后台配到 32 时可耗尽全池使文件/网络/DB 工具全部饿死(系统级卡死); (2)等待统一"退出/超时/输出超限"三态,
#   输出文件超 tuning.shell_bg_max_output_mb 即杀进程, 防磁盘写满拖垮整机; (3)新增 kill_all_background 供
#   shutdown 调用, 正常关闭不再遗留孤儿进程; (4)等待 Future 被取消(主循环关闭/协程未跑)时兜底杀进程+还槽,
#   杜绝孤儿进程与信号量永久泄漏; (5)清理失败达上限后放弃记录, 防孙进程持句柄致注册表无限累积
# 2026-11-13 商量 - 10轮复核增量: (1)启动中途异常补杀已启动进程(原只还槽致孤儿); (2)新增
#   cleanup_orphan_artifacts 启动期清理上一世残留产物(重启后注册表为空, 惰性清理覆盖不到, 磁盘泄漏);
#   (3)启动失败不留空 .log 产物; (4)终态语义统一为 outcome 字段(completed/failed/timeout/oversize/killed),
#   原 timed_out 布尔信息量不足致查询无法区分超时/超限/失败; (5)补后台启动与结束 info 日志(成功路径此前无日志)
# 2026-11-21 小欧 三堂会审整改: 启动期孤儿清理改扫全集(_bg_output_dirs): 输出已按会话工作区落盘,
#   只扫当前分配口(启动期无会话快照→项目根/output)会漏掉各会话目录里的上一世 .log/.bat
# 2026-11-21 小欧 计时整改(规范 2.2 不设豁免): run_shell_background 与 _bg_error 的 duration_ms
#   原硬编码 0(真启动进程却报 0 毫秒), 改 t0/_dur 实测启动动作墙钟耗时; 同步订正注册表
#   outcome 初值注释(初值 running=未结束, 终态才写 completed/failed/timeout/oversize/killed) — 小欧-2026-11-21
# 2026-11-21 小欧 删除查询工具配套读口: 后台查询工具删除后, 只被它调用的 get_bg_info /
#   find_bg_by_output_file 无调用方, 一并删除(不留死代码); 注册表仍是后台状态的唯一真源, 仅供本模块内部使用
# 2026-11-21 小欧 完成通知整改: 前缀统一 [后台通知] 后台shell 执行完成/失败/超时已被强制终止/输出超限;
#   t_end_mono 改在"判定结束"瞬间记录(杀进程树耗时不再算进命令耗时, 修"限时1s/耗时4.3s"自相矛盾);
#   _await_process 返回 (rc, outcome, t_end), 输出上限取注册表启动值(通知阈值与强杀判据同源);
#   新增 _fmt_duration/_rc_text/_cmd_display/_start_params: 快命令不再恒显 0.0s、退出码带含义(单源
#   EXIT_CODE_MEANING, success_codes 命中不套失败含义)、负码写"退出码未知"、长命令截断留省略号、
#   启动返回 action.params 补 shell_type/cwd; 输出尾部声明截断、无输出写"(无输出)"、末行加核查提示;
#   kill_background_by_task 补锁内二次校验 outcome(防覆盖等待协程已写的真实终态) — 小欧-2026-11-21
# 2026-11-21 小欧 三堂会审补漏: 拆出 _build_notice_text(纯函数, 只拼文案不发路由) 与 persist_notice_text
#   (路由未注册/异常时把通知正文追加进输出文件, 不再只留一行日志); 超限通知补报实际已写大小;
#   被外部终止(任务取消/服务关闭/等待协程取消)在输出文件尾写终止说明, 不再完全无痕 — 小欧-2026-11-21
# 2026-11-27 - 小欧 - 阶段七: 后台进程改由宿主 submit 托管(主进程不再 CreateProcessW); 等待改
#   轮询 client.query(判据全信宿主 outcome), 终止改 client.terminate; 删本地 _wait_process/_kill_tree;
#   _BG_WAIT_POOL 降级为"取消兜底终止专用池"。
# 2026-11-27 - 小欧 - 补取消兜底健壮性: _on_wait_future_done 投递专用池失败(池已关, shutdown 尾段)时
#   退化为同步 terminate, 宁可短暂阻塞也不留孤儿。
# 2026-12-05 小欧 - 后台任务治理统一: 注册/终态/取消接入 TaskHub(_BG_REGISTRY 降为 adapter 内部);
#   删 kill_background_by_task(唯一调用方改 hub.cancel 按 owner 级联); 新增 session_id 入参;
#   因 tools 层禁 import app.services, Hub 经 set_task_hub 注入(与 set_main_loop/set_notify_router 同范式)。
# 2026-12-05 小欧 - 治理整改: 等待协程句柄作 Hub 台账 handle(可判活, 看护按真实退出收敛);
#   kind 专属事件字段由本层填入台账(Hub 不再按种类分支); 宿主查询失败按未终态任务数记丢失埋点;
#   关键日志带统一任务键。
# 2026-12-05 小欧 - 深度场景整改: terminate 失败时兜底置 killed 并归还物理槽 _BG_SEM,
#   防取消落地失败导致后续后台命令全被拒(Hub 侧僵尸机制持逻辑槽兜底在跑进程)。
# 2026-12-05 小欧 - 登记顺序整改: 台账登记提前到等待协程提交之前(零窗口),
#   提交成功后经 hub.set_handle 挂执行体句柄; 提交失败走 hub.finish(failed) 归还逻辑槽,
#   杜绝"执行体先完成 → finish 未知任务 → 登记后永久 running + 槽位泄漏"。
# 2026-12-06 16:09 小欧 - 完成通知格式 A+B+C+D 增强: 结果全貌(大小/行数)+头尾双段+错误行自动提取+明确read指令;
#   _read_output_summary 一次扫描拿开头/行数/关键行, 不塞全文; 解决单尾部漏报(错误在开头/中间)问题。
# 2026-12-06 16:33 小欧 - 整改: _read_output_tail/_read_output_summary 合并为 _read_output_notice 一次 open;
#   开头段只返回展示用前300字符(扫描仍用全文, 防8MB全文塞进通知的回归); 超8MB行数标"≥N 行"下界不冒充精确值;
#   关键行仅失败分支展示(避免成功命令"0 errors"类噪音); 开头被尾部覆盖时不重复展示。
# 2026-12-07 小欧 - 运行期采样: 登记时挂采样回调, 输出尾部限长采样 + 退出码;
#   只短暂持注册表锁拷贝句柄, 文件读取在锁外, 采样失败返回空不造假。
# 2026-12-07 小欧 - 结果入口对齐设计 6.3: 终态上报改 result{ref: 输出文件, summary: ""}, 取代扁平 result_ref
# 2026-12-07 小欧 - 缺口③: shell 启动返回的 shell_id/output_file 由错塞 llm_data.metrics 改为归 data
#   (定位指针, 与 delegate 的 delegate_id 同范式); metrics 只留统计, 结束"内部 id 当标签画"噪音。
# 2026-12-11 小欧 - 删除 tuning.concurrency.shell_max_background 旧键回退, 并发上限唯一真源 task_hub_kind_max.shell(禁 backward) — 小欧-2026-12-11
# 2026-12-11 小欧 - 三堂会审整改: _BG_MAX 导入期取值改 _load_bg_max() 健壮归一(null/非数字/小数/布尔回落5) — 小欧-2026-12-11
# 2026-12-12 小欧 - _load_bg_max 委托全局助手单源归一(含非有限/布尔防御), 本地拷贝删除, 导入期绝不抛错 — 小欧-2026-12-12
# 2026-12-13 小欧 - 事件字段改统一信封: event_fields 只保留开始事件(label+shell_id 进 payload), 状态/终态专属字段删改 Hub 统一构造(rc 经 event_extra 进 payload); 未用事件常量导入一并删除 — 小欧-2026-12-13
# 2026-12-13 小欧 - 全链路整改: 终态 finish 的 rc 改名 exit_code 与采样器同名单源(禁双名); _sample_shell_runtime 读文件 OSError 改返回 None(采样失败语义, Hub 保留上次快照不再被零值覆写) — 小欧-2026-12-13
# 2026-12-13 小欧 - 事件名与 kind 字面量收口至 task_constant 单源(原本地 _KIND_SHELL 字面量删除, 改导入常量, 注入路径不变)
# 2026-12-14 小欧 - 后台 shell 终态单口 build_shell_outcome: 五段摘要与 result 条目同源(ref/摘要/状态/详情/退出码含义/耗时/输出); 采样键 output_lines 正名 sampled_lines; label 改条目表; 取消收敛经 terminal_result 回填输出文件引用
# 2026-12-16 小欧 - 退出码含义一次判定: _summary_segments 段内带出 meaning 供 build_shell_outcome 复用(原同纯函数算两遍)
# 2026-12-17 小欧 - 采样条目补显示名(输出字节/输出行数 plain 改 field): 中文名由后端条目表单源组装, 前端浮层零映射只渲染(原前端硬编码标签违反两槽条目表守则) — 小欧-2026-12-17
# 2026-12-17 小欧 - BugFix(真bug, S4实测): 输出文件解码恒 utf-8 replace, cmd.exe 按 OEM 代码页(GBK)写
#   文件致中文全乱码(锟斤拷)且通知/采样/结果三路全坏; 新增 _decode_output_text 单点复用
#   decode_text_normalized(与前台 proc_io 管道同源), 采样 tail 与通知 head/tail 三读口统一归口
"""
S: shell_background — bash 工具后台执行支撑

职责(SRP): 只管"后台进程生命周期 + 完成后通知唤醒路由"; 通知判定逻辑在
_wait_and_notify, 续跑入口在编排层 resume_session_with_notice。
shell() 保持同步函数, 本模块异步部分经 run_coroutine_threadsafe 提交主事件循环执行。
"""
import asyncio
import functools
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from app.config import get_config
from app.logger import logger
from app.proc import client
from app.proc.workers import WorkerPool
from app.services.task.task_constant import (  # 2026-12-13 小欧 - 事件名与 kind 收口至 task_constant 单源
    EVENT_TASK_STARTED,
    SUMMARY_TEXT,
)
from app.services.task.task_constant import KIND_SHELL as _KIND_SHELL
from app.services.task.task_payload import field, plain
from app.tools.tool_constants import ERR_SHELL_EXCEPTION, EXIT_CODE_MEANING
from app.tools.tool_response import build_error, build_success
from app.utils.text_codec import decode_text_normalized

# ── 全局态 ──────────────────────────────────────────────
_BG_REGISTRY: Dict[str, dict] = {}   # {shell_id: {bg_task_id, output_file, task_id, command, shell_type, outcome, started_at, t0_mono, timeout, notice_id, sem_released}}
_BG_LOCK = threading.Lock()          # 注册表读写锁(工作线程注册 vs 主循环协程更新)
_BG_TASKS: set = set()               # Future 强引用集合, done 回调 discard 防GC(仿 agent_runner._background_tasks)

_MAIN_LOOP: Optional[asyncio.AbstractEventLoop] = None  # 启动时缓存(main.py 启动钩子调 set_main_loop)
_BG_NOTIFY_ROUTER = None  # 完成通知路由回调(services 层启动时注册, 避免 tools→services 越层)
# 任务治理口(services 层启动时注入, 避免 tools→services 越层) — 小欧-2026-12-05
_TASK_HUB = None
_TASK_RECORD = None

# 物理闸门上限仍在导入期冻结, Hub 逻辑配额可热更, 实际上限 = min(二者)。
# 2026-12-11 小欧 - 三堂会审整改: 导入期取值健壮化 — null/非数字/小数/布尔一律回落 5, 杜绝 int() 在导入期抛错拖垮整应用启动 — 小欧-2026-12-11
def _load_bg_max() -> int:
    # 2026-12-12 小欧 - 委托全局助手单源(含 .inf/bool/小数防御), 导入期绝不抛错
    from app.utils.coerce import coerce_nonneg_int

    raw = get_config().get("tuning.concurrency.task_hub_kind_max.shell", 5)
    return max(1, coerce_nonneg_int(raw, 5))


_BG_MAX = _load_bg_max()
_BG_SEM = threading.BoundedSemaphore(_BG_MAX)
_BG_SIDECAR_SUFFIX = ".bat"   # cmd 后台启动脚本后缀(与输出文件同目录同名)
# 取消兜底终止专用池: 容量=后台并发上限(需要终止的任务数天然不超过后台并发数)。
#   等待已改走宿主 query(事件循环外), 本池只承载"Future 被取消时 offload 的 terminate"。
_BG_WAIT_POOL = WorkerPool(_BG_MAX, "bg-shell-kill")
_BG_QUERY_INTERVAL = 2.0       # 轮询宿主 query 的间隔(原 _wait_process 的 2s 切片节奏, 只影响发现结束的快慢)
_BG_CLEANUP_MAX_ATTEMPTS = 5   # 产物删除连续失败上限, 超过则放弃记录防注册表无限增长
_NOTICE_TAIL_CHARS = 600       # 完成通知附带的输出尾部字符数(超则只给尾部并在正文声明截断) — 小欧-2026-11-21
_NOTICE_CMD_CHARS = 200        # 完成通知里的命令展示上限(超则加省略号) — 小欧-2026-11-21
# 2026-12-06 16:09 小欧 - 通知格式 A+B+C+D 增强: 结果全貌+头尾双段+错误行提取+明确read指令
_NOTICE_HEAD_CHARS = 300       # 输出开头片段字符数(参数错误/早期日志常在开头)
_NOTICE_KEYLINE_MAX = 5        # 关键行(ERROR/WARN等)最多提取条数
_NOTICE_KEYLINE_RE = re.compile(r"(?i)\b(error|fatal|exception|traceback|failed|warning)\b")
_NOTICE_SCAN_MAX_BYTES = 8 * 1024 * 1024   # 关键行扫描上限(防超大文件内存爆; 行数只统计已扫描部分)
_NOTICE_FOOTER = "[结合上下文,核查执行结果]"   # 通知末行: 提醒 LLM 结合上下文核对结果 — 小欧-2026-11-21
HD_Notice = "[后台通知]"                       # 后台完成通知正文前缀(唯一生产者在本模块) — 小欧-2026-11-21
# outcome → (Hub state, reason) 换算表; killed 走看护路径收敛, adapter 侧不 finish — 小欧-2026-12-05
_HUB_STATE = {"completed": ("completed", ""), "failed": ("failed", ""),
              "timeout": ("failed", "timeout"), "oversize": ("failed", "oversize"),
              "killed": ("cancelled", "killed")}


def _max_output_bytes() -> int:
    """单条后台命令输出文件大小上限(字节), 0=不限制; 调用时读配置。
    默认 512MB: 并发上限 5 时峰值 2.5GB, 守住"单条日志狂写不拖垮整机"红线。"""
    return max(0, int(get_config().get("tuning.shell_bg_max_output_mb", 512))) * 1024 * 1024


def bat_sidecar_path(output_file: str) -> str:
    """cmd 后台启动脚本路径。生成(execute_shell_command)与清理共用此单源, 杜绝两处推导漂移。"""
    return output_file + _BG_SIDECAR_SUFFIX


def _retain_seconds() -> int:
    """结果文件保留时长秒数(调用时读配置, 改配置无需重启)。"""
    return int(get_config().get("tuning.shell_bg_result_retain_hours", 24)) * 3600


def set_main_loop(loop: asyncio.AbstractEventLoop) -> None:
    """main.py 启动时缓存主事件循环引用(供工作线程 run_coroutine_threadsafe 提交)"""
    global _MAIN_LOOP
    _MAIN_LOOP = loop


def set_notify_router(router) -> None:
    """注册完成通知路由回调(services 层实现, main 启动时注入) — 商量 2026-11-13

    分层: tools 层只产生"后台完成"事实, 注入/续跑/落库属业务编排, 由 services 层处理;
    避免 tools→services 越层 import。回调签名:
      async router(*, shell_id, task_id, notice_id, text, output_file) -> None
    """
    global _BG_NOTIFY_ROUTER
    _BG_NOTIFY_ROUTER = router


def set_task_hub(hub_ref, record_cls, kind_shell: str = "shell") -> None:
    """注入任务治理口(services 层实现, main 启动时注入) — 小欧-2026-12-05

    分层: tools 层不得 import app.services(架构守护), 故与 set_notify_router 同范式注入;
    shell 只做"登记/终态/取消回调"的物理动作, 台账与看护归 Hub。
    """
    global _TASK_HUB, _TASK_RECORD, _KIND_SHELL
    _TASK_HUB, _TASK_RECORD, _KIND_SHELL = hub_ref, record_cls, kind_shell


def _new_shell_id() -> str:
    return f"bgsh_{uuid.uuid4().hex[:12]}"


def _bg_output_dir() -> str:
    # 2026-11-20 小欧: 后台输出目录改走 get_tool_dir("output")(会话默认目录优先,
    #   兜底项目根), 与 download_file/generate_chart 同一分配口
    from app.utils.path_utils import get_tool_dir
    d = get_tool_dir("output")
    os.makedirs(d, exist_ok=True)
    return d


def _bg_output_dirs() -> list[str]:
    """后台产物目录全集: 当前分配口 + 项目根下各会话工作区的 output/。

    输出已按会话工作区落盘, 启动期没有会话快照(get_tool_dir 回落项目根), 只扫当前分配口会漏掉
    各会话目录里的上一世产物; 会话工作区固定为 {项目根}/{时间戳-会话}/output, 故按目录布局枚举。
    2026-11-21 小欧 - 枚举改走 get_tool_dir_path(只算不建): 本函数唯一调用方是启动期孤儿产物清理,
      属只读扫盘; 原调 get_tool_dir 会在每次启动无快照时把空 output/ 建到用户项目根。
    """
    from app.utils.path_utils import get_tool_dir_path
    dirs = [str(get_tool_dir_path("output"))]
    root = get_config().get_project_root()
    dirs += [str(p) for p in Path(root).glob("*/output") if p.is_dir()]
    return list(dict.fromkeys(dirs))


def _label_entries(cmd_short: str, shell_type: str, cwd: Optional[str]) -> Dict[str, Any]:
    """开始事件与快照的展示名条目: 键名用 bash 工具原参数名供程序消费,
    name 中文显示名与顺序由后端组装, 前端零映射。后两键有值才下发。"""
    label: Dict[str, Any] = {"command": field("命令", cmd_short)}
    if shell_type:
        label["shell_type"] = field("类型", shell_type)
    if cwd:
        label["cwd"] = field("目录", cwd)
    return label


def _start_params(command: str, shell_type: str, cwd: Optional[str]) -> Dict[str, Any]:
    """异步启动的 action.params: 与前台同口径带 shell_type, cwd 非空才留痕 — 小欧-2026-11-21"""
    p: Dict[str, Any] = {"command": command, "background": True}
    if shell_type:
        p["shell_type"] = shell_type
    if cwd:
        p["cwd"] = cwd
    return p


def _bg_error(command: str, cmd_short: str, detail: str, hint: str,
              duration_ms: int = 0, shell_type: str = "",
              cwd: Optional[str] = None) -> Dict[str, Any]:
    """后台启动失败出口。duration_ms 由调用方按真实耗时传入(规范 2.2 禁硬编码) — 小欧-2026-11-21"""
    return build_error(data={}, llm_data={
        "summary": f"后台执行Shell命令{cmd_short}",
        "action": {"tool": "bash", "tool_zh": "执行",
                   "params": _start_params(command, shell_type, cwd)},
        "status": {"exec_code": "error", "message": "失败", "code": ERR_SHELL_EXCEPTION,
                   "detail": detail, "hint": hint},
        "duration_ms": duration_ms, "metrics": {}})


def run_shell_background(command: str, shell_type: str, cwd: Optional[str],
                          task_id: str, cmd_short: str,
                          argv_factory, timeout: Optional[int] = None,
                          success_codes: Optional[list[int]] = None,
                          session_id: Optional[str] = None) -> Dict[str, Any]:
    """启动后台命令并立即返回。argv_factory: 调用方注入的"纯装配"(返回 (argv, env)),
    Popen 与 Job 收编在宿主侧完成, 主进程不再 CreateProcessW — 小欧-2026-11-27
    返回 build_success 标准格式, data={shell_id, output_file}(定位指针; metrics 只放统计)。

    duration_ms 为"本次启动动作"的真实墙钟耗时(进程起完即返回, 不等于命令运行时长),
    按规范 2.2 由 t0 计时, 不得硬编码 0 — 小欧-2026-11-21
    """
    t0 = time.perf_counter()

    def _dur() -> int:
        return int((time.perf_counter() - t0) * 1000)

    if _MAIN_LOOP is None:
        return _bg_error(command, cmd_short,
                         "主事件循环未初始化, 后台执行不可用", "服务启动中, 请稍后重试",
                         _dur(), shell_type, cwd)
    # 新后台命令启动时顺带清理过期结果(与设置项说明一致, 也给上轮删除失败项重试机会)
    _schedule_result_cleanup()
    if not _BG_SEM.acquire(blocking=False):
        return _bg_error(command, cmd_short,
                         f"后台并发已达上限({_BG_MAX}), 请等待现有后台命令结束",
                         "属容量管理, 非命令本身错误", _dur(), shell_type, cwd)
    # 逻辑配额(可热更)先于物理闸门之后的进程创建: 先占槽再起进程, 避免先起后杀 — 小欧-2026-12-05
    hub_slot = False
    hub_registered = False
    if _TASK_HUB is not None:
        if not _TASK_HUB.acquire_slot(_KIND_SHELL):
            _BG_SEM.release()
            return _bg_error(command, cmd_short,
                             "后台命令数已达上限, 请稍后重试",
                             "属容量管理, 非命令本身错误", _dur(), shell_type, cwd)
        hub_slot = True
    shell_id = ""
    bg_task_id = ""
    try:
        shell_id = _new_shell_id()
        output_file = os.path.join(_bg_output_dir(), f"{shell_id}.log")
        # stdout/stderr 合流写文件(2>&1 语义); 进程写端只管追加, 结果文件按保留时长惰性清理
        with open(output_file, "ab"):
            pass
        built = argv_factory(command, cwd, output_file)
        if built is None:
            _BG_SEM.release()
            if hub_slot and _TASK_HUB is not None:
                _TASK_HUB.release_slot(_KIND_SHELL)
                hub_slot = False
            try:   # 启动失败不留空产物(无注册表记录 → 惰性清理覆盖不到)
                os.remove(output_file)
            except OSError:
                pass
            return _bg_error(command, cmd_short, "后台进程启动失败", "请检查命令与解释器",
                             _dur(), shell_type, cwd)
        argv, env = built
        # 一次算定: 同一值既作宿主强杀判据, 又作注册表里的通知阈值, 两处同源不漂移 — 小欧-2026-11-27
        max_bytes = _max_output_bytes()
        try:
            sub = client.submit(argv, cwd=cwd, env=env, mode="background",
                                timeout=timeout, output_file=output_file,
                                max_output_bytes=max_bytes)
        except client.HostError as e:
            _BG_SEM.release()
            if hub_slot and _TASK_HUB is not None:
                _TASK_HUB.release_slot(_KIND_SHELL)
                hub_slot = False
            try:
                os.remove(output_file)
            except OSError:
                pass
            return _bg_error(command, cmd_short, f"后台进程提交失败: {e}",
                             "宿主不可用, 请稍后重试", _dur(), shell_type, cwd)
        bg_task_id = sub["task_id"]
        with _BG_LOCK:
            _BG_REGISTRY[shell_id] = {
                "bg_task_id": bg_task_id, "output_file": output_file, "task_id": task_id,
                "shell_id": shell_id,
                "command": command, "shell_type": shell_type, "cwd": cwd or "",
                "started_at": time.time(), "t0_mono": time.monotonic(),
                "timeout": timeout,
                # 启动时定下输出上限, 等待/通知共用同一个值(通知里报的阈值必须与强杀判据一致)
                "max_output_bytes": max_bytes,
                "success_codes": success_codes or [],
                # 状态单一真源: outcome ∈ running(未结束)/completed/failed/timeout/oversize/killed。
                # 原另存一份 status(少 timeout/oversize 两词) 与 outcome 表达同一件事, 已删 — 小欧-2026-11-21
                "outcome": "running",
                "notice_id": f"{shell_id}_done",   # 通知追踪ID(仅日志留痕; 同 shell_id 通知只发一次由 _wait_and_notify 单次执行保证)
                "sem_released": False,
            }
        # 跨线程提交: shell() 在 _SHELL_EXECUTOR 工作线程执行, 线程内无事件循环,
        # asyncio.create_task 直接调用必炸 → run_coroutine_threadsafe 提交主循环。
        # 2026-12-05 小欧: 执行体句柄必须是 asyncio Future(有 .done()); 宿主 id 是字符串、
        #   无可判活句柄, 会让取消看护永远等满 finalize_timeout 并误标 killed/僵尸持槽。
        # 2026-12-05 小欧: 登记必须先于等待协程提交 —— 否则极快命令可能在登记前
        #   就 finish(未知任务), 随后登记出一条永久 running + 逻辑槽永不归还。先登记(handle=None),
        #   提交成功再 set_handle 挂句柄; 提交失败走 finish(failed) 归还逻辑槽。
        if _TASK_HUB is not None and _TASK_RECORD is not None:
            _task_key = f"{_KIND_SHELL}:{shell_id}"
            _rec = _TASK_RECORD(
                task_key=_task_key, kind=_KIND_SHELL,
                owner_task_id=task_id, session_id=session_id,
                label=_label_entries(cmd_short[:200], shell_type, cwd),
                deadline=(time.monotonic() + timeout) if timeout else None,
                handle=None)
            _rec.cancel = functools.partial(_cancel_shell, shell_id)
            # kind 专属事件字段由 adapter 填(Hub 零 if kind, 新 kind 零改动)
            _rec.event_fields = {
                # 开始事件内容只放 label 条目表进 payload(定位id已在外壳 task_id, 不再冗余双写 shell_id); 状态事件无内容=null
                EVENT_TASK_STARTED: {"label": _label_entries(cmd_short[:200], shell_type, cwd)},
            }
            _rec.sample = functools.partial(_sample_shell_runtime, shell_id)
            # 取消收敛不经过 finish: 回填已知终态事实(输出文件引用), 摘要留空不造假
            _rec.terminal_result = lambda: {"ref": field("输出文件", output_file)}
            if not _TASK_HUB.register(_rec, handle=None):
                with _BG_LOCK:
                    _info = _BG_REGISTRY.get(shell_id)
                    if _info is not None:
                        _info["outcome"] = "killed"   # 防后续兜底路径把已放弃的条目当 running
                    _BG_REGISTRY.pop(shell_id, None)
                _terminate_quiet(bg_task_id)
                _TASK_HUB.release_slot(_KIND_SHELL)
                hub_slot = False
                _BG_SEM.release()
                return _bg_error(command, cmd_short,
                                 "后台命令数已达上限, 请稍后重试",
                                 "属容量管理, 非命令本身错误", _dur(), shell_type, cwd)
            hub_registered = True
            hub_slot = False

        try:
            fut = asyncio.run_coroutine_threadsafe(_wait_and_notify(shell_id), _MAIN_LOOP)
        except Exception as _sub_e:
            with _BG_LOCK:
                _BG_REGISTRY.pop(shell_id, None)
            _terminate_quiet(bg_task_id)
            if _TASK_HUB is not None and hub_registered:
                # 台账已在管: 走终态归还逻辑槽(若期间已被取消收敛则 finish 返回 False, 槽位已还)
                _TASK_HUB.finish(_task_key, "failed", reason="error")
                hub_registered = False
            _BG_SEM.release()
            logger.error(f"[bg_shell] {shell_id} 等待协程提交失败(主循环不可用), 后台任务已终结: {_sub_e}")
            return _bg_error(command, cmd_short,
                             f"等待协程提交失败: {_sub_e}", "服务正在关闭, 请稍后重试",
                             _dur(), shell_type, cwd)

        # 提交成功才挂执行体句柄: 看护可判活; 若登记后已被取消/收敛, set_handle 不复活终态 — 小欧-2026-12-05
        if _TASK_HUB is not None and hub_registered:
            _TASK_HUB.set_handle(_task_key, fut)
        _BG_TASKS.add(fut)
        fut.add_done_callback(lambda f: _on_wait_future_done(shell_id, f))
        logger.info(f"[bg_shell] task_key=shell:{shell_id} 后台已启动 (task={task_id}, type={shell_type}, "
                    f"timeout={timeout}, out={output_file})")
        return build_success(
            # 后台启动无"结果本体": shell_id/output_file 是定位指针, 归 data(与 delegate 的
            # delegate_id 同范式); metrics 只放统计, 不放指针(原指针错塞 metrics 被前端当标签画)
            data={"shell_id": shell_id, "output_file": output_file},
            llm_data={
                "summary": f"后台执行Shell命令{cmd_short}",
                "action": {"tool": "bash", "tool_zh": "执行",
                           "params": _start_params(command, shell_type, cwd)},
                "status": {"exec_code": "success", "message": "成功",
                           "code": "", "detail": "",
                           "hint": "完成时会自动收到系统通知并自动继续处理, 不要轮询等待; "
                                   "期间可继续其他工作或直接结束回答"},
                "duration_ms": _dur()})
    except Exception as e:
        # 启动中途异常: 已提交到宿主的任务必须终止(否则成孤儿), 且信号量只还一次
        with _BG_LOCK:
            _info = _BG_REGISTRY.get(shell_id)
            if _info is not None:
                _info["sem_released"] = True
        if _TASK_HUB is not None and hub_registered:
            _TASK_HUB.finish(f"{_KIND_SHELL}:{shell_id}", "failed", reason="error")
            hub_registered = False
        elif _TASK_HUB is not None and hub_slot:
            _TASK_HUB.release_slot(_KIND_SHELL)
            hub_slot = False
        _BG_SEM.release()
        if bg_task_id:
            _terminate_quiet(bg_task_id)
        logger.error(f"[bg_shell] 后台启动异常: {e}", exc_info=True)
        return _bg_error(command, cmd_short, str(e), "后台启动异常", _dur(), shell_type, cwd)


def _release_slot(shell_id: str) -> None:
    """信号量只还一次(锁内标记, 防 wait/kill 竞争双释放 BoundedSemaphore) — 商量 2026-11-13"""
    with _BG_LOCK:
        info = _BG_REGISTRY.get(shell_id)
        if info is None or info.get("sem_released"):
            return
        info["sem_released"] = True
    _BG_SEM.release()


def _elapsed_s(info: dict) -> float:
    """命令运行时长(秒, 不取整): monotonic 起点/终点相减, 不受系统调时间影响; 展示交给 _fmt_duration。
    原实现用 time.time() 差值且 int 截断, 调时间会算出负值/错值 — 小欧-2026-11-21"""
    t0 = info.get("t0_mono")
    t_end = info.get("t_end_mono")
    if t0 is None or t_end is None:
        return 0.0
    return max(t_end - t0, 0.0)


def _fmt_duration(seconds: float) -> str:
    """耗时展示: <1s 两位小数(快命令不再恒显 0.0s), <60s 一位, ≥60s 分秒 — 小欧-2026-11-21"""
    if seconds < 1:
        return f"{seconds:.2f}s"
    if seconds < 60:
        return f"{seconds:.1f}s"
    return f"{int(seconds // 60)}m{int(seconds % 60)}s"


def _rc_text(rc: int, success: bool = False) -> str:
    """退出码展示: 已知码带含义(单源 EXIT_CODE_MEANING), 未收录只给数字, 负值=无有效退出码。
    success=True 表示 rc 已被 success_codes 判为成功: 此时不套失败含义, 否则"执行完成"里会出现"通用错误"。
    原实现直接写"退出码-1", LLM 会当成真实退出码 — 小欧-2026-11-21"""
    if rc is None or rc < 0:
        return "退出码未知"
    if success and rc != 0:
        return f"退出码{rc}(已按成功码判定)"
    meaning = EXIT_CODE_MEANING.get(rc)
    return f"退出码{rc}({meaning})" if meaning else f"退出码{rc}"


def _cmd_display(command: str, limit: int = _NOTICE_CMD_CHARS) -> str:
    """通知里的命令展示: 超长必须留省略号, 静默截断会让 LLM 对不上自己发的命令 — 小欧-2026-11-21"""
    return command if len(command) <= limit else command[:limit] + "…"


def _fmt_bytes(n: int) -> str:
    """字节数展示: <1KB 给 B, <1MB 给 KB, 其余给 MB。
    原按 //(1024*1024) 取整, 上限配成 512KB 时会显示"上限0MB" — 小欧-2026-11-21"""
    if n < 1024:
        return f"{n}B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f}KB"
    return f"{n / (1024 * 1024):.1f}MB"


def _mark_terminated(info: dict, reason: str) -> None:
    """被外部终止(任务取消/服务关闭/等待协程取消)时在输出文件尾部落一条终止说明。
    这类终止刻意不发完成通知(发了会唤醒续跑, 取消后复活), 但不落痕则事后完全查不到
    这条命令是怎么没的(输出文件停在半截, 注册表重启即丢) — 小欧-2026-11-21"""
    marker = (f"\n{HD_Notice} 后台shell 执行被终止({reason}, 退出码未知, "
              f"实际运行{_fmt_duration(_elapsed_s(info))})\n")
    try:
        with open(info["output_file"], "ab") as f:
            f.write(marker.encode("utf-8"))
    except OSError as e:
        logger.debug(f"[bg_shell] 终止标记写入失败(忽略) {info.get('output_file')}: {e}")


def _on_wait_future_done(shell_id: str, fut) -> None:
    """等待 Future 结束回调: 正常完成仅解除引用; 被取消(主循环关闭/协程未跑)则兜底杀进程+还槽,
    杜绝孤儿进程与 BoundedSemaphore 永久泄漏(协程没机会进 finally 的窗口)。"""
    _BG_TASKS.discard(fut)
    if not fut.cancelled():
        return
    info = _BG_REGISTRY.get(shell_id)
    if info is None or info.get("outcome") != "running":
        return
    bg_task_id = info.get("bg_task_id")
    try:
        # 回调跑在事件循环线程: 同步 terminate 会堵循环最多 RECV_SLACK, offload 到专用池
        _BG_WAIT_POOL.submit(functools.partial(_terminate_quiet, bg_task_id))
    except RuntimeError:
        # 池已关(shutdown 尾段): 宁可同步阻塞也不留孤儿
        _terminate_quiet(bg_task_id)
    with _BG_LOCK:
        if info.get("outcome") == "running":
            info["outcome"] = "killed"
            info["finished_at"] = time.time()
            info["t_end_mono"] = time.monotonic()
            info["duration_s"] = _elapsed_s(info)
    _mark_terminated(info, "等待协程被取消")
    _release_slot(shell_id)
    logger.warning(f"[bg_shell] 等待协程被取消, 已兜底杀进程并还槽: {shell_id}")


def _file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _terminate_quiet(bg_task_id) -> None:
    """同步按 task_id 终止宿主侧任务(≤ RECV_SLACK)。
    专供 offload 路径(取消兜底/提交失败/连带终止): 失败只留日志, 绝不再抛(清理路径)。
    bg_task_id 为空(注册表未写/任务未提交)是合法情况, 直接返回 — 小欧-2026-11-27
    """
    if not bg_task_id:
        return
    try:
        client.terminate(bg_task_id)
    except Exception as e:
        logger.warning(f"[bg_shell] 终止后台任务失败({bg_task_id}): {e}")


async def _await_process(info: dict):
    """轮询宿主 query, 归一为 (rc, outcome, t_end_mono)。
    判据全信宿主(超时/超限/终止都在宿主看护线程写定): 主进程再自行判一次只会重复杀进程,
    并把真实 rc 退化成 -1 — 小欧-2026-11-27
    outcome ∈ {completed, failed, timeout, oversize, killed}。
    """
    bg_task_id = info.get("bg_task_id")
    while True:
        try:
            st = await asyncio.to_thread(client.query, bg_task_id)
        except client.HostError as e:
            logger.warning(f"[bg_shell] 后台任务查询失败({bg_task_id}): {e}")
            # 宿主死亡: 其名下未 finalize 的后台任务数(hub_task_lost), 量化波及面 — 小欧-2026-12-05
            if _TASK_HUB is not None:
                with _BG_LOCK:
                    _lost = sum(1 for i in _BG_REGISTRY.values()
                                if i.get("outcome") == "running")
                try:
                    _TASK_HUB.record_metric("hub_task_lost", _lost)
                except Exception:
                    pass
            return -1, "failed", time.monotonic()
        if not st.get("running"):
            break
        await asyncio.sleep(_BG_QUERY_INTERVAL)
    rc = st.get("rc")
    host_outcome = st.get("outcome") or "exited"
    if host_outcome == "exited":
        success_codes = info.get("success_codes") or []
        outcome = "completed" if (rc == 0 or rc in success_codes) else "failed"
    else:
        outcome = "killed" if host_outcome == "terminated" else host_outcome
    return (rc if rc is not None else -1), outcome, time.monotonic()


def _tool_status(outcome: str, tail: str) -> str:
    """tool 三态: killed 归 warning; 成功退出但尾部命中真实错误行降为 warning; 其余失败归 error。"""
    if outcome == "killed":
        return "warning"
    if outcome == "completed":
        return "warning" if _NOTICE_KEYLINE_RE.search(tail) else "success"
    return "error"


def _summary_text(outcome: str, status: str) -> str:
    """结论段词表单源: reason 级超时/超限优先于三态。"""
    if outcome == "timeout":
        return SUMMARY_TEXT["timeout"]
    if outcome == "oversize":
        return SUMMARY_TEXT["oversize"]
    if outcome == "killed":
        return SUMMARY_TEXT["cancelled"]
    if status == "success":
        return SUMMARY_TEXT["success"]
    if status == "warning":
        return SUMMARY_TEXT["warning"]
    return SUMMARY_TEXT["error"]


def _detail_text(info: dict, rc: int, outcome: str, status: str, keylines: list) -> str:
    """detail 来源: 与摘要同一次判定, 不另算; 成功不出该键。"""
    if outcome == "timeout":
        return f"命令执行超时({info.get('timeout')}秒)"
    if outcome == "oversize":
        return "输出达到上限被强制终止"
    if outcome == "killed":
        return "已被取消终止"
    if status == "success":
        return ""
    if keylines:
        return str(keylines[0][1])[:200]
    meaning = EXIT_CODE_MEANING.get(rc) if rc > 0 else None
    if meaning:
        return meaning
    return _rc_text(rc) if rc >= 0 else "执行异常"


def _exit_meaning(rc: int, outcome: str) -> str:
    """退出码含义(条件项单源): 非成功/超时/超限且有释义时给出, result 与通知同一次判定。"""
    if rc > 0 and rc in EXIT_CODE_MEANING and outcome not in ("completed", "timeout", "oversize"):
        return EXIT_CODE_MEANING[rc]
    return ""


def _summary_segments(info: dict, rc: int, outcome: str, facts: tuple) -> Dict[str, Any]:
    """五段摘要段集合(单一来源): 结论/退出码/耗时/输出/补充[]。

    result.summary 取 conclusion, 通知首行按同一集合拼接; status 随段带出供 detail 判定复用, 不另算。
    """
    _head, tail, _tail_truncated, line_count, scan_truncated, _keylines = facts
    status = _tool_status(outcome, tail)
    if line_count is None:
        output = "输出未知"
    else:
        output = (f"输出{_fmt_bytes(_file_size(info['output_file']))}/"
                  f"{'≥' if scan_truncated else ''}{line_count}行")
    extras: list = []
    meaning = _exit_meaning(rc, outcome)
    if meaning:
        extras.append(f"退出码含义:{meaning}")
    if outcome == "timeout":
        extras.append(f"限时{info.get('timeout')}s")
    elif outcome == "oversize":
        extras.append(f"输出上限{_fmt_bytes(info.get('max_output_bytes') or 0)}")
    return {
        "conclusion": _summary_text(outcome, status),
        "exit_code": "退出码未知" if rc is None or rc < 0 else f"退出码{rc}",
        "duration": _fmt_duration(info.get("duration_s") or 0.0),
        "output": output,
        "extras": extras,
        "status": status,
        "meaning": meaning,
    }


def build_shell_outcome(info: dict, rc: int, outcome: str) -> Dict[str, Any]:
    """终态单口: 只读 info 快照与输出文件一次, 返回 {state, reason, result, notice_text}。

    纯函数: 不改注册表/不发事件/不写盘, 便于单测。result 按存在矩阵产出,
    摘要与通知首行出自同一次 _summary_segments 判定; killed 实际不落事件(调用方跳过), 仅为全覆盖。
    """
    facts = _read_output_notice(info["output_file"])
    _head, _tail, _tail_truncated, _line_count, _scan, keylines = facts
    seg = _summary_segments(info, rc, outcome, facts)
    result: Dict[str, Any] = {
        "ref": field("输出文件", info["output_file"]),
        "summary": field("摘要", seg["conclusion"]),
        "status": plain(seg["status"]),
    }
    detail = _detail_text(info, rc, outcome, seg["status"], keylines)
    if detail:
        result["detail"] = field("详情", detail)
    meaning = seg["meaning"]
    if meaning:
        result["exit_meaning"] = field("退出码含义", meaning)
    result["duration"] = field("耗时", seg["duration"])
    if outcome != "killed":
        result["output"] = field("输出", seg["output"])
    state, reason = _HUB_STATE.get(outcome, ("failed", ""))
    return {"state": state, "reason": reason, "result": result,
            "notice_text": _build_notice_text(info, rc, outcome, facts, seg)}


def _build_notice_text(info: dict, rc: int, outcome: str, facts: tuple,
                       seg: Dict[str, Any]) -> str:
    """拼完成通知正文(纯函数: 只读注册表快照与已读输出事实, 不写状态不发路由, 便于单测)。

    首行五段摘要与 result 条目同源; shell_id/命令/工作目录/Shell 类型移出首行;
    删「结果全貌」行(信息已并入五段摘要)。
    """
    head_text, tail, truncated, _line_count, _scan, keylines = facts
    if outcome == "timeout":
        hint = "命令未在限定时间内完成, 已强制终止; 请检查是否需优化命令或调大 timeout"
    elif outcome == "oversize":
        hint = "输出文件过大, 已强制终止防磁盘写满; 请降低输出量或把输出重定向到文件"
    elif outcome == "completed":
        hint = ""
    else:
        # 等待环节自身异常时 rc=-1, 此时"退出码非成功"的解释不成立, 不能笼统说去尾部找原因
        hint = ("等待进程时异常, 未能取得退出码, 请检查输出文件判断命令是否已执行"
                if rc < 0 else "非成功退出, 详细原因见下方关键行与输出片段")
    parts = [seg["conclusion"], seg["exit_code"], seg["duration"], seg["output"], *seg["extras"]]
    head = f"{HD_Notice} 后台shell：" + "，".join(parts)
    head = head if len(head) <= 120 else head[:119] + "…"
    lines = [head, f"shell_id: {info.get('shell_id', '')} | 命令: {_cmd_display(info['command'])}"]
    if info.get("cwd"):
        lines.append(f"工作目录: {info['cwd']}")
    if info.get("shell_type"):
        lines.append(f"Shell类型: {info['shell_type']}")
    lines.append(f"输出文件: {info['output_file']}")
    lines.append("  如需完整输出, 用 read 工具读取此路径(建议按 offset/limit 分段)")
    if hint:
        lines.append(f"提示: {hint}")
    # 关键行: ERROR/WARN/FATAL 等, 失败根因常在此而非尾部; 成功命令不展示(避免"0 errors"类噪音) — 小欧 2026-12-06
    if keylines and outcome != "completed":
        lines.append(f"关键行(自动提取, 共{len(keylines)}条):")
        for lineno, content in keylines:
            lines.append(f"  [L{lineno}] {content}")
    written = _file_size(info["output_file"])
    # 头尾双段: 单尾部会漏掉"开头就失败"的场景; 开头被尾部完全覆盖时不重复展示 — 小欧 2026-12-06
    if head_text and head_text not in tail:
        lines.append(f"输出开头(前{_NOTICE_HEAD_CHARS}字符):")
        lines.append(head_text)
    lines.append(f"输出尾部(仅最后{_NOTICE_TAIL_CHARS}字符):" if truncated else "输出尾部:")
    lines.append(tail or "(无输出)")
    if truncated or written > (_NOTICE_HEAD_CHARS + _NOTICE_TAIL_CHARS):
        lines.append("[已省略中间内容, 全文见输出文件]")
    lines.append(_NOTICE_FOOTER)
    return "\n".join(lines)


def persist_notice_text(output_file: str, text: str) -> None:
    """通知投不出去时(无会话归属/inbox满/续跑失败/路由未注册/路由异常)把正文追加到输出文件尾部:
    否则 LLM 永远收不到"命令已结束"这条事实, 磁盘上只剩裸输出 — 小欧-2026-11-21"""
    try:
        with open(output_file, "ab") as f:
            f.write(("\n" + text + "\n").encode("utf-8"))
    except OSError as e:
        logger.warning(f"[bg_shell] 通知落盘失败 {output_file}: {e}")


async def _finish_and_notify(shell_id: str, info: dict, rc: int, outcome: str,
                             t_end_mono: float) -> None:
    """收尾: 落状态 + 路由完成通知(取消连带杀则跳过通知, 防取消后复活)。
    t_end_mono 由调用方在"判定结束"瞬间记录, 杀进程树耗时不计入命令耗时 — 小欧-2026-11-21"""
    with _BG_LOCK:
        killed = info.get("outcome") == "killed"
        if not killed:
            info["outcome"] = outcome
            info["returncode"] = rc
            info["finished_at"] = time.time()
            info["t_end_mono"] = t_end_mono
            info["duration_s"] = _elapsed_s(info)
    if killed:
        # 任务取消连带杀: 进程终结是取消动作的一部分, 不再发完成通知(否则会唤醒续跑, 取消后复活)
        logger.info(f"[bg_shell] task_key=shell:{shell_id} 已被任务取消连带杀, 跳过完成通知")
        return

    # 治理终态: killed 由 Hub 看护收敛, 其余在此换算落账; 输出只读一次, result 条目与通知五段共用 — 小欧-2026-12-14
    o = build_shell_outcome(info, rc, outcome)
    if _TASK_HUB is not None and o["state"] != "cancelled":
        _TASK_HUB.finish(f"{_KIND_SHELL}:{shell_id}", o["state"], reason=o["reason"],
                         result=o["result"])

    text = o["notice_text"]
    logger.info(f"[bg_shell] task_key=shell:{shell_id} 后台已结束 outcome={outcome} rc={rc} "
                f"耗时{_fmt_duration(info['duration_s'])}")
    if _BG_NOTIFY_ROUTER is None:
        logger.warning(f"[bg_shell] {shell_id} 通知路由未注册, 降级落盘: {info['output_file']}")
        persist_notice_text(info["output_file"], text)
        return
    try:
        await _BG_NOTIFY_ROUTER(
            shell_id=shell_id, task_id=info["task_id"], notice_id=info["notice_id"],
            text=text, output_file=info["output_file"])
    except Exception as e:
        logger.error(f"[bg_shell] 通知路由异常({shell_id}): {e}", exc_info=True)
        persist_notice_text(info["output_file"], text)


async def _wait_and_notify(shell_id: str) -> None:
    """等待后台进程退出并路由通知(主事件循环协程)。
    等待/杀进程树一律走专用 _BG_WAIT_POOL(与工具共享池隔离); 无论成败 finally 必还槽防泄漏。"""
    info = _BG_REGISTRY.get(shell_id)
    if not info:
        return
    try:
        try:
            rc, outcome, t_end = await _await_process(info)
        except Exception as e:
            logger.error(f"[bg_shell] 等待异常({shell_id}): {e}", exc_info=True)
            rc, outcome, t_end = -1, "failed", time.monotonic()
        await _finish_and_notify(shell_id, info, rc, outcome, t_end)
    finally:
        _release_slot(shell_id)
        _schedule_result_cleanup()


_SAMPLE_TAIL_BYTES = 4096
_SAMPLE_TAIL_CHARS = 600


def _sample_shell_runtime(shell_id: str) -> Optional[Dict[str, Any]]:
    """运行期采样: 输出大小/行数/尾部(限长) + 退出码(运行中为空)。

    只短暂持注册表锁拷贝句柄, 文件读取在锁外; 同步、不改状态;
    采样失败或条目缺失返回空, 前端不画输出区、不造假。
    尾部截断时行数只是采样段的行数(下界), 前端不显示精确行数。
    """
    try:
        with _BG_LOCK:
            info = _BG_REGISTRY.get(shell_id)
            if info is None:
                return None
            output_file = str(info.get("output_file") or "")
            rc = info.get("returncode")
        payload: Dict[str, Any] = {
            "output_bytes": field("输出字节", 0), "sampled_lines": field("输出行数", 0),
            "tail": field("尾部预览", ""),
            "truncated": plain(False),
            "exit_code": field("退出码", int(rc) if isinstance(rc, int) else None),
        }
        if not output_file:
            return payload
        try:
            size = os.path.getsize(output_file)
            with open(output_file, "rb") as fh:
                fh.seek(max(0, size - _SAMPLE_TAIL_BYTES))
                raw = fh.read(_SAMPLE_TAIL_BYTES)
            text = _decode_output_text(raw)
            payload["output_bytes"] = field("输出字节", size)
            payload["truncated"] = plain(size > _SAMPLE_TAIL_BYTES)
            payload["sampled_lines"] = field("输出行数", text.count("\n")
                                            + (1 if text and not text.endswith("\n") else 0))
            payload["tail"] = field("尾部预览", text[-_SAMPLE_TAIL_CHARS:])
        except OSError:
            # 读失败返回 None 走"无新采样"语义(Hub 保留上次快照), 不再以零值 payload 覆写真值 — 小欧-2026-12-13
            return None
        return payload
    except Exception:
        return None


def _decode_output_text(raw: bytes) -> str:
    """输出文件文本解码单点: 探测归一(UTF-8 优先/GBK 回退), 前台管道同源 — 小欧-2026-12-17

    cmd.exe 按 OEM 代码页(中文系统=GBK)写输出文件, 恒 utf-8 replace 解码必乱码(锟斤拷);
    复用 decode_text_normalized(前台 proc_io 同一单源), bash/ps7 UTF-8 照常, cmd GBK 自动归一。
    """
    try:
        return decode_text_normalized(raw)[0]
    except Exception:
        return raw.decode("utf-8", errors="replace")


def _read_output_notice(path: str) -> Tuple[str, str, bool, Optional[int], bool, list]:
    """一次 open 读齐通知所需信息: (开头, 尾部, 尾部是否截断, 行数, 扫描是否截断, 关键行) — 小欧 2026-12-06

    后台命令已结束、文件不再增长。原 _read_output_tail/_read_output_summary 各开一次文件,
    合为一次 open 减少重复 IO: 开头/行数/关键行走头部扫描, 尾部走末尾 seek。
    超 _NOTICE_SCAN_MAX_BYTES 时行数只统计前段, 文案标"≥N 行"不冒充精确值 — 小欧 2026-12-06
    """
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            raw_head = f.read(_NOTICE_SCAN_MAX_BYTES + 1)
            # 小文件 raw_head 已含全文, 直接复用不再二次读; 大文件才 seek 末尾取尾部 — 小欧 2026-12-06
            raw_tail = raw_head if size <= _NOTICE_TAIL_CHARS * 4 else None
            if raw_tail is None:
                f.seek(-_NOTICE_TAIL_CHARS * 4, os.SEEK_END)
                raw_tail = f.read()
    except OSError as e:
        logger.warning(f"[bg_shell] 读取输出失败 {path}: {e}")
        return "(输出文件读取失败)", "(输出文件读取失败)", False, None, False, []

    scan_truncated = len(raw_head) > _NOTICE_SCAN_MAX_BYTES
    head_full = _decode_output_text(raw_head[:_NOTICE_SCAN_MAX_BYTES])
    head_text = head_full[:_NOTICE_HEAD_CHARS]  # 只返回展示用前300字符, 扫描/行数仍用 head_full
    tail_text = _decode_output_text(raw_tail)
    tail = tail_text[-_NOTICE_TAIL_CHARS:]
    tail_truncated = len(tail_text) > _NOTICE_TAIL_CHARS

    lines = head_full.splitlines()
    keylines: list = []
    for idx, line in enumerate(lines, 1):
        if _NOTICE_KEYLINE_RE.search(line):
            keylines.append((idx, line.strip()[:_NOTICE_CMD_CHARS]))
            if len(keylines) >= _NOTICE_KEYLINE_MAX:
                break
    return head_text, tail, tail_truncated, len(lines), scan_truncated, keylines


def _terminate_and_mark(sid: str) -> None:
    """同步终止单个后台任务并落 killed 终态(原 kill_background_by_task 单人版, 逻辑原样)。
    阻塞 socket 往返, 只能在工作线程执行(由 _cancel_shell offload) — 小欧-2026-12-05
    """
    info = _BG_REGISTRY.get(sid)
    if not info or info.get("outcome") != "running":
        return
    _killed = False
    try:
        client.terminate(info.get("bg_task_id"))
        with _BG_LOCK:
            # 锁内二次校验: 锁外判定到加锁之间等待协程可能已写终态(completed/timeout),
            #   无条件覆盖成 killed 会抹掉真实终态与耗时, 与 kill_all_background 同口径
            _killed = info.get("outcome") == "running"
            if _killed:
                info["outcome"] = "killed"
                info["finished_at"] = time.time()
                info["t_end_mono"] = time.monotonic()
                info["duration_s"] = _elapsed_s(info)
    except Exception as e:
        # 2026-12-05 小欧: terminate 失败也必须归还物理槽 + 置 killed, 否则 _BG_SEM
        #   永久泄漏(后续后台命令全被拒)。进程可能仍在跑 → Hub 僵尸机制持 Hub 槽兜底。
        logger.warning(f"[bg_shell] 连带杀失败({sid}): {e}")
        with _BG_LOCK:
            if info.get("outcome") == "running":
                info["outcome"] = "killed"
                info["finished_at"] = time.time()
                info["t_end_mono"] = time.monotonic()
                info["duration_s"] = _elapsed_s(info)
                _killed = True
    if _killed:
        _mark_terminated(info, "任务取消")
        _release_slot(sid)
        logger.info(f"[bg_shell] task_key=shell:{sid} 任务取消连带杀后台进程")


async def _cancel_shell(sid: str) -> None:
    """Hub 取消回调(async): 阻塞 terminate 交线程池, 主循环不等待 socket。"""
    info = _BG_REGISTRY.get(sid)
    if not info or info.get("outcome") != "running":
        return
    await asyncio.to_thread(_terminate_and_mark, sid)


def kill_all_background(reason: str = "shutdown") -> int:
    """终态收口: 终止全部 running 后台任务并还槽。服务关闭时调用, 防孤儿进程跨重启存活。
    同步执行, 调用方须 offload: terminate 是逐任务 socket 往返(每任务 ≤ RECV_SLACK),
    在事件循环内直调会把关闭流程拖成 N×RECV_SLACK — 小欧-2026-11-27"""
    with _BG_LOCK:
        targets = [(sid, info) for sid, info in _BG_REGISTRY.items()
                   if info.get("outcome") == "running"]
    n = 0
    for sid, info in targets:
        try:
            client.terminate(info.get("bg_task_id"))
            with _BG_LOCK:
                _killed = info.get("outcome") == "running"
                if _killed:
                    info["outcome"] = "killed"
                    info["finished_at"] = time.time()
                    info["t_end_mono"] = time.monotonic()
                    info["duration_s"] = _elapsed_s(info)
            if _killed:
                _mark_terminated(info, reason)
                _release_slot(sid)
                n += 1
                logger.info(f"[bg_shell] task_key=shell:{sid} {reason} 终止后台进程")
        except Exception as e:
            logger.warning(f"[bg_shell] {reason} 终止失败({sid}): {e}")
    return n


def cleanup_orphan_artifacts(not_after: float) -> int:
    """启动期清理孤儿产物(服务重启收口)。返回删除文件数。

    背景: 结果文件惰性清理只走注册表, 服务重启后注册表为空 → 上一世的后台 .log/.bat
    永不被清理, 长期残留吃磁盘。此处一次性收口。
    安全: 只删 (a) 本模块命名空间 bgsh_* 前缀 (b) mtime 早于 not_after(启动时刻) 的文件;
    活跃进程仍在追加写的文件 mtime 会刷新, 不会被误删; 其他工具的产物一律不动。"""
    import glob
    n = 0
    for d in _bg_output_dirs():
        for pattern in (f"bgsh_*{_BG_SIDECAR_SUFFIX}", "bgsh_*.log"):
            for path in glob.glob(os.path.join(d, pattern)):
                try:
                    if os.path.getmtime(path) >= not_after:
                        continue
                    os.remove(path)
                    n += 1
                except OSError as e:
                    logger.warning(f"[bg_shell] 启动期孤儿产物删除失败 {path}: {e}")
    if n:
        logger.info(f"[bg_shell] 启动期清理孤儿结果产物 {n} 个(上一世后台命令残留)")
    return n


def _remove_artifacts(output_file: str) -> bool:
    """删除一次后台命令的全部磁盘产物(输出文件本体 + cmd 启动脚本)。
    全部成功(或已不存在)返回 True; 任一删除失败返回 False, 供调用方保留记录重试。"""
    ok = True
    for path in (output_file, bat_sidecar_path(output_file)):
        if not os.path.exists(path):
            continue
        try:
            os.remove(path)
        except FileNotFoundError:
            continue   # 并发清理已被移除, 视为成功
        except OSError as e:
            logger.warning(f"[bg_shell] 结果产物删除失败(保留记录下轮重试) {path}: {e}")
            ok = False
    return ok


def _schedule_result_cleanup() -> None:
    """结果产物延迟清理(默认24h)。KISS: 惰性清理——后台命令完成时顺带扫过期项, 不起定时器(YAGNI)。
    根治: 先删产物, 删净后才 pop 注册表; 删除失败保留记录, 下一轮清理再试, 避免 pop 后静默吞错成永久孤儿。"""
    now = time.time()
    retain = _retain_seconds()
    with _BG_LOCK:
        expired = [(sid, dict(i)) for sid, i in _BG_REGISTRY.items()
                   if i.get("outcome") not in ("running", None)
                   and now - i.get("finished_at", now) > retain]
    for sid, info in expired:
        if not _remove_artifacts(info["output_file"]):
            give_up = False
            with _BG_LOCK:
                cur = _BG_REGISTRY.get(sid)
                if cur is not None:
                    cur["cleanup_attempts"] = cur.get("cleanup_attempts", 0) + 1
                    give_up = cur["cleanup_attempts"] >= _BG_CLEANUP_MAX_ATTEMPTS
                    if give_up:
                        _BG_REGISTRY.pop(sid, None)
            if give_up:
                logger.warning(f"[bg_shell] 产物连续{_BG_CLEANUP_MAX_ATTEMPTS}次删除失败, "
                               f"放弃记录(文件疑被存活孙进程占用): {sid}")
            continue   # 产物未删净: 保留注册表项, 下轮重试(达上限则已放弃)
        with _BG_LOCK:
            _BG_REGISTRY.pop(sid, None)
