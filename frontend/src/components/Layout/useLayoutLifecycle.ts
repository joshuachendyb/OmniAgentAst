// 编辑历史: 2026-12-13 小欧 - SRP拆分新建: 壳层生命周期订阅两段effect自AppLayout原样迁入(逻辑零改动, 仅改导入路径); AppLayout改调用本hook — 小欧-2026-12-13
// 编辑历史: 2026-12-13 小欧 - 删 chat 心跳显式丢弃分支: 后端 _heartbeat_once 已跳过 chat(无采样不发帧), 心跳直调 store(无视图自然落空) — 小欧-2026-12-13
// 编辑历史: 2026-12-15 小欧 - 全局订阅对 task_final_summary 仅放行不弹: 失败提示移 ChatPage 本会话分支按会话+可见判定(全局弹会跨会话/后台标签误弹), 本层只保证不落入 HITL 分支 — 小欧-2026-12-15
// 编辑历史: 2026-12-22 小欧 - chat 任务终态入完成角标索引(noteChatTaskEnded): 别的会话结束也提示, 前台会话由 store 跳过 — 小欧-2026-12-22
// 编辑历史: 2026-12-22 小欧 - 会审整改: 挂载/重连/回可见对账完成角标差量(reconcileCompletions); HITL 通知页面侧回收(hitl_settled 即关, 刷新待办后关陈旧 hitl_* 常驻通知) — 小欧-2026-12-22
import { useEffect } from 'react';
import { refreshRunningTasks } from '@/features/chat/streams/runningTasksStore';
import { bgTasksStore } from '@/features/chat/streams/bgTasksStore';
import {
  addReconcileHandler,
  pokeLifecycle,
  subscribeLifecycle,
} from '@/features/chat/streams/sessionEventsStore';
import {
  addPending,
  getHitlPendingSnapshot,
  refreshHitlPending,
  removePending,
} from '@/features/chat/streams/hitlPendingStore';
import {
  noteChatTaskEnded,
  reconcileCompletions,
} from '@/features/chat/streams/sessionCompletionStore';
import {
  closePushNotification,
  closeStaleHitlNotifications,
} from '@/features/chat/services/pushNotifications';

/** 待办权威刷新后回收不再待办的 HITL 常驻通知(应用内处理后 toast 不残留) — 小欧-2026-12-22 */
function syncHitlNotifications(): void {
  void refreshHitlPending().then(() => {
    const keep = new Set(getHitlPendingSnapshot().map((x) => x.hitl_id));
    void closeStaleHitlNotifications(keep);
  });
}

/**
 * 壳层生命周期订阅 — 小欧-2026-12-13
 *
 * 挂载/聚焦/可见性对账 + 生命周期事件流订阅(含心跳分流、HITL 角标索引、重连对账、失联巡检)。
 * 自 AppLayout 拆出, 逻辑与注释原样保留(拆分规则: 只搬运不重写)。
 */
