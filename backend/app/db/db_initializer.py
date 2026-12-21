# -*- coding: utf-8 -*-
# 编辑历史:
# 2026-07-14 - 小欧 - 新增chat_task_steps独立步骤表(一行=一步)+idx_steps_message和idx_steps_session索引,支撑运行期逐步落库
# 2026-07-16 - 小欧 - chat_messages 增 thought TEXT 列, 持久化 thought 到主表
# 2026-07-16 - 小欧 - task_tracker迁移幂等修复(operations→task_operations)
#   [原来] 若operations表存在则ALTER RENAME operations→task_operations(不处理半残)
#   [问题] 库处于"旧operations + 已建空task_operations"半残态时, RENAME报"already another table with name task_operations", 后端启动失败
#   [根因] CREATE TABLE IF NOT EXISTS task_operations 与 RENAME 顺序/幂等不完整: 旧库首次启动先CREATE空task_operations, RENAME失败留残表, 再次启动RENAME撞名
#   [改法] 先查_has_ops与_has_task_ops; 两者并存则DROP空task_operations再RENAME; 幂等覆盖半残态
#   [原理] 半残态task_operations必为空表(IF NOT EXISTS创建后无INSERT), DROP安全不丢数据
#          正常旧库(仅operations)直接RENAME保留历史; 新库/已迁移库CREATE跳过
#          DROP+RENAME使迁移在任何状态都收敛到唯一task_operations, 幂等自愈
# 2026-07-18 - 小欧 - 所有时间列 TIMESTAMP→TEXT, 去 DEFAULT CURRENT_TIMESTAMP; _ensure_column title_updated_at TEXT; backup_expires_at TEXT
# 2026-08-08 - 小欧 - 全程统一本地时区: 时间列注释 `-- UTC ISO 8601` → `-- 本地ISO无Z` (13处)
# 2026-08-16 - 小欧 - S0 表结构先行(10.1.7-a,  2026-08-16 定案, 幂等 DDL):
#   chat_tasks 新建(B1, 含 context_link_mode/context_root_task_id 链列) chat_messages/chat_task_steps 补 task_id、
#   chat_messages 补 metadata、chat_sessions 补 metadata/model_override 五列(_ensure_column 只 ADD 缺列) token_usage 新建(B2)+五索引
#   chat_session_trust 新建(B3) 索引: idx_tasks_session/idx_steps_task/idx_msg_task/idx_msg_timestamp/idx_trust_session;
#   与 10.1.9 迁移章节对齐(现网老库幂等补建不丢数据)
# 2026-08-19 - 小欧 - v2.0核心数据模型重构(9.1→9.5→9.7): chat_message_steps→chat_task_steps全局改名
#   (message_id→ai_message_id)、删chat_messages.execution_steps列、删chat_session_title_history DDL、
#   删migrate_steps调用、reply_to_message_id→user_message_id ensure(改动7)、删metadata×2+冗余索引、#   chat_tasks加ai_message_id(改动9)、新建chat_user_message表(改动1)
# 2026-08-19 - 小欧 - 恢复 migrate_v2_chat_restructure 调用(必须在建 idx_steps_message 索引之前):
#   现网库处于 v2.0 中间态(chat_task_steps 旧结构空表重名), init_chat_db 在 executescript 建表后
#   CREATE INDEX idx_steps_message ON chat_task_steps(ai_message_id) 必报 no such column,
#   故将结构迁移前移到建索引之前执行, 幂等收敛到新结构后再建索引
# 2026-08-19 - 小欧 - 迁移调用位置修正: 从 executescript 后移到 _ensure_column 之后、建索引之前,
#   因 v2 迁移回灌 SET comprehension SELECT 依赖 _ensure_column 补的 client_os/timestamp 等列; 且
#   建 chat_task_steps(ai_message_id) 索引需迁移改名后的新列, 故必须晚于补列、早于索引(修正初版时序错误)
# 2026-08-20 - 小欧 - 11.1 token 四层同构: 新增 task_accumulated_tokens/session_accumulated_tokens 实时累计列(落库口径与 react_cycle 同源); 新增 _verify_acc_columns() 复核落库, 防 _ensure_column 隐性失败致隐性 OperationalError
# 2026-08-21 - 小欧 - 差异设计落地: chat_task_steps去重+唯一索引(idx_steps_unique); token_usage去重+唯一索引(idx_token_usage_task_call); 启动期空白AI行清扫(标败不删行); init_operations_db拆分——移除timers DDL+新增init_timers_db独立函数(新库TEXT时间列); 新库timers.db三列TEXT(老列不动, SQLite不支持ALTER COLUMN)
# 2026-08-22 - 小欧 - 2026-08-22 定: chat_sessions.sessionModel 结构化落地 + 旧 model_override 兼容迁移:
#   _ensure_column 补 sessionModel TEXT(会话级模型覆盖落库点); 旧列 model_override 兼容: 存在则 RENAME COLUMN 到 sessionModel(现代 SQLite),
#     回退路径先建 sessionModel 列再尝试 DROP 旧列(失败保留无害); 旧裸字符串数据缺 provider 不复制(免污染 JSON 解析);
#   修正初版回退缺陷(原 UPDATE 引用尚未创建的 sessionModel 列致初始化崩溃)
# 2026-08-22 - 小欧 - model结构化归一报告v1.25 6.2: 三表归一幂等迁移——chat_tasks(provider/model/display_name→
#   sessionModel JSON)、token_usage(model/provider→task_model JSON)、chat_user_message(model/provider→chat_model JSON),
#   老库 PRAGMA 查列后 ALTER 补列+旧行数据回灌(旧列废弃保留不删); idx_token_model 改 json_extract 表达式索引
# 2026-08-23 - 小欧 - 新增 _verify_model_ref_columns fail-loud 硬校验(迁移吞异常则三写路径
#   全线崩, 仿 _verify_acc_columns 先例); chat_tasks.sessionModel 新建 DDL 补 NOT NULL(insert_task 必填,
#   与 token_usage.task_model 约束对称)
# 2026-08-23 - 小欧 - 回归bug修复(token_usage.model NOT NULL): 原"旧列废弃保留不删"对 token_usage 不完整——
#   旧 model 列带 NOT NULL 约束, token_usage_insert 只写 task_model 不写 model → 新行 model=NULL 触发
#   NOT NULL constraint failed, 全部任务落库失败; 旧 idx_token_model 为 model 裸列索引(DDL:CREATE INDEX IF NOT EXISTS
#   因重名跳过未替换为 json_extract), DROP 列前须先删; 故迁移收尾: DROP 旧 idx_token_model → 建 json_extract 表达式索引
#   (与 DDL:245 对齐) → ALTER DROP COLUMN model/provider(已无代码引用, 干净归一并解除 NOT NULL 约束)
# 2026-08-23 - 小欧 - 锚B解除("chat_messages 写保留当空气"): chat_task_steps 外键退役——
#   新建 DDL 删 FOREIGN KEY(ai_message_id) REFERENCES chat_messages(id) ON DELETE CASCADE 行;
#   老库经幂等表重建迁移(查 sqlite_master DDL 含旧引用→建新表→复制→DROP子表→RENAME), 位于索引创建之前。
#   动因: foreign_keys=ON 下该外键是硬依赖(步骤落库要求 chat_messages 行存在/删行级联删步骤),
#   解除后 ai_message_id 为纯贯通键, chat_messages 对系统彻底无结构性约束; W7 启动清扫 UPDATE 加 TODO 删除注释
# 2026-08-23 - 小欧 - 落盘文件A/B 实施(文档落码): chat_tasks 加 files_dir 列
#   (TEXT DEFAULT '', _ensure_column 幂等)——任务级文件A/B 目录引用 $dir=files/{session_id}/{task_id}/,
#   排查定位锚: 任务→files_dir→文件A 按 step/tool_no/retry_no 三键组定位→顺链文件B; orchestrator 同事务写入
# 2026-08-24 - 小欧 - 目录前导(仅注释更正防失真, 本文件零代码改动): files_dir 实际值改为
#       files/Sion_{session_id}/Task_{task_id}/(前缀常量定义于 file_persist, orchestrator 同源拼装落库)
# 2026-08-27 - 小欧 - 阶段2(chat_messages表退役): 整体移除W7启动清扫UPDATE chat_messages(崩溃残留空白AI行标败), 系统对该表零写依赖
# 2026-08-27 - 小欧 - 阶段3(chat_messages表退役): 停建表——移除CREATE TABLE chat_messages及铁律注释、_ensure_column补齐(timestamp/display_name/client_os等/status/thought/task_id列)、idx_messages_session/idx_msg_task/idx_msg_timestamp索引; init_chat_db末尾真实DROP TABLE chat_messages(旧库历史数据已先由migrate_v2_chat_restructure回灌结构化表, 不丢数据); 系统对该表零依赖
# 2026-09-02 - 小欧 - 会话信任功能修复 v1.5(定案, 详见doc-9月优化/会话信任功能修复方案): chat_session_trust 表结构+迁移——
#  path 列(TEXT, NULL=无路径工具的工具级通配; 非空=该路径及子目录树前缀递归豁免), UNIQUE 从(session_id,tool_name)扩为(session_id,tool_name,path)支持同工具多路径行;
#  建表后插入迁移段: PRAGMA table_info 检测旧表无 path 列→DROP 重建(存量工具级信任全部视为无效清空, 定案"存量全部清空不迁移")→新库含path列跳过
# 2026-09-07 - 小欧 - 4.4.1旧case清零: init_chat_db 接 migrate_cancelled_rows_to_final 调用(位于 migrate_v2_chat_restructure
#  之后, chat_task_steps 表/列收敛后; 函数内延迟 import, 循 migrate_steps 循环导入惯例): 现存 type=cancelled 旧行改写为 final+cancelled
# 2026-09-28 - 小欧 - 存量注入消息副本清理：init_chat_db 内接 migrate_purge_injected_dupes
#  （在 migrate_cancelled_rows_to_final 之后执行，一次性 DELETE 存量副本，schema_migrations 登记防重跑）— 小欧 2026-09-28
# 2026-09-29 小欧 - 建 chat_stream_events（SSE 事件持久流水表，PRIMARY KEY task_id+seq
#   唯一：同时保证事件顺序与重复写入幂等）+ 终态查询索引。IF NOT EXISTS 幂等，新旧库零报错
#   — 小欧 2026-09-29
# 2026-10-01 - 小欧 - 解 [1] E6: 启动期去重 SQL 的分组判据由 IFNULL(task_id,'') 改裸 task_id，与唯一索引 idx_steps_unique 完全一致。原两套判据在"存量同时存在 NULL 与 '' 两行"时不同构，去重后仍可能留下两行；task_id 空值已由 append_execution_step fail-loud 杜绝，故此处无需归一化
# 2026-10-02 - 小欧 - chat_sessions 增 link_enabled 列（会话级 link 粘性开关唯一真源）。
#   走既有幂等迁移器 _ensure_column（复用优先，与 version/title_locked 同款写法），不新建迁移分支、不改解析逻辑；
#   DEFAULT FALSE 使新行天然为关闭态，读侧再用 COALESCE 兜住存量 NULL 行（ALTER ADD COLUMN 不回填旧行）。
#   compliance: 复用优先 / DRY（单一迁移出口）/ KISS-DIRECT — 小欧 2026-10-02
# 2026-10-04 - 小欧 - 帧类型改名的一次性数据迁移(令 context_overview→history_context): 新增
#   _migrate_step_type_context_rename，改写 chat_task_steps.step_json 内旧 type 行；仿 _migrate_model_ref_columns
#   幂等写法(查旧名行→json 解析→改 type→回写)，异常降级不阻断启动。接在 _verify_model_ref_columns 之后。
#   不迁则旧行 type 旧名不在前端 META_STEP_TYPES，isBusinessStep 误判业务步 → 历史回放渲染未知卡片 — 小欧 2026-10-04
# 2026-10-05 - 小欧 - 12.2-C3(a): chat_tasks.ai_message_id 加 UNIQUE 索引(先保首行去重再建, 幂等, 同 12.2-C1/C2);
#   该列此前无唯一约束, 分配器重号即静默重复。实测存量 501 行零重复、去重零删除、重复插被拒新 id 放行
# 2026-10-05 - 小欧 - 12.2-C4(b): 新建 id_sequence 表作 user/assistant 消息 id 单一序列, 替掉 app 侧线性探测
#   (探测上限10次+耗尽退化全局MAX+1+threading.Lock 仅单进程有效); 空表时幂等播种到存量 id 上界之上
# 2026-10-11 10:13:16 - 小欧 - 令「final 的时候回填事件列表」: chat_tasks 加 process_events TEXT DEFAULT '[]'(事件列表快照列, CREATE TABLE 内定义 + _ensure_column 幂等补存量库, 与 artifacts 同款形态) 小欧-2026-10-11
# 2026-10-14 小欧 - linked 增量摘要: chat_tasks 加 task_summary 列(摘要落覆盖上界任务行, CREATE TABLE 内定义 + _ensure_column 幂等补存量库, 空=无锚点走老路) — 小欧-2026-10-14
# 2026-10-15 小欧 - 会话信任 TTL 落列 —— chat_session_trust 加 expires_at 列
#   (CREATE TABLE 新建 + v1.5 重建分支 + _ensure_column 幂等补存量库, 三处同源不漏), 并加 idx_trust_expires
#   索引(与 idx_trust_session 并列, 供 cleanup_expired_trust 扫描)。无 DEFAULT: 历史行读出 NULL
#   = 不过期, 存量信任行为与改动前一致不被误杀。— 小欧-2026-10-15