export function useLayoutLifecycle(): void {
  // 2026-11-03 小欧 - 后端在跑任务对齐: 内存表只记"本页见过什么", 刷新即空, 真值只在后端。
  //   挂载/窗口聚焦/标签页可见各拉一次(单飞去重, 不轮询), 拉不到保留上次结果, 不闪成 0。
  useEffect(() => {
    void refreshRunningTasks();
    // 2026-11-24 商量 - HITL 待处理项同样需要"首次加载"真相源: 信封只管变化, 存量靠这一次查询
    syncHitlNotifications();
    void reconcileCompletions(); // 整页重开/断线期间错过的会话终态补记 — 小欧-2026-12-22
    const onVisible = () => {
      if (document.visibilityState === 'visible') {
        void refreshRunningTasks();
        syncHitlNotifications(); // 切回可见即对账: 后台标签页期间可能丢了信封
        void reconcileCompletions();
        pokeLifecycle(); // 2026-11-24 商量: 后台标签页定时器被节流, 切回即复核事件流连接健康
      }
    };
    window.addEventListener('focus', onVisible);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.removeEventListener('focus', onVisible);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);
  // 2026-11-24 商量 - 生命周期事件流(壳层订阅): 顶栏"在跑任务"不再只靠挂载/聚焦/可见性触发。
  //   任何会话有任务起停/状态变更即即时刷新, 覆盖"人在历史页/文件页, 感知不到别的会话新任务"的缺口。
  //   会话页另有自己的订阅(接流), 两者共享同一条 SSE 连接(store 引用计数, 全站仍只 1 条)。
  useEffect(() => {
    const unsubscribe = subscribeLifecycle((ev) => {
      // 运行期心跳不进 applyEvent(那是生命周期); 后台任务心跳落运行期字段。后端只对有采样
      // 回调的 kind 发心跳(chat 不发), store 内按视图存在性落空, 不再在此设 chat 丢弃分支 — 小欧-2026-12-13
      if (ev.type === 'task_heartbeat') {
        bgTasksStore.applyHeartbeat(ev);
        return;
      }
      if (ev.type === 'task_final_summary') {
        // 失败提示在本会话页(ChatPage)按会话+可见判定后弹, 全局层不弹(防跨会话/后台标签误弹; 事件不落库无回放面)
        return;
      }
      if (
        ev.type === 'task_started' ||
        ev.type === 'task_ended' ||
        ev.type === 'task_status_changed'
      ) {
        // 2026-12-05 小欧 - 按 kind 分流: 后台任务进 bgTasksStore(胶囊), chat 才刷新在跑任务
        const kind = (ev.data as { kind?: string }).kind ?? 'chat';
        if (kind !== 'chat') {
          bgTasksStore.applyEvent(ev);
          // 未知终态(开始事件被丢)应用侧不建占位, 靠快照对账补齐; 非会话页也须在此触发, 否则终态永不显 — 小欧-2026-12-07
          if (ev.type === 'task_ended') void bgTasksStore.reconcile();
          return;
        }
        if (ev.type === 'task_ended') noteChatTaskEnded(ev); // 记入顶栏完成角标(前台会话 store 自跳过) — 小欧-2026-12-22
        void refreshRunningTasks(); // 单飞去重, 多事件叠加也只会发一次请求
        return;
      }
      // 2026-11-24 商量 - HITL 待处理项: 信封只带 id+定位, 存进索引即可; 弹窗详情由会话页内容流给出
      const d = ev.data as {
        task_id?: unknown;
        payload?: unknown;
      };
      const p = (d.payload ?? {}) as {
        hitl_id?: unknown;
        hitl_kind?: unknown;
        tool_name?: unknown;
        path?: unknown;
        paths?: unknown;
        count?: unknown;
      };
      const hitlId = typeof p.hitl_id === 'string' ? p.hitl_id : '';
      if (ev.type === 'hitl_pending' && hitlId) {
        addPending(
          hitlId,
          p.hitl_kind === 'question' ? 'question' : 'confirm',
          typeof d.task_id === 'string' ? d.task_id : '',
          ev.session_id,
          {
            toolName: typeof p.tool_name === 'string' ? p.tool_name : '',
            path: typeof p.path === 'string' ? p.path : '',
            paths: Array.isArray(p.paths)
              ? p.paths.filter((x): x is string => typeof x === 'string')
              : undefined,
            count: typeof p.count === 'number' ? p.count : undefined,
          }
        );
      } else if (ev.type === 'hitl_settled' && hitlId) {
        removePending(hitlId); // 任一端处理即收敛, 其余端角标同步消失
        void closePushNotification(`hitl_${hitlId}`); // 应用内已处理, 回收常驻通知 — 小欧-2026-12-22
      }
    });
    // 重连成功后对账: 断线期间丢的信封无法补, 只能靠权威快照重建
    const removeReconcile = addReconcileHandler(() => {
      syncHitlNotifications();
      void reconcileCompletions(); // 断线重连补记离开期间会话终态 — 小欧-2026-12-22
      void bgTasksStore.reconcile(); // 后台任务全量快照(非会话页也能收敛) — 小欧-2026-12-05
    });
    void bgTasksStore.reconcile(); // 壳层挂载首轮对账 — 小欧-2026-12-05
    // 运行期失联巡检: 5s 一拍, 通道健康且任务缺心跳 K 拍则灰化(通道断不误标) — 小欧-2026-12-07
    const staleTimer = window.setInterval(
      () => bgTasksStore.sweepStale(),
      5000
    );
    return () => {
      window.clearInterval(staleTimer);
      removeReconcile();
      unsubscribe();
    };
  }, []);
}