# 2026-10-30 小欧 - [54]全链路重构: chat_session_workspaces 增 workspace_property/memo/is_default 三列
#   (CREATE TABLE + COLLATE 迁移块同步, 再 _ensure_column 幂等补存量库; 三者均为标注类字段, 不参与安全判定) — 小欧-2026-10-30
# 2026-10-31 小欧 - 北京老陈令"旧数据需要处理": 存量库一次性识别老默认目录并置 is_default=1
#   (目录名 <YYYYMMDD-HHMMSS>-<会话ID前4位> 内嵌会话ID前4位, 精确识别不依赖 project_root;
#   _ensure_column 改返回"列是否新加"作一次性门控, 防每次启动复活已删默认行破坏规则2) — 小欧-2026-10-31
# 2026-11-06 小欧 - 附件域 3 表落地+溯源改造(重建): attachments(会话级素材库, UNIQUE(session_id,sha256) 去重)
#   / material_packs / material_pack_items; attachments 增 source_task_id(产物「存为附件」来源任务溯源, 可空,
#   不进去重键/不设外键), 存量库 _ensure_column 幂等补列 + idx_attachments_source_task 索引 — 小欧-2026-11-06
# 2026-11-07 小欧 - 修复存量库启动失败: executescript 块内 CREATE INDEX ON attachments(source_task_id)
#   在旧库(缺该列)时整体执行报错; 移除该行, 索引由下方 _ensure_column + conn.execute 幂等补建
# 2026-11-07 小欧 - 存量库补 UNIQUE(session_id,sha256) 唯一索引(重复行先按组保留最早),
#   补齐 save_bytes 并发去重的 DB 级保护; material_pack_items 增 kind/attachment_id
#   两列(建表+存量补列), 附件条目投喂时按 id 恢复附件语义
# 2026-11-07 小欧 - 资产台账: attachments 加 scope/last_used_at/use_count, 去会话外键与表级
#   UNIQUE, 存量库重建表(幂等); 唯一性改由两个部分索引承担(session 行按会话+sha / global 行按 sha)
# 2026-11-07 小欧 - 注释清理: 去除文档号/修复序号/评审引用等过期标识, 注释语义不变 — 小欧-2026-11-07
#   —— global 行 session_id 恒 NULL, 会话删除不带走全局资产 — 小欧-2026-11-07
# 2026-11-13 商量 - 后台命令续跑两维标记: chat_tasks 加 creation_source
#   (任务级来源 user/system_resume) + chat_user_message 加 msg_kind(消息级 user/system_notice);
#   新建 DDL 与存量库 _ensure_column 幂等补列同源, 存量行 DEFAULT 兜底(零退化)。
# 2026-11-17 小欧 - [46b]任务列表数据契约对齐: chat_tasks 加 ref_ledger_json/tool_paths_json
#   两个 JSON 快照列(新建 DDL 与存量库 _ensure_column 幂等补列同源, DEFAULT '[]' 存量行零退化);
#   快照列零 JOIN/零额外查询, 任务接口一次携带, 台账/推荐行冷启动数据源就绪
# 2026-11-30 小欧 - 记忆二期落库: 幂等建 memory_items/memory_audit/memory_injection_log +
#   双 FTS(memory_fts_tri/uni) + 六触发器; scope_ref 强制 NOT NULL DEFAULT '' 防 UNIQUE 因 NULL 失效;
#   新表创建时 rebuild 一次 FTS 以同步存量行, 重复启动零异常零变更
# 2026-11-30 小欧 - FTS 更新触发器改列级(UPDATE OF title/content/subject), 使用统计更新不再全量重建索引;
#   先 DROP 再建以让存量库也生效, 语义不变仅省无谓写入
# 2026-11-30 小欧 - 虚表已存在但触发器缺失的中间态也执行一次 rebuild, 防存量行永久不进索引
# 2026-11-30 小欧 - 注入日志增 sources(JSON 块级来源: kind/scope/source_ref/source_refs),
#   存量库 DEFAULT '[]' 补列, 来源可回表追溯而不冗余复制条目字段
# 2026-12-01 opencode - 注入日志增 source_task_ids: injected_ids 只记记忆条目 id,
#   来源任务 id 单列存放; 新建 DDL 与存量库 _ensure_column 同源, DEFAULT '[]' 存量行零退化
# 2026-12-01 opencode - 归一迁移彻底化: chat_tasks(provider/model/display_name)与 chat_user_message(model/provider)
#   旧分离列回灌 sessionModel/chat_model 后由 _drop_column 清理, 消除 YAGNI/backward 死列; 旧 SQLite 不支持时安全跳过。

# 2026-12-01 opencode - kind 标识符对齐业界四分: fact→semantic, episode→episodic, procedure→procedural
#   (preference 不变); _init_memory_tables 建表后加幂等 UPDATE 一次性迁移存量行, 重复启动无副作用。
# 2026-12-01 opencode - 存量 id 迁语义句柄: _init_memory_tables 末尾接 _migrate_mem_handles, 把旧 mem_<hex>
#   重算为 <kind前缀>-<slug>, 级联同步 superseded_by/structured.revises/memory_audit.item_id 及审计快照
#   id/superseded_by/注入日志 injected_ids/omitted_ids; 仅处理非语义前缀 id, 幂等。

# 2026-12-01 opencode - _migrate_mem_handles 级联补向量表: 主键迁移后同步 memory_embeddings.item_id,
#   先探 sqlite_master 表存在性再更新(增强关闭态库内无此表), 消除向量表指向旧 id 的悬空引用。
# 2026-12-01 opencode - 记忆句柄列名统一: memory_items 主键 id→mem_handle, memory_audit.item_id→mem_handle,
#   memory_embeddings.item_id→mem_handle; 建表列名同步, 存量库经 PRAGMA 探测后 ALTER RENAME COLUMN 幂等迁移;
#   _migrate_memory_ids 更名 _migrate_mem_handles 并同步级联 SQL。
# 2026-12-04 opencode - 帧类型迁移补一次性守卫: _migrate_step_type_context_rename 复用 migrate_steps 的
#   _is_migration_applied/_mark_migration_applied, 成功回灌后登记 schema_migrations, 后续启动直接跳过(原每次
#   全表 LIKE 扫描+逐行 JSON 解析在大库实测 44s 持写锁, 并发请求撞 database is locked); 异常路径不标记防半迁移
#   永久跳过。
# 2026-12-08 小欧 - chat_tasks 增执行归属与心跳三列(owner_boot_id/owner_pid/heartbeat_at): 新建 DDL 与存量库
#   _ensure_column 同源幂等补列; 供启动收尾区分"本进程 / 他活实例 / 已死实例", 防多实例共享库时误标对方运行中任务。
# 2026-12-15 小欧 - chat_tasks 增终步摘要状态两列(final_summary_status/final_summary_error): 新建 DDL 与存量库幂等补列
# 2026-12-15 小欧 - 终步摘要状态列默认空串对齐定案: 新建与补列均 NOT NULL DEFAULT '', 存量 NULL 行补列后回填空串(未发生语义)
# 2026-12-22 小欧 - import 块补标准库与本地包分隔空行; 清理存量 SQL 字符串内空白行(W293), 无逻辑变更。
"""
db_initializer — 数据库初始化

职责: 创建表、确保字段存在
小欧 2026-06-18 从database.py拆分，遵守SRP
"""
import json as _json
import re
import sqlite3

from app.logger import logger


def init_chat_db(get_conn):
    """初始化聊天数据库"""
    with get_conn("chat") as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT,  -- 本地ISO无Z
                updated_at TEXT,  -- 本地ISO无Z
                message_count INTEGER DEFAULT 0,
                is_deleted BOOLEAN DEFAULT FALSE,
                is_valid BOOLEAN DEFAULT FALSE,
                title_locked BOOLEAN DEFAULT FALSE,
                title_updated_at TEXT,  -- 本地ISO无Z
                version INTEGER DEFAULT 1
            );

            -- 独立步骤表 — 小欧 2026-07-14; v2.0 改名 chat_task_steps — 小欧 2026-08-19
            -- 锚B解除("chat_messages 写保留当空气"): 外键 REFERENCES chat_messages(id)
            --   已退役(旧库经下方幂等表重建迁移); ai_message_id 为纯贯通键, 与 chat_tasks.ai_message_id 同名同值,
            --   不再外键引用任何表 — 小欧 2026-08-23
            CREATE TABLE IF NOT EXISTS chat_task_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ai_message_id INTEGER NOT NULL,  -- v2.0 改名: message_id → ai_message_id, 与代码变量同名贯通
                session_id TEXT NOT NULL,
                step_index INTEGER NOT NULL,
                step_json TEXT NOT NULL,
                created_at TEXT,  -- 本地ISO无Z
                task_id TEXT,
                usage TEXT,
                user_message_id INTEGER  -- v2.0 冗余：免 JOIN 直达 user 消息 — 小欧 2026-08-19
            );

            -- ===== S0 新增 3 表（10.1.7 表结构先行，2026-08-16 定案，幂等）— 小欧 2026-08-16 =====
            --  chat_tasks 新建（B1：任务级存储 + 上下文链落库列；字段以文档2 3.1.2/3.5.3 权威为准）
            CREATE TABLE IF NOT EXISTS chat_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT UNIQUE NOT NULL,
                session_id TEXT NOT NULL,
                user_message_id INTEGER, user_input TEXT, response TEXT,
                artifacts TEXT DEFAULT '[]',
                -- 2026-10-11 小欧 - 事件列表快照(令「final 的时候回填事件列表」):
                --   前端收到 final 帧时把 useTaskInfo 产出的 processEvents(排除 heartbeat)POST 回填,
                --   存条目本体{kind,text,time}而非原始帧 —— 历史回放直接渲染不重跑派生, 实时与历史文案零漂移。
                --   与 chat_task_steps 是两条独立存储: 前者存业务步, 本列存过程事件快照, 互不覆盖。 — 小欧-2026-10-11
                process_events TEXT DEFAULT '[]',
                status TEXT DEFAULT 'executing',
                start_time TEXT, end_time TEXT, duration REAL,          -- 开始/结束/耗时（文档2 3.1.2 时间三字段）
                context_link_mode TEXT, context_root_task_id TEXT,   -- 上下文链：续聊/新任务 + 链根任务id
                -- 摘要存"它覆盖到的最后一个任务"这一行, 该行即下次锚点; 空=无锚点走老路。— 小欧 2026-10-14
                task_summary TEXT,
                path_scope_snapshot TEXT,        -- 目录清单快照 JSON(每 loop 构建的目录数组原样全量, 约 2KB) — 小欧 2026-10-19
                sessionModel TEXT NOT NULL,                          -- 归一 JSON(ModelRef) 单列; display_name 列废弃(设计要求2);  任务行创建必有模型, 与 token_usage.task_model 约束对称 小欧 2026-08-22
                accumulated_usage TEXT DEFAULT '{}',
                llm_call_count INTEGER DEFAULT 0, total_steps INTEGER DEFAULT 0,
                retry_count INTEGER DEFAULT 0, max_steps INTEGER DEFAULT 0,   -- 最大步骤数上限（文档2 3.5.3）
                error_type TEXT, error_message TEXT,
                -- [46b] P2b 小欧 2026-11-17: 任务渲染要素快照两列(数据契约对齐)。
                --   ref_ledger_json: 本任务引用台账 wire 快照(前端收尾上交, 只存路径不存正文);
                --   tool_paths_json: 本任务工具触达相对 posix 路径去重数组(后端从 steps 派生, 推荐行依据)。
                --   快照列而非新表: 仅任务点查无跨任务聚合需求(YAGNI), 零 JOIN 零 N+1。
                ref_ledger_json TEXT DEFAULT '[]',
                tool_paths_json TEXT DEFAULT '[]',
                 ai_message_id INTEGER,  -- v2.0 改动9新增: task→assistant 消息直达（与 user_message_id 对称），与 chat_task_steps.ai_message_id 同名贯通 — 小欧 2026-08-19
                creation_source TEXT NOT NULL DEFAULT 'user',  -- 任务创建来源(user/system_resume/system_triggered) — 商量 2026-11-13
                -- 2026-12-08 小欧 - 执行归属 + 心跳: 多实例共享库时, 启动收尾只处理"owner 已死且无心跳"的行,
                --   防把另一实例正在执行的任务误标 failed/task_interrupted
                owner_boot_id TEXT, owner_pid INTEGER, heartbeat_at TEXT,
                -- 终步摘要后台生成进度与失败原因(前端徽标/失败提示数据真源) — 小欧 2026-12-15
                final_summary_status TEXT NOT NULL DEFAULT '', final_summary_error TEXT,
                created_at TEXT, updated_at TEXT,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );

            --  token_usage 新建（B2：token 四维度归属落库，权威=9.3）
            CREATE TABLE IF NOT EXISTS token_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL, task_id TEXT NOT NULL,
                llm_call_count INTEGER NOT NULL,   -- 直取 react_cycle 既有 agent.llm_call_count, 与 chat_tasks 同名同值
                task_model TEXT NOT NULL,          -- 归一 JSON(ModelRef) 单列(设计6.2: NOT NULL) — 小欧 2026-08-22
                prompt_tokens INTEGER DEFAULT 0, completion_tokens INTEGER DEFAULT 0, total_tokens INTEGER DEFAULT 0,
                created_at TEXT
            );

            --  chat_session_trust 新建（B3：HITL 会话信任清单，权威=文档2 3.1.7）
            -- v1.5(2026-09-02 小欧, 定案): 信任精确到 tool+path——
            --   path 列: NULL=无路径工具的工具级通配; 非空=该路径及其子目录树递归(前缀递归);
            --   UNIQUE 从 (session_id, tool_name) 扩为 (session_id, tool_name, path) 支持同工具多路径行
            CREATE TABLE IF NOT EXISTS chat_session_trust (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                path TEXT,
                created_at TEXT,
                expires_at TEXT,
                task_id TEXT,
                UNIQUE(session_id, tool_name, path),
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );

            -- v2.0 新建 chat_user_message 表（用户消息+AI最终回答汇总）— 小欧 2026-08-19
            CREATE TABLE IF NOT EXISTS chat_user_message (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                content TEXT NOT NULL,
                task_id TEXT,
                response TEXT,
                reasoning TEXT,
                outcome TEXT,
                chat_model TEXT,   -- 归一 JSON(ModelRef) 单列 — 小欧 2026-08-22
                accumulated_usage TEXT,
                client_os TEXT,
                browser TEXT,
                device TEXT,
                network TEXT,
                msg_kind TEXT NOT NULL DEFAULT 'user',  -- 消息类型(user/system_notice) — 商量 2026-11-13
                created_at TEXT,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );

            -- Journal —— 持久事件流，按 task_id + seq 唯一 — 小欧 2026-09-29
            CREATE TABLE IF NOT EXISTS chat_stream_events (
                task_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (task_id, seq)
            );
            CREATE INDEX IF NOT EXISTS idx_stream_events_type
                ON chat_stream_events(task_id, event_type, seq);

            -- 全局生命周期事件 Journal —— 可靠变更流, 全局单调 id 作唯一续传游标。
            -- 与 chat_stream_events(按 task_id+seq) 正交: 本表承载跨任务的起停/状态/HITL 信封,
            -- 前端一条常驻 SSE 凭 id 断点续传, 任意断线/重启不丢(心跳等可再生遥测不入库)。— 小欧-2026-12-07
            CREATE TABLE IF NOT EXISTS lifecycle_events (
                id INTEGER PRIMARY KEY,          -- 全局单调, 应用侧播种递增, 跨重启连续
                session_id TEXT,                 -- 可空(收尾窗口任务已从注册表移除)
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_lifecycle_events_created
                ON lifecycle_events(created_at);

            -- 会话使用的目录列表：一个会话本次任务产物落在这里(可以有多个)
            -- 2026-10-10 小欧: path 列 COLLATE NOCASE。Windows 大小写不敏感是"比较规则"，
            --   `C:/A` 与 `c:/a` 是同一目录，库级必须判重；存储本身保大小写(面板可读)。
            CREATE TABLE IF NOT EXISTS chat_session_workspaces (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id         TEXT    NOT NULL,
                path               TEXT    NOT NULL COLLATE NOCASE,
                workspace_property TEXT    DEFAULT 'read_write',
                memo               TEXT    DEFAULT NULL,
                is_default         INTEGER DEFAULT 0,
                UNIQUE(session_id, path),
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_csw_session ON chat_session_workspaces(session_id);

            -- 2026-11-04 小欧 - [56] S0: 附件登记表。stored_path 为绝对路径真源,
            --   上行 refs 用「按当前项目根相对化」的 path; 正文不落库(每轮由 extract 生成)
            -- 2026-11-07 小欧 - 升格资产台账: 加 scope/last_used_at/use_count;
            --   scope='global' 为跨会话全局资产(session_id 恒 NULL, 不设会话外键 —— 会话删除不带走全局资产);
            --   session_id 语义订正为「来源会话」, 不再作为访问判定字段(访问只看 scope + 会话归属) — 小欧-2026-11-07
            CREATE TABLE IF NOT EXISTS attachments (
                id             TEXT PRIMARY KEY,           -- uuid4 hex
                session_id     TEXT,                       -- 来源会话(global 行恒 NULL); 非访问判定字段
                original_name  TEXT NOT NULL,              -- 用户原文件名(仅展示)
                stored_path    TEXT NOT NULL,              -- 绝对路径(真源)
                mime           TEXT NOT NULL,
                size           INTEGER NOT NULL,
                sha256         TEXT NOT NULL,              -- 去重 + 完整性
                kind           TEXT NOT NULL,              -- text | image | video | richdoc | binary
                extract_status TEXT NOT NULL DEFAULT 'none',
                extract_chars  INTEGER NOT NULL DEFAULT 0,
                source_path    TEXT,                       -- 存为附件来源路径(直接引用时恒 NULL)
                source_task_id TEXT,                       -- 溯源: 产物「存为附件」时来源任务 id(上传/直接引用恒 NULL)
                created_at     TEXT NOT NULL,
                scope          TEXT NOT NULL DEFAULT 'session',   -- session | global
                last_used_at   TEXT,                              -- 最近注入时间(发送即记)
                use_count      INTEGER NOT NULL DEFAULT 0         -- 注入次数(「最近用过」判据)
            );
            -- 唯一/普通索引不在 executescript 内建: 存量库需先重建表形态(去会话外键), 由下方
            --   _migrate_attachments_ledger + _create_attachment_indexes 统一幂等补建
            --   部分唯一: UNIQUE(session_id, sha256) WHERE scope='session' / UNIQUE(sha256) WHERE scope='global'

            -- 2026-11-04 小欧 - [56] S4: 素材包。只存清单, 不复制文件;
            --   name 唯一(COLLATE NOCASE) 防同名混淆, group_name 空串=未分组
            CREATE TABLE IF NOT EXISTS material_packs (
                id         TEXT PRIMARY KEY,
                name       TEXT NOT NULL COLLATE NOCASE UNIQUE,
                note       TEXT NOT NULL DEFAULT '',
                group_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS material_pack_items (
                pack_id TEXT NOT NULL,
                seq     INTEGER NOT NULL,
                path    TEXT NOT NULL,
                label   TEXT NOT NULL DEFAULT '',
                -- 2026-11-07 小欧 - 条目保留引用身份(kind/attachment_id),
                --   附件条目投喂时按 id 查表恢复附件语义(原只存 path/label, 附件降格为普通文件引用)
                kind          TEXT,
                attachment_id TEXT,
                PRIMARY KEY (pack_id, seq),
                FOREIGN KEY (pack_id) REFERENCES material_packs(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_pack_items_pack ON material_pack_items(pack_id);

            -- 2026-11-07 小欧 - 同机「我的电脑」授权目录台账(目录粒度, 可撤销);
            --   path 大小写不敏感(Windows 盘符/目录名不区分大小写), 撤销不影响已导入的附件
            CREATE TABLE IF NOT EXISTS local_auth_dirs (
                path       TEXT PRIMARY KEY COLLATE NOCASE,
                created_at TEXT NOT NULL
            );

            -- 2026-11-29 小欧 - WebPush 订阅表: endpoint 主键天然幂等覆盖, 按 device 归属;
            --   enabled_types 为三级开关(终态/待确认/待回答); sound_enabled 为提示音开关(1=响, 0=静音);
            --   失效订阅(410/404)直接删行
            CREATE TABLE IF NOT EXISTS webpush_subscriptions (
                endpoint      TEXT PRIMARY KEY,
                p256dh        TEXT NOT NULL,
                auth          TEXT NOT NULL,
                device_id     TEXT NOT NULL,
                enabled_types TEXT NOT NULL DEFAULT '["task_ended","hitl_confirm","hitl_question"]',
                sound_enabled INTEGER NOT NULL DEFAULT 1,
                created_at    TEXT NOT NULL,
                updated_at    TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_webpush_device
                ON webpush_subscriptions(device_id);
        ''')
        # 2026-11-07 小欧: 附件表升格资产台账(存量库重建表形态, 幂等) — 小欧-2026-11-07
        _migrate_attachments_ledger(conn)
        # 2026-10-10 小欧: 存量迁移。今日建的旧表 path 列大小写敏感，`C:\A`/`c:\a` 可并存两行。
        #   查 sqlite_master 建表语句，无 COLLATE 即重建（表是今日新建，正常 0 行；有行照搬）。
        _csw = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='chat_session_workspaces'"
        ).fetchone()
        if _csw and "COLLATE" not in (_csw[0] or "").upper():
            conn.execute("ALTER TABLE chat_session_workspaces RENAME TO chat_session_workspaces_old")
            conn.execute(
                """CREATE TABLE chat_session_workspaces (
                    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id         TEXT    NOT NULL,
                    path               TEXT    NOT NULL COLLATE NOCASE,
                    workspace_property TEXT    DEFAULT 'read_write',
                    memo               TEXT    DEFAULT NULL,
                    is_default         INTEGER DEFAULT 0,
                    UNIQUE(session_id, path),
                    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
                )""")
            conn.execute(
                "INSERT OR IGNORE INTO chat_session_workspaces(session_id, path) "
                "SELECT session_id, path FROM chat_session_workspaces_old")
            conn.execute("DROP TABLE chat_session_workspaces_old")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_csw_session ON chat_session_workspaces(session_id)")

        # 2026-10-28 小欧 - chat_session_workspaces 增
        #   workspace_property(工作区属性文字标签)/memo(备注)/is_default(默认工作区标志)。
        #   幂等补列, 老库安全。三者均为标注类字段, 不参与安全判定。
        _ensure_column(conn, "chat_session_workspaces", "workspace_property", "TEXT DEFAULT 'read_write'")
        _ensure_column(conn, "chat_session_workspaces", "memo", "TEXT DEFAULT NULL")
        _ws_is_default_added = _ensure_column(conn, "chat_session_workspaces", "is_default", "INTEGER DEFAULT 0")
        # 2026-10-30 小欧 - 三标注列必须真实落库(仿 _verify_acc_columns, fail-loud);
        #   缺失显式抛出, 防 _ensure_column 隐性失败致运行期 SELECT/UPDATE 报错。
        _verify_ws_columns(conn)
        # 2026-10-31 小欧 - 存量库一次性识别老默认目录并置 is_default=1(北京老陈指令:
        #   "旧数据需要处理"——老系统每会话自动建一个 <root>\<YYYYMMDD-HHMMSS>-<会话ID前4位>
        #   默认目录, 目录名内嵌会话ID前4位, 据此精确识别, 不依赖 project_root)。
        #   仅当 is_default 列**本次新加**才跑(一次性): 若每次启动都跑, 用户删掉默认行后
        #   下次重启会把老默认目录复活成默认, 永久破坏 [54] 规则2「删除后可重建」。
        #   未识别到(纯用户目录/老目录已删)保持 0, 交首次 reconcile 按规则2 补建。
        if _ws_is_default_added:
            _backfill_ws_default_legacy(conn)
        _ensure_column(conn, "chat_sessions", "message_count", "INTEGER DEFAULT 0")
        _ensure_column(conn, "chat_sessions", "is_deleted", "BOOLEAN DEFAULT FALSE")
        _ensure_column(conn, "chat_sessions", "is_valid", "BOOLEAN DEFAULT FALSE")
        _ensure_column(conn, "chat_sessions", "title_locked", "BOOLEAN DEFAULT FALSE")
        _ensure_column(conn, "chat_sessions", "title_updated_at", "TEXT")
        _ensure_column(conn, "chat_sessions", "version", "INTEGER DEFAULT 1")
        # 2026-10-02 小欧：会话级 link 粘性开关（唯一真源），旧库经 _ensure_column 幂等补列
        _ensure_column(conn, "chat_sessions", "link_enabled", "BOOLEAN DEFAULT FALSE")
        # 2026-10-06 小欧: chat_sessions 增 allow_interject(会话级插话开关唯一真源)。
        #   仿 link_enabled; 存量行 ALTER 后为 NULL, 读方 COALESCE → 关(fail-closed), 不写回填脚本(YAGNI)。
        _ensure_column(conn, "chat_sessions", "allow_interject", "BOOLEAN DEFAULT FALSE")

        # ===== 补列（幂等只 ADD 缺列、老行 NULL 不丢数据）— 小欧 2026-08-16 =====
        # chat_task_steps 补 task_id 列（挂任务用）
        _ensure_column(conn, "chat_task_steps", "task_id", "TEXT")
        #  chat_sessions 补 sessionModel 列(会话级模型覆盖落库点, 结构化 provider+model 的 JSON)
        # 旧列 model_override 兼容迁移: 存在则改名(现代 SQLite); 老 SQLite 不支持 RENAME 时降级为
        # 先建目标列再尝试删旧列(失败则保留, 无害)。旧 model_override 是裸字符串(缺 provider),
        # 无法映射结构化, 故不复制数据(复制会污染 sessionModel 致解析失败) 2026-08-22
        _cur = conn.execute("PRAGMA table_info(chat_sessions)")
        _cols = [r[1] for r in _cur.fetchall()]
        if "model_override" in _cols:
            if "sessionModel" not in _cols:
                try:
                    conn.execute("ALTER TABLE chat_sessions RENAME COLUMN model_override TO sessionModel")
                except Exception:
                    _ensure_column(conn, "chat_sessions", "sessionModel", "TEXT")
                    try:
                        conn.execute("ALTER TABLE chat_sessions DROP COLUMN model_override")
                    except Exception:
                        pass  # 老 SQLite 不支持 DROP COLUMN, 保留旧列无害
            else:
                # sessionModel 已存在, 旧列冗余, 尝试删除
                try:
                    conn.execute("ALTER TABLE chat_sessions DROP COLUMN model_override")
                except Exception:
                    pass
        _ensure_column(conn, "chat_sessions", "sessionModel", "TEXT")    # L2 会话级模型覆盖落库点
        # [23]阶段D: 会话级路由模式(suggest/auto/strict), 存量行 NULL = 默认 suggest — 小欧 2026-11-16
        _ensure_column(conn, "chat_sessions", "routingMode", "TEXT")
        # 11.1 token 四层同构：任务级/会话级实时累计列 — 小欧 2026-08-20
        _ensure_column(conn, "chat_tasks", "task_accumulated_tokens", "TEXT DEFAULT '{}'")
        _ensure_column(conn, "chat_sessions", "session_accumulated_tokens", "TEXT DEFAULT '{}'")
        # 文件A/B 排查目录引用(文档落码 $dir) 物理目录 = files/Sion_{session_id}/Task_{task_id}/(前导 2026-08-24 )
        _ensure_column(conn, "chat_tasks", "files_dir", "TEXT DEFAULT ''")   # 落盘文件A/B — 小欧 2026-08-23
        # 2026-10-11 小欧 - 事件列表快照(令「final 的时候回填事件列表」): 存量库幂等补列,
        #   DEFAULT '[]' 使改动前的历史任务读出为空列表, 前端兜底后行为与今天一致。 — 小欧-2026-10-11
        _ensure_column(conn, "chat_tasks", "process_events", "TEXT DEFAULT '[]'")
        # 存量库幂等补列, 无 DEFAULT(历史行读出 None=无锚点走老路)。— 小欧 2026-10-14
        _ensure_column(conn, "chat_tasks", "task_summary", "TEXT")
        # 目录清单快照(每 loop 构建的目录数组原样全量落库, 供事后回溯该任务用的是哪套目录范围)
        _ensure_column(conn, "chat_tasks", "path_scope_snapshot", "TEXT")  # 小欧 2026-10-19
        # 任务创建来源(续跑/系统触发判定)与消息类型(系统通知语义), 存量行 DEFAULT 兜底 — 商量 2026-11-13
        _ensure_column(conn, "chat_tasks", "creation_source", "TEXT NOT NULL DEFAULT 'user'")
        _ensure_column(conn, "chat_user_message", "msg_kind", "TEXT NOT NULL DEFAULT 'user'")
        # [46b] P2b 小欧 2026-11-17: 渲染要素快照两列, 存量行 DEFAULT '[]' = 无台账/无推荐依据(零退化)
        _ensure_column(conn, "chat_tasks", "ref_ledger_json", "TEXT DEFAULT '[]'")
        _ensure_column(conn, "chat_tasks", "tool_paths_json", "TEXT DEFAULT '[]'")
        # 2026-12-08 小欧 - 执行归属 + 心跳列(存量库幂等补): 空值=旧行, 收尾逻辑按旧口径处理
        _ensure_column(conn, "chat_tasks", "owner_boot_id", "TEXT")
        _ensure_column(conn, "chat_tasks", "owner_pid", "INTEGER")
        _ensure_column(conn, "chat_tasks", "heartbeat_at", "TEXT")
        # 终步摘要后台状态列(定案默认空串=未发生, 不显徽标; 新任务由 runner 建行后写入)
        _ensure_column(conn, "chat_tasks", "final_summary_status", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "chat_tasks", "final_summary_error", "TEXT")
        conn.execute("UPDATE chat_tasks SET final_summary_status='' WHERE final_summary_status IS NULL")
        # 2026-10-15 小欧 - 会话信任 TTL 落列(存量库幂等补)。无 DEFAULT,
        #   历史行读出 NULL = 不过期, 语义与改动前一致(存量信任不被误杀)。— 小欧-2026-10-15
        _ensure_column(conn, "chat_session_trust", "expires_at", "TEXT")
        # 2026-10-15 - - 信任记录加 task_id(可追溯): 记录该条信任由哪个任务产生, 供事后审计。
        #   **不进 UNIQUE 键**: 信任仍是 (session_id, tool_name, path) 会话级, 加进唯一键会让同一路径
        #   在不同任务下重复建行, 属功能退化。**check_session_trust 也不按它过滤**, 跨任务信任照常生效。
        #   存量行回填 NULL = 未知来源, 老行为完全不变(零退化)。— 小欧-2026-10-15
        _ensure_column(conn, "chat_session_trust", "task_id", "TEXT")
        # 2026-10-15 小欧 - TTL 过期清理扫描索引, 存量库亦须补建(IF NOT EXISTS 幂等)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trust_expires ON chat_session_trust(expires_at)")
        # 2026-11-06 小欧: 附件溯源 source_task_id(产物「存为附件」来源任务)。
        #   存量库幂等补列, 无 DEFAULT(历史行读出 NULL = 无任务来源, 老行为零退化)。
        #   附件仍是会话级素材库(主归属 session 不变), 此列仅溯源, 不进去重键、不设外键(任务可删, 溯源保活)。
        _ensure_column(conn, "attachments", "source_task_id", "TEXT")
        # 溯源列索引(存量库幂等补建; 空库已在 executescript 建表时建过) — 小欧 2026-11-06
        conn.execute("CREATE INDEX IF NOT EXISTS idx_attachments_source_task ON attachments(source_task_id)")
        # 2026-11-07 小欧: 存量库补 UNIQUE(session_id, sha256) 去重约束。
        #   CREATE TABLE IF NOT EXISTS 对已有表不生效, 存量库无此约束 → save_bytes 的
        #   check-then-act 去重在并发下无 DB 级保护(两个请求同时过 SELECT 检查, 双写)。
        #   存量重复行(历史并发产物)先按组保留最早一条再去重建索引, 幂等。
        # 2026-11-07 小欧: 去重索引收窄为 scope='session' 部分索引 ——
        #   promote 需同 sha 的 global 行与 session 行并存, 原全表唯一索引会直接拦住 — 小欧-2026-11-07
        _create_attachment_indexes(conn)
        # 2026-11-07 小欧: 素材包条目补 kind/attachment_id 两列(存量库幂等),
        #   附件条目投喂时按 id 恢复附件语义, 不再降格为普通文件引用
        _ensure_column(conn, "material_pack_items", "kind", "TEXT")
        _ensure_column(conn, "material_pack_items", "attachment_id", "TEXT")
        # 2026-12-22 小欧 - WebPush 提示音开关落列(存量库幂等补): 1=响(默认, 存量行零退化), 0=静音
        _ensure_column(conn, "webpush_subscriptions", "sound_enabled", "INTEGER NOT NULL DEFAULT 1")
        # 11.1 增强: 复核新增列确已落库, 缺失则显式抛出, 避免后续 SELECT/UPDATE 隐性 OperationalError 致任务链崩溃 — 小欧 2026-08-20
        _verify_acc_columns(conn)

        # ===== 归一迁移(小欧 2026-08-22 报告v1.25 6.2): 三表旧分离列 → JSON 单列, 幂等(查列→补列→回灌) =====
        # 旧 model/provider/display_name 列在回灌后由 _migrate_model_ref_columns 内 _drop_column 清理(禁止 backward), 读写一律走新 JSON 列
        _migrate_model_ref_columns(conn)
        # (小欧): 三写路径(insert_task/token_usage_insert/update_user_message_final)每任务强依赖
        #   新 JSON 列, 补列失败若静默降级则全部任务落库崩溃——仿 _verify_acc_columns 先例 fail-loud 硬校验
        _verify_model_ref_columns(conn)

        # 2026-10-04 小欧: step_json 内帧类型改名迁移(令 context_overview→history_context)
        #   不迁则旧行 type 旧名不在前端 META_STEP_TYPES 内, isBusinessStep 会误判为业务步 → 回放渲染未知卡片
        _migrate_step_type_context_rename(conn)

        # v2.0 结构迁移 — 小欧 2026-08-19
        #  必须在 _ensure_column 之后(_ensure_column 为回灌 SELECT 补齐 client_os/timestamp 等列)
        #  必须在建 idx_steps_message 索引之前(索引依赖迁移改名后的 ai_message_id 列)
        #  migrate_steps 顶层依赖 storage→db→database→db_initializer 存在循环导入, 采用函数内延迟 import
        from app.services.chat.migrate_steps import migrate_v2_chat_restructure
        migrate_v2_chat_restructure(get_conn)
        # 4.4.1旧case清零(2026-09-07 小欧): 现存 type=cancelled 旧行改写为 final+cancelled,
        #   须在 v2 结构迁移之后(chat_task_steps 表/列收敛后); 只读写 step_json, 与外键解除无序相关
        from app.services.chat.migrate_steps import migrate_cancelled_rows_to_final
        migrate_cancelled_rows_to_final(get_conn)
        # 存量注入消息副本一次性清理：须在 v2 结构迁移后执行（chat_user_message 已收敛）；
        #   一次性登记防重跑，新库无副本则零影响 — 小欧 2026-09-28
        from app.services.chat.migrate_steps import migrate_purge_injected_dupes
        migrate_purge_injected_dupes(get_conn)

        # ===== 锚B解除("chat_messages 写保留当空气"): chat_task_steps 外键退役 =====
        # 旧 DDL: FOREIGN KEY(ai_message_id) REFERENCES chat_messages(id) ON DELETE CASCADE,
        # 在 PRAGMA foreign_keys=ON(database.py:172) 下是硬依赖: 步骤落库要求 chat_messages 行存在,
        # 删 chat_messages 行会 CASCADE 级联删步骤数据。解除后 ai_message_id 为纯贯通键
        # (与 chat_tasks.ai_message_id 同名同值), 不再外键引用任何表。
        # SQLite 不支持 ALTER 外键 → 幂等表重建(建新表→复制→DROP子表→RENAME), 仅当 sqlite_master DDL
        # 仍含旧引用时执行一次; 被重建的是子表, FK=ON 下 DROP 子表不违规, 无需摆弄 foreign_keys pragma。
        # 时序( 小欧 2026-08-23): 必须位于 migrate_v2_chat_restructure 之后
        #   (message_id→ai_message_id 改名收敛后, 重建 SELECT 才能引用新列名)、
        #   位于本函数索引创建(idx_steps_*)之前——DROP TABLE 会连带删旧索引
        _fk_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='chat_task_steps'"
        ).fetchone()
        if _fk_sql and _fk_sql["sql"] and "REFERENCES chat_messages" in _fk_sql["sql"]:
            conn.executescript("""
                CREATE TABLE chat_task_steps_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ai_message_id INTEGER NOT NULL,
                    session_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    step_json TEXT NOT NULL,
                    created_at TEXT,
                    task_id TEXT,
                    usage TEXT,
                    user_message_id INTEGER
                );
                INSERT INTO chat_task_steps_new
                    SELECT id, ai_message_id, session_id, step_index, step_json,
                           created_at, task_id, usage, user_message_id
                    FROM chat_task_steps;
                DROP TABLE chat_task_steps;
                ALTER TABLE chat_task_steps_new RENAME TO chat_task_steps;
            """)
            logger.info("[init] chat_task_steps 外键已退役(不再 REFERENCES chat_messages), 幂等表重建完成")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_updated ON chat_sessions(updated_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_deleted ON chat_sessions(is_deleted)")


        # steps 表索引 — 小欧 2026-07-14
        conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_message ON chat_task_steps(ai_message_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_session ON chat_task_steps(session_id, step_index)")

        # ===== 新增索引（CREATE INDEX IF NOT EXISTS 幂等）— 小欧 2026-08-16 =====
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_session ON chat_tasks(session_id)")
        # 2026-11-29 小欧 - 记忆一期锚定检索时间窗索引: created_at 原无索引,
        #   "仅 since"/"两者都无" 两种入参必然全表扫且 ORDER BY 需全表排序, LIMIT 挡不住; 仅补索引不增表。
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_created ON chat_tasks(created_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_session_created ON chat_tasks(session_id, created_at DESC)")
        # chat_user_message(session_id): 消息数改按真值 COUNT, 本表此前零索引(每次计数全表扫 2.37ms) — 小欧 2026-09-30
        conn.execute("CREATE INDEX IF NOT EXISTS idx_umsess ON chat_user_message(session_id)")
        # chat_task_steps 复合索引：按 ai_message_id 与 (task_id, step_index)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_steps_task ON chat_task_steps(task_id, step_index)")

        # token_usage 五索引
        conn.execute("CREATE INDEX IF NOT EXISTS idx_token_session ON token_usage(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_token_task ON token_usage(task_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_token_llm_call ON token_usage(llm_call_count)")
        # 归一(小欧 2026-08-22): 旧 model 裸列索引 → task_model JSON 表达式索引(query_token_usage json_extract 过滤走此索引)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_token_model "
            "ON token_usage(json_extract(task_model,'$.provider'), json_extract(task_model,'$.model'))")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_token_created ON token_usage(created_at)")
        # chat_session_trust 索引
        # v1.5(2026-09-02 小欧): 存量信任全部视为无效(定案) + 加 path 列——检测到旧表无 path 列即重建(清空存量)
        _trust_cols = [r[1] for r in conn.execute("PRAGMA table_info(chat_session_trust)").fetchall()]
        if "path" not in _trust_cols:
            conn.execute("DROP TABLE chat_session_trust")
            conn.execute("""CREATE TABLE chat_session_trust (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                path TEXT,
                created_at TEXT,
                expires_at TEXT,
                task_id TEXT,
                UNIQUE(session_id, tool_name, path),
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE)""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trust_session ON chat_session_trust(session_id)")
        # 2026-10-15 小欧 - TTL 过期清理按 expires_at 扫描, 补索引(与 idx_trust_session 并列)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_trust_expires ON chat_session_trust(expires_at)")

        # ===== 12.2-C1: 步骤唯一性下沉DB — 同一AI行×同一任务×同一序号恰一行 =====
        # 老库先去重(保首行)再建唯一索引(均幂等); append_execution_step 保持裸INSERT不改,
        # UNIQUE冲突即bug, fail-loud暴露(与database.py get_conn_with_retry 哲学一致) — 小欧 2026-08-21
        # 2026-10-01 小欧 解 [1] E6: 去重判据改为裸 task_id, 与唯一索引 idx_steps_unique 完全一致。
        #   原用 IFNULL(task_id,'') 分组而索引用裸值, 二者在"存量同时存在 NULL 与 '' 两行"时
        #   判据不同构, 去重后仍可能留下两行。task_id 空值已由 append_execution_step fail-loud
        #   杜绝(见 storage.py, 含 SQLite NULL 唯一性失效的实测依据), 故此处无需归一化。
        conn.execute(
            "DELETE FROM chat_task_steps WHERE rowid NOT IN ("
            "  SELECT MIN(rowid) FROM chat_task_steps"
            "  GROUP BY ai_message_id, task_id, step_index)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_steps_unique "
            "ON chat_task_steps(ai_message_id, task_id, step_index)")

        # ===== 12.2-C2: token明细唯一性 — 同任务×同步号(llm_call_count实为记录时步号)恰一行 =====
        # 老库先去重再建唯一索引(均幂等); task_id为NOT NULL列无NULL分组歧义 — 小欧 2026-08-21
        conn.execute(
            "DELETE FROM token_usage WHERE rowid NOT IN ("
            "  SELECT MIN(rowid) FROM token_usage GROUP BY task_id, llm_call_count)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_token_usage_task_call "
            "ON token_usage(task_id, llm_call_count)")

# ===== 12.2-C3: chat_tasks.ai_message_id 唯一性下沉DB(a) 一任务恰一行 =====
        # 去重保首行再建唯一索引(均幂等, 同 C1/C2): 存量若有重复, 直接建索引会抛错致启动崩溃
        # ai_message_id 可空, SQLite UNIQUE 视 NULL 互异, 多 NULL 行安全 — 小欧 2026-10-05
        conn.execute(
            "DELETE FROM chat_tasks WHERE ai_message_id IS NOT NULL AND rowid NOT IN ("
            "  SELECT MIN(rowid) FROM chat_tasks WHERE ai_message_id IS NOT NULL"
            "  GROUP BY ai_message_id)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_ai_message "
            "ON chat_tasks(ai_message_id)")

        # ===== 12.2-C4(b): 消息 id 单一序列 user 与 assistant 共用, 跨进程原子 =====
        # 原由 app 侧线性探测分配 assistant id(上限10次, 耗尽退化全局MAX+1), 而 user id 走
        # chat_user_message AUTOINCREMENT —— 两者各自计数, 只能靠探测防撞, 且探测用的锁是
        # threading.Lock(仅单进程有效, uvicorn --reload 即两进程)。现改由本序列表统一发号:
        # AUTOINCREMENT 由 SQLite 写操作串行化保证原子性, 撞号在构造上不可能发生。
        # 播种仅在序列表为空时抬到现有两 id 空间上界之上, 幂等(存量 MAX=1006979/1006977) — 小欧 2026-10-05
        conn.execute("CREATE TABLE IF NOT EXISTS id_sequence (id INTEGER PRIMARY KEY AUTOINCREMENT)")
        conn.execute(
            "INSERT INTO id_sequence(id) "
            "SELECT MAX(m) FROM ("
            "  SELECT MAX(id) AS m FROM chat_user_message"
            "  UNION ALL SELECT MAX(ai_message_id) AS m FROM chat_tasks) "
            "WHERE NOT EXISTS (SELECT 1 FROM id_sequence)")

        # 镜像写点 W7(启动清扫 UPDATE chat_messages 崩溃残留空白AI行) 已随 chat_messages 表退役整体移除 — 小欧 2026-08-27

        # v2.0: 旧 execution_steps 列退役(结构迁移已前移至索引之前执行) — 小欧 2026-08-19

        # 记忆二期落库(幂等): 表/双 FTS/触发器; 重复启动只补缺不重建 — 小欧 2026-11-30
        _init_memory_tables(conn)


def _init_memory_tables(conn: sqlite3.Connection) -> None:
    """幂等建记忆二期表、双 FTS 与同步触发器；新表首建时 rebuild FTS 同步存量行。

    全部 CREATE ... IF NOT EXISTS；随后 PRAGMA table_info 逐列补缺，保证旧库升级与重复启动
    都不报错、列集合不变。scope_ref 强制 NOT NULL DEFAULT ''，避免 SQLite 的 UNIQUE 不约束
    NULL 导致同 hash 条目重复插入、去重与冲突消解整体失效 — 小欧 2026-11-30
    """
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS memory_items (
          mem_handle    TEXT PRIMARY KEY,
          scope         TEXT NOT NULL,
          scope_ref     TEXT NOT NULL DEFAULT '',
          kind          TEXT NOT NULL,
          subject       TEXT,
          title         TEXT NOT NULL,
          content       TEXT NOT NULL,
          structured    TEXT DEFAULT '{}',
          source_type   TEXT NOT NULL,
          source_ref    TEXT NOT NULL,
          confidence    REAL NOT NULL,
          importance    REAL NOT NULL,
          valid_from    TEXT,
          valid_to      TEXT,
          recorded_at   TEXT NOT NULL,
          superseded_by TEXT,
          status        TEXT NOT NULL,
          last_used_at  TEXT,
          use_count     INTEGER DEFAULT 0,
          content_hash  TEXT NOT NULL,
          UNIQUE(scope, scope_ref, kind, content_hash)
        );
        CREATE INDEX IF NOT EXISTS idx_mem_scope   ON memory_items(scope, scope_ref, status);
        CREATE INDEX IF NOT EXISTS idx_mem_subject ON memory_items(subject, status);
        CREATE INDEX IF NOT EXISTS idx_mem_kind    ON memory_items(kind, status, importance DESC);
        CREATE INDEX IF NOT EXISTS idx_mem_status  ON memory_items(status, recorded_at);

        CREATE TABLE IF NOT EXISTS memory_audit (
          id          INTEGER PRIMARY KEY AUTOINCREMENT,
          mem_handle  TEXT NOT NULL,
          action      TEXT NOT NULL,
          actor       TEXT NOT NULL,
          task_id     TEXT,
          before_json TEXT,
          after_json  TEXT,
          created_at  TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_mem_audit_task ON memory_audit(task_id, action);

        CREATE TABLE IF NOT EXISTS memory_injection_log (
          id            INTEGER PRIMARY KEY AUTOINCREMENT,
          task_id       TEXT NOT NULL,
          injected_ids  TEXT NOT NULL,
          source_task_ids TEXT NOT NULL DEFAULT '[]',
          chars_by_scope TEXT NOT NULL,
          retrieval_ms  REAL NOT NULL,
          omitted_ids   TEXT NOT NULL,
          sources       TEXT NOT NULL DEFAULT '[]',
          created_at    TEXT NOT NULL
        );
    ''')


    # 列名统一：存量库 memory_items.id / memory_audit.item_id / memory_embeddings.item_id 改名 mem_handle
    # （新库建表已是新列名，此处仅对旧库生效；表不存在时 PRAGMA 为空自动跳过）。
    for _table, _old_col in (("memory_items", "id"), ("memory_audit", "item_id"),
                             ("memory_embeddings", "item_id")):
        _cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({_table})").fetchall()}
        if _old_col in _cols and "mem_handle" not in _cols:
            conn.execute(f'ALTER TABLE {_table} RENAME COLUMN "{_old_col}" TO "mem_handle"')


    # kind 存量对齐与清理：
    # 1) 旧标识 fact → semantic；
    # 2) 情景事件/操作步骤改为实时派生、不再落库，清历史冗余行(可从 chat_tasks 实时重算)，
    #    memory_items 只保留 semantic/preference。幂等，重复启动无副作用；FTS 不含 kind 无需重建。
    conn.executescript('''
        UPDATE memory_items SET kind='semantic' WHERE kind='fact';
        DELETE FROM memory_items WHERE kind IN ('episodic', 'procedural', 'episode', 'procedure');
    ''')

    _migrate_mem_handles(conn)

    existed_tri = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_fts_tri'").fetchone()
    existed_uni = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_fts_uni'").fetchone()
    _fts_triggers = ("memory_fts_tri_ai", "memory_fts_tri_ad", "memory_fts_tri_au",
                     "memory_fts_uni_ai", "memory_fts_uni_ad", "memory_fts_uni_au")
    _existing_triggers = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name IN ("
        + ",".join("?" for _ in _fts_triggers) + ")",
        _fts_triggers).fetchone()[0]
    missing_fts_trigger = _existing_triggers < len(_fts_triggers)

    conn.executescript('''
        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts_tri USING fts5(
          title, content, subject, content='memory_items', content_rowid='rowid',
          tokenize='trigram'
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts_uni USING fts5(
          title, content, subject, content='memory_items', content_rowid='rowid',
          tokenize='unicode61'
        );

        CREATE TRIGGER IF NOT EXISTS memory_fts_tri_ai AFTER INSERT ON memory_items BEGIN
          INSERT INTO memory_fts_tri(rowid, title, content, subject)
          VALUES (new.rowid, new.title, new.content, coalesce(new.subject, ''));
        END;
        CREATE TRIGGER IF NOT EXISTS memory_fts_tri_ad AFTER DELETE ON memory_items BEGIN
          INSERT INTO memory_fts_tri(memory_fts_tri, rowid, title, content, subject)
          VALUES ('delete', old.rowid, old.title, old.content, coalesce(old.subject, ''));
        END;
        DROP TRIGGER IF EXISTS memory_fts_tri_au;
        CREATE TRIGGER IF NOT EXISTS memory_fts_tri_au AFTER UPDATE OF title, content, subject ON memory_items BEGIN
          INSERT INTO memory_fts_tri(memory_fts_tri, rowid, title, content, subject)
          VALUES ('delete', old.rowid, old.title, old.content, coalesce(old.subject, ''));
          INSERT INTO memory_fts_tri(rowid, title, content, subject)
          VALUES (new.rowid, new.title, new.content, coalesce(new.subject, ''));
        END;

        CREATE TRIGGER IF NOT EXISTS memory_fts_uni_ai AFTER INSERT ON memory_items BEGIN
          INSERT INTO memory_fts_uni(rowid, title, content, subject)
          VALUES (new.rowid, new.title, new.content, coalesce(new.subject, ''));
        END;
        CREATE TRIGGER IF NOT EXISTS memory_fts_uni_ad AFTER DELETE ON memory_items BEGIN
          INSERT INTO memory_fts_uni(memory_fts_uni, rowid, title, content, subject)
          VALUES ('delete', old.rowid, old.title, old.content, coalesce(old.subject, ''));
        END;
        DROP TRIGGER IF EXISTS memory_fts_uni_au;
        CREATE TRIGGER IF NOT EXISTS memory_fts_uni_au AFTER UPDATE OF title, content, subject ON memory_items BEGIN
          INSERT INTO memory_fts_uni(memory_fts_uni, rowid, title, content, subject)
          VALUES ('delete', old.rowid, old.title, old.content, coalesce(old.subject, ''));
          INSERT INTO memory_fts_uni(rowid, title, content, subject)
          VALUES (new.rowid, new.title, new.content, coalesce(new.subject, ''));
        END;
    ''')

    for col, col_type in (
        ("subject", "TEXT"), ("structured", "TEXT DEFAULT '{}'"),
        ("valid_from", "TEXT"), ("valid_to", "TEXT"), ("superseded_by", "TEXT"),
        ("last_used_at", "TEXT"), ("use_count", "INTEGER DEFAULT 0"),
    ):
        _ensure_column(conn, "memory_items", col, col_type)
    _ensure_column(conn, "memory_injection_log", "sources", "TEXT NOT NULL DEFAULT '[]'")
    _ensure_column(conn, "memory_injection_log", "source_task_ids", "TEXT NOT NULL DEFAULT '[]'")
    # 禁止 backward：采纳结论唯一真源 = memory_audit，移除 memory_injection_log.accepted 死列。
    _drop_column(conn, "memory_injection_log", "accepted")

    if not existed_tri or missing_fts_trigger:
        conn.execute("INSERT INTO memory_fts_tri(memory_fts_tri) VALUES('rebuild')")
    if not existed_uni or missing_fts_trigger:
        conn.execute("INSERT INTO memory_fts_uni(memory_fts_uni) VALUES('rebuild')")


def _migrate_mem_handles(conn: sqlite3.Connection) -> None:
    """一次性把旧随机 id(如 mem_<hex>) 重算为语义句柄 <kind前缀>-<slug>，并级联同步全部 id 引用。

    幂等：仅处理非语义前缀 id，已是 <fact|pref|epi|proc>- 的跳过，重复启动零变更；mapping 为空即早退，
    后续级联扫描只在首次迁移发生，稳态启动恒定开销。逐条「生成即 UPDATE」使 _build_mem_handle 查表能看到
    已落地新 id、避免同批撞车;改 id 不触发 FTS(触发器仅 OF title/content/subject)，external-content 以
    rowid 关联也不受 id 变化影响。级联覆盖 superseded_by、structured.revises、memory_audit.mem_handle 与其
    before/after 快照的 id/superseded_by、注入日志 injected_ids/omitted_ids、向量表 memory_embeddings.mem_handle
    （仅在向量表存在时处理，增强关闭态库内无此表），确保全库无指向旧 id 的悬空引用。
    """
    from app.services.memory.store import KIND_HANDLE_PREFIX, _build_mem_handle

    semantic_prefixes = tuple(f"{p}-" for p in KIND_HANDLE_PREFIX.values())
    rows = conn.execute("SELECT mem_handle, kind, title, content FROM memory_items").fetchall()
    mapping: dict = {}
    for row in rows:
        old_handle = row["mem_handle"]
        if old_handle.startswith(semantic_prefixes):
            continue
        new_handle = _build_mem_handle(conn, row["kind"], row["title"], row["content"])
        conn.execute("UPDATE memory_items SET mem_handle=? WHERE mem_handle=?", (new_handle, old_handle))
        mapping[old_handle] = new_handle
    if not mapping:
        return

    # 向量表按需建（enhance 开关控制），关闭态库内无此表，先探存在再级联。
    has_mem_emb = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memory_embeddings'"
    ).fetchone() is not None

    # structured.revises：修正候选指向的被修正旧条目 id，随主键同迁。
    for row in conn.execute(
            "SELECT mem_handle, structured FROM memory_items WHERE structured LIKE '%revises%'"
    ).fetchall():
        try:
            data = _json.loads(row["structured"] or "{}")
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get("revises") in mapping:
            data["revises"] = mapping[data["revises"]]
            conn.execute("UPDATE memory_items SET structured=? WHERE mem_handle=?",
                         (_json.dumps(data, ensure_ascii=False), row["mem_handle"]))

    for old_handle, new_handle in mapping.items():
        conn.execute("UPDATE memory_items SET superseded_by=? WHERE superseded_by=?",
                     (new_handle, old_handle))
        conn.execute("UPDATE memory_audit SET mem_handle=? WHERE mem_handle=?",
                     (new_handle, old_handle))
        if has_mem_emb:
            conn.execute("UPDATE memory_embeddings SET mem_handle=? WHERE mem_handle=?",
                         (new_handle, old_handle))

    # 审计快照的 mem_handle/id/superseded_by 字段同迁，避免快照与 mem_handle 列指向割裂。
    for row in conn.execute(
            "SELECT id, before_json, after_json FROM memory_audit").fetchall():
        patch: dict = {}
        for col in ("before_json", "after_json"):
            try:
                snap = _json.loads(row[col] or "")
            except (ValueError, TypeError):
                continue
            if not isinstance(snap, dict):
                continue
            changed = False
            for key in ("id", "mem_handle", "superseded_by"):
                if snap.get(key) in mapping:
                    snap[key] = mapping[snap[key]]
                    changed = True
            if changed:
                patch[col] = _json.dumps(snap, ensure_ascii=False)
        if patch:
            assigns = ", ".join(f"{col}=?" for col in patch)
            conn.execute(f"UPDATE memory_audit SET {assigns} WHERE id=?",
                         (*patch.values(), row["id"]))

    for row in conn.execute(
            "SELECT id, injected_ids, omitted_ids FROM memory_injection_log").fetchall():
        patch = {}
        for col in ("injected_ids", "omitted_ids"):
            try:
                ids = _json.loads(row[col] or "[]")
            except (ValueError, TypeError):
                continue
            if not isinstance(ids, list):
                continue
            remapped = [mapping.get(x, x) for x in ids]
            if remapped != ids:
                patch[col] = _json.dumps(remapped, ensure_ascii=False)
        if patch:
            assigns = ", ".join(f"{col}=?" for col in patch)
            conn.execute(f"UPDATE memory_injection_log SET {assigns} WHERE id=?",
                         (*patch.values(), row["id"]))


def init_operations_db(get_conn):
    """初始化操作数据库（文件操作域）
    历史遗留说明(12.2-Q8): 老 operations.db 中 file_operations 时间列为 TEXT(本地ISO无Z)、
    timers 表时间列为 TIMESTAMP(实存本地ISO TEXT, NUMERIC亲和) — 类型混用为历史遗留,
    SQLite 不支持 ALTER COLUMN 故老列不动; 新库一律 TEXT。— 小欧 2026-08-21 (12.2-Q7 拆分)"""
    with get_conn("operations") as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS file_operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_id TEXT UNIQUE NOT NULL,
                task_id TEXT NOT NULL,
                operation_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                source_path TEXT,
                destination_path TEXT,
                backup_path TEXT,
                backup_expires_at TEXT,  -- 本地ISO无Z
                file_size INTEGER,
                file_hash TEXT,
                is_directory BOOLEAN DEFAULT 0,
                file_extension TEXT,
                duration_ms INTEGER,
                space_impact_bytes INTEGER,
                metadata TEXT DEFAULT '{}',
                error_message TEXT,
                created_at TEXT,  -- 本地ISO无Z
                executed_at TEXT,  -- 本地ISO无Z
                rolled_back_at TEXT,  -- 本地ISO无Z
                sequence_number INTEGER DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_operations_session ON file_operations(task_id);
            CREATE INDEX IF NOT EXISTS idx_operations_created ON file_operations(created_at);
        ''')


def init_timers_db(get_conn):
    """初始化定时器数据库（独立域）— 12.2-Q7 新增 — 小欧 2026-08-21
    2026-11-25 商量 - timers 表加 session_id 列(触发时在该会话创建/续跑任务, 空串=无会话上下文的老行为)"""
    with get_conn("timers") as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS timers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timer_id TEXT UNIQUE NOT NULL,
                delay REAL NOT NULL,
                callback TEXT NOT NULL DEFAULT '',
                session_id TEXT NOT NULL DEFAULT '',  -- 发起会话(本地ISO同口径TEXT); 触发时在此会话建任务 — 商量 2026-11-25
                created_at TEXT NOT NULL,   -- 本地ISO无Z (12.2-Q8: 新表一律TEXT)
                trigger_at TEXT NOT NULL,   -- 本地ISO无Z (12.2-Q8)
                triggered_at TEXT,          -- 本地ISO无Z (12.2-Q8)
                status TEXT NOT NULL DEFAULT 'active'
            );
        ''')
        # 旧库幂等补列(新库 CREATE 已含, _ensure_column 只 ADD 缺列) — 商量 2026-11-25
        _ensure_column(conn, "timers", "session_id", "TEXT NOT NULL DEFAULT ''")


def init_task_tracker_db(get_conn):
    """初始化 Task 追踪数据库"""
    with get_conn("task_tracker") as conn:
        # ==========================================================================
        # task_tracker 迁移：旧 operations 表改名为 task_operations（命名正名） — 小欧 2026-07-16
        # 目标：把含糊的 operations 表正名为 task_operations（任务步骤统一记录），与
        #       operations.db 内的 file_operations 区分，消除"双轨/多套 ID"混乱。
        # 为什么需要幂等处理半残状态：
        #   - 旧库首次启动会先 CREATE TABLE IF NOT EXISTS task_operations（空表），
        #     再 ALTER RENAME operations→task_operations 失败 → 留下"operations + 空 task_operations"残表；
        #   - 再次启动时 RENAME 撞名（already another table with name task_operations），后端起不来。
        # 处理逻辑：
        #   [查] 先查 _has_ops / _has_task_ops 两个表是否并存；
        #   [清] 若并存（半残）→ DROP 空 task_operations（半残态必为空表，DROP 安全不丢数据）；
        #   [迁] ALTER operations RENAME TO task_operations（保留旧历史数据）；
        #   [兜底] 末尾 CREATE TABLE IF NOT EXISTS 覆盖新库/已迁移库，幂等自愈。
        # 原理：DROP 空残表 + RENAME 使迁移在任何状态都收敛到唯一 task_operations，不丢历史、不撞名。
        # ==========================================================================
        _has_ops = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='operations'"
        ).fetchone()
        _has_task_ops = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='task_operations'"
        ).fetchone()
        if _has_ops:
            if _has_task_ops:
                conn.execute("DROP TABLE IF EXISTS task_operations")  # 半残: 清掉空/旧的 task_operations, 小欧 2026-07-16
            conn.execute("ALTER TABLE operations RENAME TO task_operations")
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS tasks (
                task_id          TEXT PRIMARY KEY,
                intent           TEXT NOT NULL DEFAULT '',
                agent_id         TEXT NOT NULL,
                task_description TEXT NOT NULL,
                status           TEXT NOT NULL DEFAULT 'executing',
                total_operations INTEGER DEFAULT 0,
                success_count    INTEGER DEFAULT 0,
                failed_count     INTEGER DEFAULT 0,
                rolled_back_count INTEGER DEFAULT 0,
                report_generated INTEGER DEFAULT 0,
                report_path      TEXT,
                created_at       TEXT,  -- 本地ISO无Z
                completed_at     TEXT   -- 本地ISO无Z
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at);

            CREATE TABLE IF NOT EXISTS task_operations (
                operation_id     TEXT PRIMARY KEY,
                task_id          TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
                intent           TEXT NOT NULL DEFAULT '',
                operation_type   TEXT NOT NULL,
                status           TEXT NOT NULL DEFAULT 'pending',
                source_path      TEXT,
                destination_path TEXT,
                backup_path      TEXT,
                file_size        INTEGER DEFAULT 0,
                file_hash        TEXT,
                sequence_number  INTEGER NOT NULL DEFAULT 0,
                details          TEXT,
                error            TEXT,
                created_at       TEXT  -- 本地ISO无Z
            );

            CREATE INDEX IF NOT EXISTS idx_ops_task ON task_operations(task_id);
                CREATE INDEX IF NOT EXISTS idx_ops_seq  ON task_operations(task_id, sequence_number);
            ''')

        # 阶段3(chat_messages表退役): 建表DDL/列补齐/索引已全部移除, 此处真实删除该表。
        # 时序保障: 本 DROP 位于 init_chat_db 内所有 migrate(含 migrate_v2_chat_restructure 历史数据
        # 回灌 chat_user_message/chat_tasks)与索引创建之后, 旧库 chat_messages 历史数据已被结构化表承载后再删,
        # 不丢数据; 运行时已零读 chat_messages(阶段1/2 验证)。 — 小欧 2026-08-27
        conn.execute("DROP TABLE IF EXISTS chat_messages")


_ATTACHMENTS_LEDGER_DDL = """
CREATE TABLE attachments (
    id             TEXT PRIMARY KEY,
    session_id     TEXT,
    original_name  TEXT NOT NULL,
    stored_path    TEXT NOT NULL,
    mime           TEXT NOT NULL,
    size           INTEGER NOT NULL,
    sha256         TEXT NOT NULL,
    kind           TEXT NOT NULL,
    extract_status TEXT NOT NULL DEFAULT 'none',
    extract_chars  INTEGER NOT NULL DEFAULT 0,
    source_path    TEXT,
    source_task_id TEXT,
    created_at     TEXT NOT NULL,
    scope          TEXT NOT NULL DEFAULT 'session',
    last_used_at   TEXT,
    use_count      INTEGER NOT NULL DEFAULT 0
)
"""

_ATTACHMENT_INDEXES = (
    "idx_attachments_session",
    "idx_attachments_source_task",
    "idx_attachments_dedup",
    "ux_attachments_global_sha",
    "idx_attachments_scope_used",
)


def _migrate_attachments_ledger(conn: sqlite3.Connection) -> None:
    """附件表升格资产台账（幂等重建）— 小欧-2026-11-07

    为何必须重建而非 ALTER: 存量表的 `session_id NOT NULL`、`FOREIGN KEY ... ON DELETE CASCADE`、
    表级 `UNIQUE(session_id, sha256)` 三者在 SQLite 均无法 ALTER 去除；而 promote 要求
    「同 sha 的 global 行与 session 行并存」且全局资产不随来源会话删除。
    重建后唯一性由两个部分索引承担（见 _create_attachment_indexes），global 行 session_id 为 NULL。
    """
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='attachments'"
    ).fetchone()
    if not row:
        return
    ddl = (row["sql"] or "").upper()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(attachments)")}
    if "scope" in cols and "REFERENCES CHAT_SESSIONS" not in ddl:
        return
    logger.info("[db] attachments 升格资产台账: 重建表(去会话外键 + 补 scope/last_used_at/use_count)")
    for idx in _ATTACHMENT_INDEXES:
        conn.execute(f"DROP INDEX IF EXISTS {idx}")
    conn.execute("ALTER TABLE attachments RENAME TO attachments_legacy")
    conn.execute(_ATTACHMENTS_LEDGER_DDL)
    target = ["id", "session_id", "original_name", "stored_path", "mime", "size",
              "sha256", "kind", "extract_status", "extract_chars", "source_path",
              "source_task_id", "created_at", "scope", "last_used_at", "use_count"]
    exprs = [c if c in cols else
             ("'session'" if c == "scope" else "0" if c == "use_count" else "NULL")
             for c in target]
    conn.execute(
        f"INSERT INTO attachments ({', '.join(target)}) "
        f"SELECT {', '.join(exprs)} FROM attachments_legacy"
    )
    conn.execute("DROP TABLE attachments_legacy")


def _create_attachment_indexes(conn: sqlite3.Connection) -> None:
    """附件台账索引（幂等）：部分唯一索引允许同 sha 的 session 行与 global 行并存 — 小欧-2026-11-07"""
    conn.execute("CREATE INDEX IF NOT EXISTS idx_attachments_session ON attachments(session_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_attachments_source_task ON attachments(source_task_id)")
    for name, sql, keys, scope in (
        ("idx_attachments_dedup",
         "CREATE UNIQUE INDEX IF NOT EXISTS idx_attachments_dedup "
         "ON attachments(session_id, sha256) WHERE scope = 'session'",
         "session_id, sha256", "scope = 'session'"),
        ("ux_attachments_global_sha",
         "CREATE UNIQUE INDEX IF NOT EXISTS ux_attachments_global_sha "
         "ON attachments(sha256) WHERE scope = 'global'",
         "sha256", "scope = 'global'"),
    ):
        try:
            conn.execute(sql)
        except sqlite3.IntegrityError:
            # 历史并发产物可能同键多行: 每组保留最早一条再重建, 幂等
            logger.warning(f"[db] {name} 存在重复行, 保留最早一条后重建")
            conn.execute(
                "DELETE FROM attachments WHERE id NOT IN ("
                "  SELECT id FROM ("
                f"    SELECT id, ROW_NUMBER() OVER (PARTITION BY {keys}"
                "      ORDER BY created_at ASC, id ASC) AS rn"
                f"    FROM attachments WHERE {scope}) WHERE rn = 1)"
                f" AND {scope}")
            conn.execute(sql)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_attachments_scope_used "
        "ON attachments(scope, last_used_at DESC)")


def _drop_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    """删除已废弃字段（禁止 backward 兼容，移除死列）；列不存在或库不支持时安全跳过。"""
    try:
        col_names = {r["name"].lower() for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column.lower() not in col_names:
            return False
        conn.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        logger.info(f"Dropped column {column} from table {table}")
        return True
    except Exception as e:  # noqa: BLE001 - 旧 SQLite 不支持 DROP COLUMN 或迁移失败不阻断启动
        logger.warning(f"Drop column failed [{table}.{column}]: {e}")
        return False


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> bool:
    """确保字段存在(添加异常处理,失败不中断init)。返回 True=本次新加(可做一次性迁移门控) — 小欧 2026-10-31"""
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
        col_names = {row["name"].lower() for row in rows}
        if column.lower() not in col_names:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            logger.info(f"Added column {column} to table {table}")
            return True
    except Exception as e:
        logger.warning(f"Ensure column failed [{table}.{column}]: {e}")
    return False


def _verify_acc_columns(conn: sqlite3.Connection) -> None:
    """复核 11.1 token 累计列确已落库(防止 _ensure_column 隐性失败致后续 SELECT/UPDATE 隐性 OperationalError 崩溃) — 小欧 2026-08-20"""
    _checks = [("chat_tasks", "task_accumulated_tokens"), ("chat_sessions", "session_accumulated_tokens")]
    for _t, _c in _checks:
        _rows = conn.execute(f"PRAGMA table_info({_t})").fetchall()
        if _c.lower() not in {r["name"].lower() for r in _rows}:
            raise RuntimeError(f"token 累计列缺失(迁移失败): {_t}.{_c}")


def _migrate_step_type_context_rename(conn: sqlite3.Connection) -> None:
    """chat_task_steps.step_json 内 type=context_overview → history_context, 幂等(仿 _migrate_model_ref_columns 写法)

    2026-10-04 小欧 - 帧类型改名(令)的一次性数据迁移: 旧行不改则 type 旧名不在前端 META_STEP_TYPES,
    isBusinessStep 取反即误判业务步, 历史回放会渲染出未知卡片。异常降级不阻断启动(同 _migrate_model_ref_columns)。
    2026-12-04 opencode - 补 schema_migrations 一次性守卫(复用 migrate_steps 既有 _is_migration_applied/
      _mark_migration_applied): 原每次启动全表 LIKE 扫描+逐行 JSON 解析, 大库实测 44s 持写锁致并发请求
      database is locked; 迁移成功后标记, 后续启动直接跳过; 异常路径不标记避免半迁移永久跳过。
    """
    from app.services.chat.migrate_steps import (
        _is_migration_applied,
        _mark_migration_applied,
    )

    _name = "migrate_step_type_context_rename"
    try:
        if _is_migration_applied(conn, _name):
            logger.info(f"[帧类型迁移] {_name} 已执行过, 跳过")
            return
        rows = conn.execute(
            "SELECT id, step_json FROM chat_task_steps WHERE step_json LIKE '%context_overview%'"
        ).fetchall()
        for r in rows:
            try:
                data = _json.loads(r["step_json"])
            except Exception:
                continue
            if isinstance(data, dict) and data.get("type") == "context_overview":
                data["type"] = "history_context"
                conn.execute(
                    "UPDATE chat_task_steps SET step_json=? WHERE id=?",
                    (_json.dumps(data, ensure_ascii=False), r["id"]),
                )
        if rows:
            logger.info(f"[帧类型迁移] context_overview→history_context 回灌 {len(rows)} 行(其中含非该 type 的其他文本命中)")
        _mark_migration_applied(conn, _name)
    except Exception as e:
        logger.warning(f"[帧类型迁移] chat_task_steps 回灌失败(降级不阻断启动): {e}")


def _verify_model_ref_columns(conn: sqlite3.Connection) -> None:
    """复核归一 JSON 列确已落库(仿 _verify_acc_columns: 缺失显式抛出, 防写路径隐性 OperationalError 全线崩) 小欧"""
    _checks = [("chat_tasks", "sessionModel"), ("token_usage", "task_model"), ("chat_user_message", "chat_model")]
    for _t, _c in _checks:
        _rows = conn.execute(f"PRAGMA table_info({_t})").fetchall()
        if _c.lower() not in {r["name"].lower() for r in _rows}:
            raise RuntimeError(f"model 归一列缺失(迁移失败): {_t}.{_c}")


def _verify_ws_columns(conn: sqlite3.Connection) -> None:
    """复核会话工作区三标注列确已落库(仿 _verify_acc_columns 先例 fail-loud) — 小欧 2026-10-30"""
    _checks = [("workspace_property",), ("memo",), ("is_default",)]
    _rows = conn.execute("PRAGMA table_info(chat_session_workspaces)").fetchall()
    _names = {r["name"].lower() for r in _rows}
    for (_c,) in _checks:
        if _c not in _names:
            raise RuntimeError(f"会话工作区标注列缺失(迁移失败): chat_session_workspaces.{_c}")


def _backfill_ws_default_legacy(conn: sqlite3.Connection) -> None:
    """存量库一次性识别老默认目录并置 is_default=1(仅在 is_default 列本次新加时调用) — 小欧 2026-10-31

    背景(北京老陈指令"旧数据需要处理"): 老系统每个会话自动建一个默认目录
    <项目根>\\<YYYYMMDD-HHMMSS>-<会话ID前4位>, 目录名**内嵌会话ID前4位**,
    据此精确识别老默认行, 不依赖 project_root(迁移期配置未必就绪)。
    实测 342 会话: 333 个恰命中 1 条, 0 冲突; 唯一多行会话的默认目录也精确命中,
    用户目录(如 F:\\OmniAgentAs-01)不受影响。
    未命中(纯用户目录 / 老目录已被系统外删除)保持 0, 交首次 reconcile 按 [54] 规则2 补建。
    同会话命中多条(理论上仅同名前缀巧合)取最小 id(最早创建)。
    幂等/一次性由调用方"列刚加"门控保证: 不在此重复判断, 防用户删默认行后重启复活。
    """
    try:
        _rows = conn.execute(
            "SELECT id, session_id, path FROM chat_session_workspaces ORDER BY session_id, id"
        ).fetchall()
    except Exception as _e:
        logger.warning(f"[ws迁移] 读取存量工作区失败(跳过默认识别): {_e}")
        return
    _pat = re.compile(r"[\\/](\d{8})-(\d{6})-([0-9a-fA-F]{4})$")
    _by_session: dict[str, list] = {}
    for _r in _rows:
        _by_session.setdefault(_r["session_id"], []).append(_r)
    _n = 0
    for _sid, _rs in _by_session.items():
        _hits = [
            _r for _r in _rs
            if (_m := _pat.search(_r["path"]))
            and _m.group(3).casefold() == _sid[:4].casefold()
        ]
        if not _hits:
            continue
        _pick = min(_hits, key=lambda _r: _r["id"])
        _upd = conn.execute(
            "UPDATE chat_session_workspaces SET is_default = 1 WHERE id = ? AND is_default = 0",
            (_pick["id"],))
        _n += _upd.rowcount
    if _n:
        logger.info(f"[ws迁移] 存量老默认目录已识别置默认: {_n} 行")


def _migrate_model_ref_columns(conn: sqlite3.Connection) -> None:
    """归一迁移(小欧 2026-08-22 报告v1.25 6.2): 三表旧分离列旧行 → JSON(ModelRef) 单列, 幂等可重复执行。
    策略: PRAGMA 查列→缺则 ALTER 补列→旧行回灌 JSON→DROP 旧列(禁止 backward, 读写一律走新 JSON 列)。
    token_usage.model 带 NOT NULL 约束且 token_usage_insert 只写 task_model, 回灌后必须先删旧索引再 DROP 旧列;
    chat_tasks/chat_user_message 旧列回灌后由 _drop_column 清理(列不存在/旧 SQLite 不支持时安全跳过)。
    chat_tasks: provider/model/display_name → sessionModel;
    token_usage: model/provider → task_model; chat_user_message: model/provider → chat_model。"""
    # 1) chat_tasks: 三列 → sessionModel JSON
    try:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(chat_tasks)").fetchall()]
        if ("provider" in cols or "model" in cols) and "sessionModel" not in cols:
            conn.execute("ALTER TABLE chat_tasks ADD COLUMN sessionModel TEXT")
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(chat_tasks)").fetchall()]
        if "sessionModel" in cols and "provider" in cols:
            for r in conn.execute(
                    "SELECT task_id, provider, model, display_name FROM chat_tasks "
                    "WHERE sessionModel IS NULL AND (provider IS NOT NULL OR model IS NOT NULL)").fetchall():
                j = _json.dumps({"provider": r["provider"], "model": r["model"],
                                 "display_name": r["display_name"]})
                conn.execute("UPDATE chat_tasks SET sessionModel=? WHERE task_id=?", (j, r["task_id"]))
            # 回灌完成即清理旧分离列: 读写已全部走 sessionModel, 旧列成死列(禁止 backward)。
            for _legacy in ("provider", "model", "display_name"):
                _drop_column(conn, "chat_tasks", _legacy)
    except Exception as e:
        logger.warning(f"[归一迁移] chat_tasks 回灌失败(降级不阻断启动): {e}")

    # 2) token_usage: 两列 → task_model JSON
    try:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(token_usage)").fetchall()]
        if "model" in cols and "task_model" not in cols:
            conn.execute("ALTER TABLE token_usage ADD COLUMN task_model TEXT")
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(token_usage)").fetchall()]
        if "task_model" in cols and "model" in cols:
            for r in conn.execute(
                    "SELECT id, model, provider FROM token_usage "
                    "WHERE task_model IS NULL AND (model IS NOT NULL OR provider IS NOT NULL)").fetchall():
                j = _json.dumps({"provider": r["provider"], "model": r["model"]})
                conn.execute("UPDATE token_usage SET task_model=? WHERE id=?", (j, r["id"]))
            # 归一收尾(小欧 2026-08-23): 删旧 model 列 — 其 NOT NULL 约束致 token_usage_insert 只写 task_model 不写
            # model → 新行 model=NULL 触发 NOT NULL constraint failed, 全部任务落库失败; 旧 idx_token_model 为 model 裸列
            # 索引(DDL:CREATE INDEX IF NOT EXISTS 因重名跳过未替换为 json_extract), DROP 列前须先删; 故: 删旧索引 →
            # 建 json_extract 表达式索引(与 DDL:245 对齐) → ALTER DROP COLUMN model/provider(已无代码引用, 干净解约束)
            conn.execute("DROP INDEX IF EXISTS idx_token_model")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_token_model "
                "ON token_usage(json_extract(task_model,'$.provider'), json_extract(task_model,'$.model'))")
            conn.execute("ALTER TABLE token_usage DROP COLUMN model")
            if "provider" in cols:
                conn.execute("ALTER TABLE token_usage DROP COLUMN provider")
    except Exception as e:
        logger.warning(f"[归一迁移] token_usage 回灌失败(降级不阻断启动): {e}")

    # 3) chat_user_message: 两列 → chat_model JSON
    try:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(chat_user_message)").fetchall()]
        if "model" in cols and "chat_model" not in cols:
            conn.execute("ALTER TABLE chat_user_message ADD COLUMN chat_model TEXT")
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(chat_user_message)").fetchall()]
        if "chat_model" in cols and "model" in cols:
            for r in conn.execute(
                    "SELECT id, model, provider FROM chat_user_message "
                    "WHERE chat_model IS NULL AND (model IS NOT NULL OR provider IS NOT NULL)").fetchall():
                j = _json.dumps({"provider": r["provider"], "model": r["model"]})
                conn.execute("UPDATE chat_user_message SET chat_model=? WHERE id=?", (j, r["id"]))
            # 回灌完成即清理旧分离列: 读写已全部走 chat_model, 旧列成死列(禁止 backward)。
            for _legacy in ("model", "provider"):
                _drop_column(conn, "chat_user_message", _legacy)
    except Exception as e:
        logger.warning(f"[归一迁移] chat_user_message 回灌失败(降级不阻断启动): {e}")
