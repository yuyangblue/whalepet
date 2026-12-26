(function () {
  'use strict';

  // v130：独立聊天窗口。main.py 用 index.html?mode=chat 建第二个普通窗口，
  // 同一个页面、同一套逻辑，只是把桌宠那半收起来。WIN_TAG 让原生侧知道
  // 这句话是哪个窗口问的，流式/工具结果就回给哪个窗口。
  /* v237：静态数据表已抽到 data.js */
  const { DOMAIN_PATHS, PRESETS, WEAR_PARTS, THEME_DOTS, WEAR_SHORT, THEMES, HAPPY_EXP, IDLE_EXP, SAD_EXP, EMOTES, EXP_SHORT, ACTS, IDLE_SHOWS, TALKS, AFF_LEVELS, TAP_POOL, WX_NAME, WX_MAP } = window.WP_DATA;
  const CHAT_ONLY = /(?:\?|&)mode=chat(?:&|$)/.test(location.search);
  const WIN_TAG = CHAT_ONLY ? 'chat' : 'pet';

  // 更新清单：放在 GitHub 仓库里，外面用 raw 直链；发新版只改这一个 json。
  // 用户改过就用自己的地址，没改过就走这里。
  const UPD_DEFAULT = 'https://raw.githubusercontent.com/yuyangblue/whalepet/main/latest.json';

  /* v207 S5：空态小鲸鱼内联插画。颜色全部走 CSS 变量，无图片/CDN 请求；
     kind=todo 清单勾 / course 课表日历 / ck 打卡徽章。仅静态空态使用。 */
  function wpEmptyArt(kind) {
    const k = (kind === 'course' || kind === 'ck') ? kind : 'todo';
    let mark;
    if (k === 'course') {
      mark = '<rect x="94" y="50" width="25" height="22" rx="4.5" fill="#fff" stroke="var(--c-line)" stroke-width="2"/>'
        + '<path d="M94 57h25" stroke="var(--c-primary)" stroke-width="2.4"/>'
        + '<path d="M100 47.5V52M113 47.5V52" stroke="var(--c-primary)" stroke-width="2.4" stroke-linecap="round"/>'
        + '<circle cx="101" cy="63" r="1.7" fill="var(--c-primary)"/>'
        + '<circle cx="107" cy="63" r="1.7" fill="var(--c-primary)" opacity=".55"/>'
        + '<circle cx="113" cy="63" r="1.7" fill="var(--c-accent)"/>'
        + '<circle cx="101" cy="68" r="1.7" fill="var(--c-primary)" opacity=".4"/>'
        + '<circle cx="107" cy="68" r="1.7" fill="var(--c-primary)" opacity=".4"/>';
    } else if (k === 'ck') {
      mark = '<circle cx="107" cy="61" r="12" fill="#fff" stroke="var(--c-line)" stroke-width="2"/>'
        + '<path d="M101 61.5l4 4 8-9" fill="none" stroke="var(--c-ok)" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>';
    } else {
      mark = '<rect x="93" y="50" width="27" height="22" rx="4.5" fill="#fff" stroke="var(--c-line)" stroke-width="2"/>'
        + '<path d="M98.5 57.5l2.2 2.2 3.8-4" fill="none" stroke="var(--c-ok)" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
        + '<path d="M108 57.5h8M98.5 64h17M98.5 68.5h12" stroke="var(--c-ink)" stroke-opacity=".18" stroke-width="2" stroke-linecap="round"/>';
    }
    return '<svg class="wp-empty-art" viewBox="0 0 128 88" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
      + '<circle cx="22" cy="22" r="3" fill="var(--c-sky)" opacity=".55"/>'
      + '<circle cx="32" cy="14" r="2" fill="var(--c-accent)" opacity=".55"/>'
      + '<circle cx="113" cy="22" r="2.4" fill="var(--c-sky)" opacity=".5"/>'
      + '<path d="M73 23c-2-4 2-5 0-9M80 22c0-4 4-4 3-8" stroke="var(--c-sky)" stroke-width="2.4" stroke-linecap="round"/>'
      + '<path d="M38 47c-9-8-16-9-21-6 4 5 4 9 0 14 6 3 13 1 21-5z" fill="var(--c-sky)" stroke="var(--c-primary-d)" stroke-opacity=".4" stroke-width="2" stroke-linejoin="round"/>'
      + '<ellipse cx="66" cy="47" rx="31" ry="21" fill="var(--c-sky)" stroke="var(--c-primary-d)" stroke-opacity=".4" stroke-width="2"/>'
      + '<ellipse cx="70" cy="55" rx="20" ry="11" fill="#fff" opacity=".85"/>'
      + '<path d="M56 58c-5 3-6 8-3 10 5-1 8-4 9-8z" fill="var(--c-primary)" opacity=".5"/>'
      + '<ellipse cx="89" cy="50" rx="4.2" ry="2.5" fill="var(--c-accent)" opacity=".65"/>'
      + '<circle cx="84" cy="42" r="3.3" fill="var(--c-ink)"/><circle cx="85.2" cy="40.8" r="1.1" fill="#fff"/>'
      + '<path d="M84 49q3.5 3 7 0" stroke="var(--c-ink)" stroke-width="2" stroke-linecap="round"/>'
      + mark + '</svg>';
  }
  window.__wpEmptyArt = wpEmptyArt;   // 验收/调试钩子（与 __notifyState 同例）

  // 启动阶段异常直接显示在界面上，不必开控制台
  function showErr(msg) {
    let d = document.getElementById('__err');
    if (!d) {
      d = document.createElement('div');
      d.id = '__err';
      d.style.cssText = 'position:fixed;left:6px;top:6px;right:6px;z-index:999;background:#fff3f3;'
        + 'border:1px solid #e0a0a0;color:#a33;font:10px/1.5 monospace;padding:5px 7px;'
        + 'border-radius:6px;white-space:pre-wrap;max-height:80px;overflow:auto';
      document.body.appendChild(d);
    }
    d.textContent = String(msg).slice(0, 400);
  }
  window.addEventListener('error', e => showErr('ERR ' + e.message + ' @' + (e.filename || '').split('/').pop() + ':' + e.lineno));
  window.addEventListener('unhandledrejection', e => {
    const r = e.reason;
    showErr('REJ ' + ((r && (r.stack || r.message)) || r));
  });

  /* ================= 存储 =================
     localStorage 按 origin（协议+域名+端口）隔离，早先服务器用随机端口，
     每次重启 origin 都不同 → 待办全部「消失」。现在：
       1) main.py 用固定端口；
       2) 同时把 DB 同步到 %APPDATA%/WhalePet/data.json（第二重保险）。
     页面启动优先读 Python 侧文件，读不到再退回 localStorage。 */
  const KEY = 'whalepet.v1';
  // 记忆常量必须早于 normalizeDB：它初始化时会调 memNorm
  const MEM_MAX = 80;
  const MEM_RECALL_N = 4;
  const MEM_CORE_MAX = 260;
  const MEM_KINDS = ['fact', 'preference', 'episode', 'promise', 'legacy'];
  let DB = loadDB();
  let nativeDataReady = false;

  function normalizeDB(d) {
    d = d || {};
    d.dues = d.dues || [];
    d.todos = d.todos || [];
    d.mistakes = Array.isArray(d.mistakes) ? d.mistakes : [];   // v153：错题本 {id,subject,text,why,stage,next,hits,at}
    d.history = d.history || [];
    d.checkins = d.checkins || {};
    d.skin = d.skin || 'default';
    d.wear = d.wear || {};      // 自由搭配：{ eye:'圆眼镜', head:['兔兔贴纸','头箍'], ... }
    d.theme = d.theme || '';    // 配色主题名（空 = 原色），走 ColorMatrixFilter
    d.uiTheme = d.uiTheme === 'dark' ? 'dark' : 'light'; // v242：界面深浅色（全局、跨窗口）
    d.greet = (d.greet && typeof d.greet === 'object') ? d.greet : {};
    if (typeof d.greet.morning !== 'boolean') d.greet.morning = true;
    if (typeof d.greet.night !== 'boolean') d.greet.night = true;
    d.studyAsk = (d.studyAsk && typeof d.studyAsk === 'object') ? d.studyAsk : {};
    if (typeof d.studyAsk.day !== 'string') d.studyAsk.day = '';
    if (typeof d.studyAsk.done !== 'boolean') d.studyAsk.done = true;
    d.aff = d.aff || {};        // 好感度：{ v:0~100, day:'YYYY-MM-DD', gain:当日已涨, lastDay:上次互动日 }
    d.notes = d.notes || [];    // 随手记
    d.courses = d.courses || [];// 课程表
    d.week1 = d.week1 || '';    // 第 1 周周一日期，用来把「周次」换算成真实日期
    d.focus = d.focus || [];    // 专注记录 { d:'YYYY-MM-DD', min, at }
    d.focusLive = d.focusLive || {};   // v197：活跃轮次（Python 独占写，网页只读）
    d.doneDays = d.doneDays || {}; // v141：已归档的完成待办按天计数（清掉以后周报还能算）
    d.chat = d.chat || [];      // 聊天记录（窗口里只留最近 60 条，旧的在 chatOld）
    d.chatUnread = Math.max(0, Number(d.chatUnread) || 0);  // v234：桌宠新消息未读计数（红点）
    d.chatOld = Array.isArray(d.chatOld) ? d.chatOld.slice(-5000) : [];  // v142：被挤出窗口的原文，留着查和导出
    d.chatResetAt = typeof d.chatResetAt === 'string' ? d.chatResetAt : '';  // v143：清空时的时间点，早于它的消息不再合并回来
    d.chatCut = Array.isArray(d.chatCut) ? d.chatCut.slice(-500) : [];       // v166：编辑旧消息后，被截掉的 id 不再合并回来
    if (d.chatCut.length) {
      const cut = Object.create(null);
      d.chatCut.forEach(id => { if (id) cut[id] = 1; });
      d.chat = d.chat.filter(m => !(m && cut[m.id]));
      d.chatOld = d.chatOld.filter(m => !(m && cut[m.id]));
    }
    if (d.chatResetAt) {        // 清空后落盘的旧副本（另一窗还留着）读进来也要挡掉
      d.chat = keepAfterReset(d.chat, d.chatResetAt);
      d.chatOld = keepAfterReset(d.chatOld, d.chatResetAt);
    }
    if (d.chat.length > 60) {   // 老存档可能还留着 60 条以上：读进来时也搬进 chatOld，别等到下次发消息才搬
      d.chatOld = d.chatOld.concat(d.chat.slice(0, d.chat.length - 60)).slice(-5000);
      d.chat = d.chat.slice(-60);
    }
    d.rest = d.rest || {};      // 提醒开关
    d.companion = (d.companion && typeof d.companion === 'object') ? d.companion : {}; // v142：陪伴档位 / 免打扰时段
    d.chatCfg = d.chatCfg || {}; // LLM 接口配置（本机明文存储）
    d.persona = (d.persona && typeof d.persona === 'object') ? d.persona : {};  // 性格（v136）：称呼/语气/撒娇/自定义设定
    d.ctxcfg = (d.ctxcfg && typeof d.ctxcfg === 'object') ? d.ctxcfg : {};      // v138：思考模式 / 自动压缩开关
    d.ctx = (d.ctx && typeof d.ctx === 'object') ? d.ctx : {};                  // v138：压出来的前情摘要
    d.chatMemo = d.chatMemo || ''; // 旧版长期记忆（每 8 轮压成一句）；v111 起迁移进 d.mem
    d.mem = memNorm(d.mem, d.chatMemo);  // 结构化记忆：{ core, items, version, legacyMigrated }
    d.memMeta = d.memMeta && typeof d.memMeta === 'object' ? d.memMeta : {};
    d.mood = d.mood || {};       // 四维心情：joy/arousal/intimacy/trust
    d.user = d.user || {};       // 用户状态：valence/energy/distress
    d.care = d.care || {};       // 关心节流：今日次数、上次时间
    d.updUrl = d.updUrl || UPD_DEFAULT;   // 更新清单地址（默认走线上仓库，改过就用自己的）
    d.updNew = d.updNew && typeof d.updNew === 'object' ? d.updNew : {};   // 每天查到的新版本提醒
    d.digest = Array.isArray(d.digest) ? d.digest.slice(-16) : [];          // 被挤出去的旧聊天压成的编年史
    d.csView = (typeof d.csView === 'number') ? d.csView : 0;  // 课程表看哪周：0 本周 / N 第 N 周 / -1 全部
    d.sched = Array.isArray(d.sched) ? d.sched : [];           // 定时规则表（v119）：cron/once/interval
    d.schedSeeded = d.schedSeeded ? 1 : 0;                     // 老的三条提醒是否已搬进规则表
    d.inbox = Array.isArray(d.inbox) ? d.inbox.filter(m => m && m.text).slice(-40) : [];  // 外部消息信箱（v131）
    // v198：消息到达本地提醒。sysNotify 系统通知开关默认关；last 记同源合并时间，reminded 记本地已提醒台账
    d.notify = (d.notify && typeof d.notify === 'object') ? d.notify : {};
    if (typeof d.notify.sysNotify !== 'boolean') d.notify.sysNotify = false;
    d.notify.last = (d.notify.last && typeof d.notify.last === 'object') ? d.notify.last : {};
    d.notify.reminded = (d.notify.reminded && typeof d.notify.reminded === 'object') ? d.notify.reminded : {};
    d.notify.wasBlocked = !!d.notify.wasBlocked;
    // v199a：课表空态主动提醒台账。bootAt 只记本次运行；其余持久化跨天复用。
    d.remind = (d.remind && typeof d.remind === 'object') ? d.remind : {};
    d.remind.interacted = !!d.remind.interacted;
    d.remind.lastRemindAt = Number(d.remind.lastRemindAt) || 0;
    d.remind.dismissStreak = Number(d.remind.dismissStreak) || 0;
    d.remind.dismissAt = Number(d.remind.dismissAt) || 0;
    d.remind.lastImportAt = Number(d.remind.lastImportAt) || 0;
    d.imMem = (d.imMem && typeof d.imMem === 'object') ? d.imMem : {};   // v198/F7-3：IM 事实回写指纹台账
    d.schedSeedV = Number(d.schedSeedV) || 0;
    // 旧的 checkins 迁到任务 0
    if (!d.ckTasks) {
      const days = Object.keys(d.checkins).filter(k => d.checkins[k]);
      d.ckTasks = days.length
        ? [{ id: 'migrated', name: '每日打卡', days: d.checkins, since: days[0] }]
        : [];
    }
    d.ckTasks.forEach(t => { t.days = t.days || {}; t.since = t.since || Object.keys(t.days)[0] || todayKey(); });
    return d;
  }
  function msgKey(m) {
    return [m && m.role || '', m && m.at || '', m && m.text || ''].join('\u0001');
  }
  /* 时间统一按毫秒比：老存档里有的带时区（…Z）、有的是本地时分，字符串直接比会错位 */
  function atMs(v) {
    if (v && typeof v === 'object') v = v.at;
    const n = Date.parse(String(v || ''));
    return isNaN(n) ? 0 : n;
  }
  function keepAfterReset(list, reset) {
    const r = atMs(reset);
    if (!r) return list || [];
    return (list || []).filter(m => !m || !m.at || atMs(m) >= r);
  }
  /* 两个窗口各自存整份状态，合并聊天时要保留双方新增的原文。
     同一句话按 id 认：审批卡点了「允许」只是给同一 id 的条目补 done/summary，
     不能因为文本变了就当成两条（否则旧的那份还会把「允许」按钮重新画出来）。
     没有 id 的老消息退回 role|at|text 当身份。 */
  function unionMsgs(a, b) {
    const out = [], at = Object.create(null);
    const keyOf = m => (m && m.id) ? ('id:' + m.id) : msgKey(m);
    const put = m => {
      if (!m || !m.text) return;
      const k = keyOf(m), i = at[k];
      if (i === undefined) { at[k] = out.length; out.push(m); return; }
      // 同一 id 的两份：留字段更全的（补过 done/summary/think 的那份）；
      // 字段一样多时留后读到的这份——它来自当前窗口的内存状态，才是刚点完「允许」的版本
      if (Object.keys(m).length >= Object.keys(out[i]).length) out[i] = m;
    };
    (a || []).forEach(put);
    (b || []).forEach(put);
    out.sort((x, y) => atMs(x) - atMs(y));
    return out;
  }
  /* v143：独立窗写回时把 chatOld 一起并回来（原来漏了这步，归档会整段消失）。
     顺便处理「两边各发一条」的并线：并完全部原文再按最近 60 条切开。
     清空后用 chatResetAt 砍掉清空前的内容，避免合并把已清掉的旧话复活。 */
  function mergeChatHist(a, b) {
    const reset = atMs(a && a.chatResetAt) >= atMs(b && b.chatResetAt)
      ? String((a && a.chatResetAt) || '') : String((b && b.chatResetAt) || '');
    const leftOld = (a && a.chatOld) || [], leftChat = (a && a.chat) || [];
    const rightOld = (b && b.chatOld) || [], rightChat = (b && b.chat) || [];
    const cut = Array.from(new Set(((a && a.chatCut) || []).concat((b && b.chatCut) || []))).slice(-500);
    const cutSet = Object.create(null);
    cut.forEach(id => { if (id) cutSet[id] = 1; });
    let all = unionMsgs(leftOld.concat(leftChat), rightOld.concat(rightChat));
    if (cut.length) all = all.filter(m => !(m && cutSet[m.id]));
    all = keepAfterReset(all, reset);
    if (all.length > 5000) all = all.slice(-5000);
    const over = Math.max(0, all.length - 60);
    return {
      chat: all.slice(over),
      chatOld: over ? all.slice(0, over).slice(-5000) : [],
      chatResetAt: reset,
      chatCut: cut,
      total: all.length
    };
  }

  function loadDB() {
    try {
      const s = localStorage.getItem(KEY);
      if (s) return normalizeDB(JSON.parse(s));
    } catch (e) { /* ignore */ }
    return normalizeDB({ dues: [], todos: [], pin: true, collapsed: false, checkins: {}, skin: 'default' });
  }
  function dbText(obj) {
    // 投喂期间的临时食物不落盘：序列化时把手持替换回原值，
    // 否则咀嚼中崩溃/退出会把「巴菲/蛋包饭」永久写进存档。
    const src = (obj || DB) === DB && feedActive
      ? Object.assign({}, DB, { wear: Object.assign({}, DB.wear, { hand: feedPrev }) })
      : (obj || DB);
    return JSON.stringify(src);
  }
  /* 所有落盘排队走一条链：后写的状态一定最后落地，不会被更早的慢写顶回去 */
  let saveChain = Promise.resolve();
  function callSave(text) {
    const a = api();
    if (!a || typeof a.save_data !== 'function') return Promise.resolve(null);
    return new Promise(res => {
      try {
        Promise.resolve(a.save_data(text)).then(
          r => res(r),
          e => res({ ok: false, err: '保存抛错：' + ((e && e.message) || e) }));
      } catch (e) {
        res({ ok: false, err: (e && e.message) || String(e) });
      }
    });
  }
  function enqueueSave(text) {
    const p = saveChain.then(() => callSave(text));
    saveChain = p.then(() => {}, () => {});
    return p;
  }
  function saveDB() {
    // 独立聊天窗口只改聊天记录：别的字段（待办/记忆/好感）桌宠可能刚改过，
    // 不能拿开窗那一刻的快照覆盖回去，所以先并回最新的一份再写。
    if (CHAT_ONLY) {
      try {
        const cur = JSON.parse(localStorage.getItem(KEY) || 'null');
        if (cur) {
          const hist = mergeChatHist(cur, DB);
          cur.chat = hist.chat;
          cur.chatOld = hist.chatOld;
          cur.chatResetAt = hist.chatResetAt;
          cur.chatCut = hist.chatCut;
          cur.chatMemo = DB.chatMemo;
          // 这两处也能在这个窗口里改：性格面板、思考/压缩开关。不并回去就被下一条覆盖掉
          cur.persona = DB.persona;
          cur.ctxcfg = DB.ctxcfg;
          cur.ctx = DB.ctx;
          // v142：接口地址/模型也是这个窗口能改的。不并回去，保存会被开窗时的旧值盖掉
          cur.chatCfg = DB.chatCfg;
          cur.companion = DB.companion;   // 陪伴档位也在这个窗口的「外观与角色」里改
          DB = normalizeDB(cur);
        }
      } catch (e) { /* ignore */ }
    } else if (DB.chat || DB.chatOld) {
      /* v143：桌宠这边也会整份写回，若另一窗刚清空（chatResetAt 更新）而这边还留着旧副本，
         写出去就把清掉的对话又带回来了。所以写之前同样跟 localStorage 的最新一份并一次，
         清空时间点较早的一方不占上风。 */
      try {
        const cur = JSON.parse(localStorage.getItem(KEY) || 'null');
        if (cur) {
          const hist = mergeChatHist(cur, DB);
          DB.chat = hist.chat;
          DB.chatOld = hist.chatOld;
          DB.chatResetAt = hist.chatResetAt;
          DB.chatCut = hist.chatCut;
        }
      } catch (e) { /* ignore */ }
    }
    const s = dbText();
    try { localStorage.setItem(KEY, s); } catch (e) { /* ignore */ }
    // 必须等文件版数据读完再允许写盘：启动时 syncFromHost 会先 saveDB()，
    // 若这时就写，空 DB 会覆盖掉 data.json，刚读出来的待办又丢了。
    if (!nativeDataReady) return;
    const p = enqueueSave(s);
    // v185：域数据另走 Python 事务提交（data.json 只是缓存）
    commitDomains();
    // v183：领回归档里各域的版本号；旧值被业务层拦下时把权威数据拉回来
    if (p && typeof p.then === 'function') p.then(r => applySaveResult(r), () => {});
  }
  /* v183：保存结果里的域版本与「旧值被拦下」处理 */
  function applySaveResult(r) {
    if (!r || typeof r !== 'object' || CHAT_ONLY) return;
    DB.domainRev = DB.domainRev || {};
    const rv = r.revs;
    if (rv && typeof rv === 'object') {
      Object.keys(rv).forEach(k => {
        const v = Number(rv[k]) || 0;
        if (v > (Number(DB.domainRev[k]) || 0)) DB.domainRev[k] = v;
      });
    }
    /* 被拦下的旧值由 Python 主动推 __domainSync 对齐；这里绝不再发起新的
       原生调用——关窗时挂着的 js_api Promise 会把 WebView2 撞崩。 */
  }

  /* ================= v185：域写入统一交 Python 事务（domain_commit） =================
     data.json 降级为界面缓存。网页算好各域新值后，跟「上一次已提交」diff，
     只把真正变化的域交给 Python 在 SQLite 事务里落库并涨域版本。
     业务层（learn_apply）写过的域由 __domainSync 推回来，同步更新已提交标记，
     下一次 saveDB 不会把权威值再提交一遍。 */

  let _committedDomain = {};
  function seedCommittedDomains() {
    _committedDomain = {};
    Object.keys(DOMAIN_PATHS).forEach(name => {
      try { _committedDomain[name] = JSON.stringify(DOMAIN_PATHS[name]()); } catch (e) { /* ignore */ }
    });
  }
  function commitDomains() {
    if (CHAT_ONLY || !nativeDataReady) return;
    const a = api();
    if (!a || typeof a.domain_commit !== 'function') return;
    const changed = {};
    Object.keys(DOMAIN_PATHS).forEach(name => {
      let v;
      try { v = DOMAIN_PATHS[name](); } catch (e) { return; }
      const s = JSON.stringify(v);
      if (_committedDomain[name] === s) return;
      changed[name] = v;
      _committedDomain[name] = s;      // 先记下；被拒/失败时回滚，等权威推回或下次重试
    });
    const names = Object.keys(changed);
    if (!names.length) return;
    const rollback = () => names.forEach(k => { delete _committedDomain[k]; });
    const op = { op_id: 'wc:' + uid(), action: 'web_commit', domains: changed,
                 revs: Object.assign({}, DB.domainRev || {}) };
    try {
      Promise.resolve(a.domain_commit(op)).then(r => {
        if (!r || typeof r !== 'object') { rollback(); return; }
        DB.domainRev = DB.domainRev || {};
        const rv = r.revs || {};
        Object.keys(rv).forEach(k => {
          const v = Number(rv[k]) || 0;
          if (v > (Number(DB.domainRev[k]) || 0)) DB.domainRev[k] = v;
        });
        (r.stale || []).forEach(k => { delete _committedDomain[k]; });
        if (r.ok === false) rollback();
      }, rollback);
    } catch (e) { rollback(); }
  }

  /* 需要拿到结果的写盘：等原生明确成功；返回 false / 抛错 / 超时都给出可重试的原因 */
  function saveTextConfirmed(text, timeoutMs) {
    if (!nativeDataReady) return Promise.resolve({ ok: false, err: '存档还没读完，稍后再试' });
    const a = api();
    if (!a || typeof a.save_data !== 'function') {
      return Promise.resolve({ ok: false, err: '这个版本没有原生保存接口' });
    }
    const ms = timeoutMs || 5000;
    const p = enqueueSave(text);        // 排在前面那些随手保存之后，顺序不乱
    return new Promise(resolve => {
      let done = false, timer = null;
      const finish = r => { if (done) return; done = true; if (timer) clearTimeout(timer); resolve(r); };
      timer = setTimeout(() => finish({ ok: false, err: '保存超时（' + Math.round(ms / 1000) + ' 秒没有返回）' }), ms);
      p.then(r => {
        if (r === true) return finish({ ok: true });
        if (r && typeof r === 'object' && r.ok) return finish({ ok: true });
        if (r === null) return finish({ ok: false, err: '这个版本没有原生保存接口' });
        finish({ ok: false, err: (r && r.err) ? r.err : '原生保存返回了 ' + String(r) });
      });
    });
  }
  // 启动后从 Python 侧读权威数据；读完再刷新界面
  function loadNativeData() {
    const a = api();
    if (!a || !a.load_data) { nativeDataReady = true; return; }
    Promise.resolve(a.load_data()).then(s => {
      // v196：水合成功才开放写入。空串（域库也不可用）或解析失败时保持
      // nativeDataReady=false，saveDB/commitDomains/callSave 全部关闭，
      // 默认空内存态不会经自动保存覆盖 SQLite；等下次重启恢复后再写。
      if (!s) { try { a.log('native data unavailable; writes stay closed'); } catch (e) {} return; }
      try {
        const d = normalizeDB(JSON.parse(s));
        DB = d;
        nativeDataReady = true;
        seedCommittedDomains();   // v185：权威数据已在库里，启动不必再提交一遍
        localStorage.setItem(KEY, JSON.stringify(DB));
        archiveDone(false);        // 权威存档读进来后再清昨天的，别用 localStorage 的旧副本判断
        renderCalendar(); renderDue(); renderTodo(); renderCheckin(); renderMistake();
        if (typeof renderToday === 'function') renderToday();
        if (typeof renderWeekly === 'function') renderWeekly();
        applySkin();
        applyTheme();   // 配色也存在 DB 里，读回后必须重挂 CSS filter
        saveDB();   // 把读到的数据写回，确保下次仍在
        // 规则表要等权威数据落地后再种，否则会被这份 data.json 覆盖掉
        if (window.__schedBoot) window.__schedBoot();
        chatStoreBoot();   // v144：聊天原文库开起来，第一次会把 data.json 的 chat + chatOld 搬进去
        applyUiTheme();    // v242：按存档里的深浅色设置给整页打标
        bgBoot();          // v147：上次没跑完的后台任务，开机说一句
        // v197：上次退出时还在走/刚结束的那一轮，照已提交状态接着显示
        if (typeof fxSyncFromDB === 'function') fxSyncFromDB();
        const a0 = api();
        if (a0 && a0.log) a0.log('native data loaded: todos=' + DB.todos.length + ' tasks=' + DB.ckTasks.length);
      } catch (e) {
        nativeDataReady = false;
        try { a.log('native data parse failed; writes stay closed: ' + e); } catch (e2) {}
      }
    }).catch(() => { /* 读取失败：保持写入关闭 */ });
  }
  document.addEventListener('visibilitychange', () => {
    if (typeof chatMarkRead === 'function' && chatViewingNow()) chatMarkRead(true);
  });
  window.addEventListener('focus', () => {
    if (typeof chatMarkRead === 'function' && chatViewingNow()) chatMarkRead(true);
  });
  window.addEventListener('DOMContentLoaded', () => {
    setTimeout(() => { try { if (typeof updateChatUnreadUI === 'function') updateChatUnreadUI(); } catch (e) {} }, 0);
  });

  /* ================= 工具 ================= */
  const $ = id => document.getElementById(id);
  const pad = n => (n < 10 ? '0' : '') + n;
  const WD = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
  const ymd = d => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  const todayKey = () => ymd(new Date());
  const dayDiff = (dateStr) => {
    const t = new Date(); t.setHours(0, 0, 0, 0);
    const d = new Date(dateStr + 'T00:00:00');
    return Math.round((d - t) / 86400000);
  };
  /* ================= 农历 / 节日 ================= */
  // lunar.js（MIT）离线打包在 assets/vendor，提供公历↔农历、传统节日、节气
  const hasLunar = () => typeof window.Lunar !== 'undefined';
  function lunarInfo(ds) {
    const [y, m, d] = ds.split('-').map(Number);
    try {
      const solar = Solar.fromYmd(y, m, d);
      const lu = Lunar.fromSolar(solar);
      const parts = [];
      const mf = lu.getFestivals();          // 农历节日（春节/端午/中秋…）
      const sf = solar.getFestivals();       // 公历节日（元旦/劳动/国庆…）
      const jq = lu.getJieQi();              // 节气
      [...sf, ...mf].forEach(x => { if (x) parts.push({ n: x, k: 'festival' }); });
      if (jq) parts.push({ n: jq, k: 'jieqi' });
      const month = lu.getMonthInChinese();
      const day = lu.getDayInChinese();
      return {
        text: '农历' + month + '月' + day + (parts.length ? ' · ' + parts.map(p => p.n).join(' · ') : ''),
        festivals: parts,
        lunarMonth: month, lunarDay: day,
        ganZhi: lu.getYearInGanZhi() + '年'
      };
    } catch (e) {
      return { text: '', festivals: [] };
    }
  }

  const api = () => (window.pywebview && window.pywebview.api) || null;

  /* v200 F6-2：今日 token / 估算费用小牌。只显示本地计数，不落对话正文。 */
  let usageData = null;
  function fmtCost(c) { return '¥' + Number(c || 0).toFixed(2); }
  function refreshUsageBadge() {
    const badge = $('usageBadge'), tok = $('usageTok'), cost = $('usageCost');
    if (!badge) return;
    const t = (usageData && usageData.total) || 0;
    badge.hidden = t <= 0 && !((usageData && usageData.days) || []).length;
    if (tok) tok.textContent = t >= 1000 ? (t / 1000).toFixed(1) + 'k' : String(t);
    if (cost) cost.textContent = fmtCost(usageData && usageData.cost);
  }
  function renderUsagePop() {
    const pop = $('usagePop');
    if (!pop) return;
    const days = (usageData && usageData.days) || [];
    const week = usageData && usageData.week;
    const known = !!(usageData && (usageData.priceKnown || usageData.weekPriceKnown));
    // v236：按调用次数判断是否有未计入费用的模型，比按天的 priceKnown 更准
    const unpriced = Number((usageData && usageData.unpricedCalls) || 0)
      + Number((week && week.unpricedCalls) || 0);
    const models = (usageData && usageData.models) || [];
    const note = (unpriced > 0 || !known)
      ? '<div class="up-note">部分调用单价未知，费用按 0 估算；Token 计数不受影响</div>'
      : (models.some(m => String(m).indexOf('deepseek') === 0)
        ? '<div class="up-note">DeepSeek 按官网峰谷/缓存分档估算</div>' : '');
    const cacheRow = (label, c, p) => {
      c = Number(c) || 0; p = Number(p) || 0;
      const rate = p > 0 ? (c / p * 100).toFixed(1) + '%' : '—';
      return '<div class="up-row"><span>' + label + '</span><span title="缓存命中 ' + c
        + ' / 输入 ' + p + ' token">' + rate + '</span></div>';
    };
    const cacheBlock = usageData
      ? cacheRow('今日缓存命中', usageData.cached, usageData.prompt)
        + (week ? cacheRow('近 7 天缓存命中', week.cached, week.prompt) : '')
      : '';
    const weekBlock = week
      ? '<div class="up-head">近 7 天合计</div>'
        + '<div class="up-row"><span>Token / 费用 / 次数</span><span>'
        + (week.total || 0) + ' · ' + fmtCost(week.cost) + ' · ' + (week.calls || 0) + ' 次</span></div>'
      : '';
    if (!days.length) {
      pop.innerHTML = '<div class="up-head">用量明细</div>' + weekBlock + cacheBlock
        + '<div class="up-note">还没有记录</div>' + note;
      return;
    }
    const rows = days.slice(-10).reverse().map(d =>
      '<div class="up-row"><span>' + esc(d.date.slice(5)) + '</span><span>' + (d.total || 0) + ' · '
      + fmtCost(d.cost) + '</span></div>').join('');
    pop.innerHTML = '<div class="up-head">用量明细</div>' + weekBlock + cacheBlock
      + '<div class="up-head">近 ' + Math.min(10, days.length) + ' 天逐日</div>' + rows + note;
  }
  function refreshUsageFromApi() {
    const a = api();
    if (!a || typeof a.usage_summary !== 'function') return Promise.resolve();
    return Promise.resolve(a.usage_summary()).then(r => {
      if (r && r.ok) {
        usageData = r;
        refreshUsageBadge();
        const pop = $('usagePop');
        if (pop && !pop.hidden) renderUsagePop();
      }
    }).catch(() => {});
  }
  function bindUsage() {
    const badge = $('usageBadge'), headBtn = $('btnUsage'), pop = $('usagePop');
    const toggle = fromHead => {
      if (!pop) return;
      const opening = !!pop.hidden;
      pop.hidden = !opening;
      pop.classList.toggle('at-head', !!fromHead);
      if (opening) {
        // v217：每次打开都拉最新，避免只显示启动时的旧计数，看起来像被重置
        renderUsagePop();
        refreshUsageFromApi();
        // 浮层 DOM 在宠物区里，按面板右上角算一次真实偏移，别停在宠物区右上角
        const panel = $('panel'), area = $('petArea');
        if (fromHead && panel && area) {
          const pr = panel.getBoundingClientRect(), ar = area.getBoundingClientRect();
          const pw = pop.offsetWidth || 220;
          pop.style.left = Math.round(pr.right - ar.left - pw - 8) + 'px';
          pop.style.top = Math.max(8, Math.round(pr.top - ar.top + 34)) + 'px';
          pop.style.right = 'auto';
          pop.style.bottom = 'auto';
        } else {
          pop.style.left = pop.style.top = pop.style.right = pop.style.bottom = '';
        }
        setTimeout(refreshHitRects, 30);
      }
    };
    if (badge) badge.addEventListener('click', e => { e.stopPropagation(); toggle(false); });
    // v235：消费记录常驻面板右上角，收起时也能通过宠物区小牌点开
    if (headBtn) headBtn.addEventListener('click', e => { e.stopPropagation(); toggle(true); });
    refreshUsageFromApi();
  }
  window.__usageTick = function (d) {
    if (!d || d.ok === false) return;
    usageData = d; refreshUsageBadge();
    const pop = $('usagePop');
    if (pop && !pop.hidden) renderUsagePop();
  };

  /* ================= 时钟 ================= */
  let lastDayKey = '';
  function tick() {
    const n = new Date();
    $('hh').textContent = pad(n.getHours());
    $('mm').textContent = pad(n.getMinutes());
    $('ss').textContent = pad(n.getSeconds());
    /* v155：日期收成一行「12月11日 · 周五」，年份放进悬停提示 */
    $('date').textContent = (n.getMonth() + 1) + '月' + n.getDate() + '日';
    $('date').title = n.getFullYear() + '年' + (n.getMonth() + 1) + '月' + n.getDate() + '日';
    $('wd').textContent = '周' + WD[n.getDay()].slice(-1);
    const mc = $('miniClock');
    if (mc) {
      mc.querySelector('b').textContent = pad(n.getHours()) + ':' + pad(n.getMinutes());
      mc.querySelector('span').textContent = (n.getMonth() + 1) + '月' + n.getDate() + '日 ' + WD[n.getDay()].slice(2);
    }
    if (n.getSeconds() === 0) {
      renderCalendar();
      // 跨天：昨天勾掉的待办自动归档，今天勾掉的还留着
      const dk = todayKey();
      if (lastDayKey && lastDayKey !== dk) archiveDone(false);
      lastDayKey = dk;
    }
    // 收起时也让人知道今天还有几件事没做；v140 起这个数字挪到「今天」按钮上，
    // 时间框旁边不再叠一个同样的角标
    const mb = $('miniBadge');
    if (mb) mb.hidden = true;
  }

  /* ================= 日历 ================= */
  let calY, calM;
  function initCal() {
    const n = new Date();
    calY = n.getFullYear(); calM = n.getMonth();
  }
  let selectedDate = '';      // 日历里点中的那一天

  /* ================= 自定义打卡任务 =================
     DB.ckTasks = [{ id, name, since, days: { 'YYYY-MM-DD': true } }]
     每个任务独立记录日期，进度互不影响。旧的单轨 checkins 在 normalizeDB 里迁移。 */
  function getTasks() { return DB.ckTasks || (DB.ckTasks = []); }
  function taskDates(t) { return Object.keys(t.days || {}).filter(k => t.days[k]).sort(); }
  function taskStreak(t) {
    const dates = new Set(taskDates(t));
    if (!dates.size) return 0;
    let cur = new Date(); cur.setHours(0, 0, 0, 0);
    if (!dates.has(ymd(cur))) cur.setDate(cur.getDate() - 1);
    let n = 0;
    while (dates.has(ymd(cur))) { n++; cur.setDate(cur.getDate() - 1); }
    return n;
  }
  function taskDone(t, ds) { return !!(t.days && t.days[ds]); }
  function dayChecked(ds) {
    const ts = getTasks().filter(t => ds >= (t.since || '0000-00-00'));
    return ts.length > 0 && ts.every(t => taskDone(t, ds));
  }
  // 漏卡：任务创建之后到今天为止，该任务没打的日子
  function missedDays() {
    const out = new Set();
    const today = todayKey();
    getTasks().forEach(t => {
      const start = t.since || taskDates(t)[0];
      if (!start) return;
      const cur = new Date(start + 'T00:00:00');
      const end = new Date(); end.setHours(0, 0, 0, 0);
      while (cur <= end) {
        const ds = ymd(cur);
        if (!taskDone(t, ds)) out.add(ds);
        cur.setDate(cur.getDate() + 1);
      }
    });
    return out;
  }
  let missedCache = new Set();
  function toggleCheckin(ds, taskId) {
    const key = ds || todayKey();
    const t = getTasks().find(x => x.id === taskId) || getTasks()[0];
    if (!t) { showBubble('先添加一个打卡任务'); return; }
    snapshot();
    t.days = t.days || {};
    if (taskDone(t, key)) delete t.days[key];
    else t.days[key] = true;
    // 同步旧字段，兼容老界面
    DB.checkins = {};
    getTasks().forEach(x => Object.assign(DB.checkins, x.days));
    saveDB();
    missedCache = missedDays();
    renderCalendar(); renderCheckin(); refreshHitRects();
    if (typeof renderToday === 'function') renderToday();
    if (taskDone(t, key)) {
      petReact('done');
      bumpAffinity(5, 'checkin');
      showBubble(t.name + ' 打卡成功 · 连续 ' + taskStreak(t) + ' 天');
    } else showBubble('取消了「' + t.name + '」这天的打卡');
  }
  function addTask() {
    const inp = $('ckNew');
    if (!inp) return;
    const name = inp.value.trim();
    if (!name) return;
    snapshot();
    getTasks().push({ id: uid(), name: name, since: todayKey(), days: {} });
    inp.value = '';
    saveDB(); renderCheckin(); renderCalendar();
    showBubble('加了「' + name + '」，今天就可以打卡');
    setTimeout(() => inp.focus(), 30);
  }
  function delTask(id) {
    const t = getTasks().find(x => x.id === id);
    if (!t) return;
    snapshot();
    DB.ckTasks = getTasks().filter(x => x.id !== id);
    saveDB(); renderCheckin(); renderCalendar();
    showBubble('删掉了「' + t.name + '」');
  }

  function dayHasEvent(dateStr) {
    if (DB.todos.some(t => (t.date === dateStr) || (t.at && t.at.slice(0, 10) === dateStr))) return true;
    if (DB.dues.some(d => d.date === dateStr)) return true;
    return false;
  }
  function renderCalendar() {
    const first = new Date(calY, calM, 1);
    const startPad = (first.getDay() + 6) % 7;
    const days = new Date(calY, calM + 1, 0).getDate();
    const prevDays = new Date(calY, calM, 0).getDate();
    const tk = todayKey();
    missedCache = missedDays();
    let html = '';

    for (let i = startPad - 1; i >= 0; i--) html += '<div class="day dim">' + (prevDays - i) + '</div>';
    for (let d = 1; d <= days; d++) {
      const ds = calY + '-' + pad(calM + 1) + '-' + pad(d);
      let cls = 'day';
      if (ds === tk) cls += ' today';
      if (ds === selectedDate) cls += ' sel';
      if (hasLunar() && lunarInfo(ds).festivals.length) cls += ' festival';
      if (dayHasEvent(ds)) cls += ' has';
      if (dayChecked(ds)) cls += ' checked';
      else if (missedCache.has(ds) && ds <= tk) cls += ' missed';
      html += '<div class="' + cls + '" data-d="' + ds + '">' + d + '</div>';
    }
    const total = startPad + days;
    for (let i = 0; total + i < 42; i++) html += '<div class="day dim">' + (i + 1) + '</div>';

    $('calGrid').innerHTML = html;
    $('calTitle').textContent = calY + '年 ' + (calM + 1) + '月';

    const todays = DB.todos.filter(t => !t.done && (t.date === tk || (t.at && t.at.slice(0, 10) === tk))).length;
    const duesT = DB.dues.filter(d => d.date === tk).length;
    let tip = (todays + duesT)
      ? ('今天 ' + (todays ? todays + ' 项待办' : '') + (duesT ? (todays ? ' · ' : '') + duesT + ' 个倒数' : ''))
      : '今天没有安排';
    if (hasLunar()) {
      const li = lunarInfo(tk);
      if (li.festivals.length) tip += ' · <b>' + esc(li.festivals.map(f => f.n).join('/')) + '</b>';
    }
    $('calTip').innerHTML = tip;
    renderNextUp();
    renderSelectedDay();
  }

  /* 点中某一天：显示农历/节日 + 那天的待办，可直接加待办 */
  function renderSelectedDay() {
    const box = $('calDayInfo');
    if (!box) return;
    if (!selectedDate) { box.hidden = true; return; }
    box.hidden = false;
    const d = new Date(selectedDate + 'T00:00:00');
    const info = hasLunar() ? lunarInfo(selectedDate) : { text: '', festivals: [] };
    $('diTitle').textContent = (d.getMonth() + 1) + '月' + d.getDate() + '日 ' + WD[d.getDay()];
    $('diLunar').textContent = info.text;
    const list = DB.todos.filter(t => t.date === selectedDate)
      .sort((a, b) => (a.done ? 1 : 0) - (b.done ? 1 : 0));
    $('diList').innerHTML = list.length
      ? list.map(t => '<div class="it' + (t.done ? ' done' : '') + '">'
          + '<div class="ck' + (t.done ? ' on' : '') + '" data-ditck="' + t.id
          + '" title="' + (t.done ? '标成没做完' : '标记完成') + '"></div>'
          + '<span>' + esc(t.text) + '</span>'
          + '<button class="x" data-dit="' + t.id + '" title="删掉这条">×</button></div>').join('')
      : '<div class="empty">这天还没有待办</div>';
    const cb = $('diChecks');
    if (cb) {
      const ts = getTasks().filter(t => selectedDate >= (t.since || '0000-00-00'));
      cb.innerHTML = ts.length
        ? ts.map(t => '<button class="dichk' + (taskDone(t, selectedDate) ? ' on' : '')
            + '" data-dick="' + t.id + '">' + (taskDone(t, selectedDate) ? '✓ ' : '○ ')
            + esc(t.name) + '</button>').join('')
        : '';
    }
  }

  /* ---- 鼠标悬停：把这个日期能显示的信息全列出来 ---- */
  function dayPreview(ds) {
    const d = new Date(ds + 'T00:00:00');
    const info = hasLunar() ? lunarInfo(ds) : { text: '', festivals: [], ganZhi: '' };
    const lines = [];
    lines.push('<b>' + (d.getMonth() + 1) + '月' + d.getDate() + '日 · ' + WD[d.getDay()] + '</b>');
    if (info.text) lines.push('<div>' + esc(info.text) + '</div>');
    if (info.ganZhi) lines.push('<div class="dim">' + esc(info.ganZhi) + '</div>');
    const dues = DB.dues.filter(x => x.date === ds);
    if (dues.length) lines.push('<div class="twarn">倒数 · ' + esc(dues.map(x => x.name).join('、')) + '</div>');
    const todos = DB.todos.filter(t => t.date === ds || (t.at && t.at.slice(0, 10) === ds));
    if (todos.length) {
      lines.push('<div class="sep">待办 ' + todos.length + ' 项</div>');
      todos.forEach(t => lines.push('<div class="todo-line' + (t.done ? ' done' : '') + '">'
        + (t.done ? '✓ ' : '· ') + esc(t.text) + '</div>'));
    }
    const tasks = getTasks().filter(t => ds >= (t.since || '0000-00-00'));
    if (tasks.length) {
      lines.push('<div class="sep">打卡 ' + tasks.filter(t => taskDone(t, ds)).length + '/' + tasks.length + '</div>');
      tasks.forEach(t => lines.push('<div class="' + (taskDone(t, ds) ? 'tok' : 'tmiss') + '">'
        + (taskDone(t, ds) ? '✓ ' : '○ ') + esc(t.name) + '</div>'));
    }
    return lines.join('');
  }
  function showDayTip(ds, x, y) {
    const tip = $('dayTip');
    if (!tip) return;
    tip.innerHTML = dayPreview(ds);
    tip.hidden = false;
    const panel = $('panel');
    const pr = panel.getBoundingClientRect();
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let left = x - pr.left + 12, top = y - pr.top + 12;
    if (left + tw > pr.width - 6) left = x - pr.left - tw - 12;
    if (top + th > pr.height - 6) top = pr.height - th - 6;
    tip.style.left = Math.max(6, left) + 'px';
    tip.style.top = Math.max(6, top) + 'px';
  }
  function hideDayTip() { const t = $('dayTip'); if (t) t.hidden = true; }

  function selectDay(ds) {
    // 注意：WebView2 收到真实点击后，原生轮询还会再注入一次合成点击。
    // __tap 里做了去重，这里再挡一层，防止「选中→立刻取消」。
    const now = performance.now();
    if (now - lastDayClick < 350) return;
    lastDayClick = now;
    selectedDate = (selectedDate === ds) ? '' : ds;
    renderCalendar();
    if (selectedDate) {
      // 点完日期直接把焦点给输入框，不用再点一次
      setTimeout(() => {
        const inp = $('diText');
        if (!inp || !selectedDate) return;
        inp.focus();
        const box = $('calDayInfo');
        if (box && box.scrollIntoView) box.scrollIntoView({ block: 'nearest' });
        refreshHitRects();
      }, 60);
    }
  }
  let lastDayClick = 0;

  function addDayTodo() {
    const inp = $('diText');
    if (!inp) return;
    const text = inp.value.trim();
    if (!text || !selectedDate) return;
    snapshot();
    DB.todos.push({ id: uid(), text: text, date: selectedDate, done: false });
    inp.value = '';
    saveDB();
    renderCalendar(); renderTodo(); refreshHitRects();
    showBubble('记下了 ' + selectedDate.slice(5).replace('-', '/') + ' 的待办');
    setTimeout(() => inp.focus(), 30);
  }

  /* ================= 打卡页 ================= */
  function renderCheckin() {
    renderBond();
    if (!$('ckTasks')) return;
    const tasks = getTasks();
    // 每个任务一张卡：名称 + 连续/累计 + 今日打卡按钮 + 14 天进度点 + 删除
    if (!tasks.length) {
      $('ckTasks').innerHTML = '<div class="empty">还没有打卡任务 · 下面加一个</div>';
    } else {
      $('ckTasks').innerHTML = tasks.map(t => {
        const dates = taskDates(t);
        const month = dates.filter(d => d.slice(0, 7) === todayKey().slice(0, 7)).length;
        const done = taskDone(t, todayKey());
        let strip = '';
        const cur = new Date(); cur.setHours(0, 0, 0, 0); cur.setDate(cur.getDate() - 13);
        for (let i = 0; i < 14; i++) {
          const ds = ymd(cur);
          const st = taskDone(t, ds) ? 'on' : (ds >= (t.since || '') && ds < todayKey() ? 'miss' : '');
          strip += '<i class="dot ' + st + (ds === todayKey() ? ' today' : '') + '" title="' + ds + '"></i>';
          cur.setDate(cur.getDate() + 1);
        }
        return '<div class="cktask" data-task="' + t.id + '">'
          + '<div class="ckrow"><b>' + esc(t.name) + '</b>'
          + '<span class="mini-stat">连续 ' + taskStreak(t) + ' · 共 ' + dates.length + ' · 月 ' + month + '</span>'
          + '<button class="x" data-delck="' + t.id + '" title="删除任务">×</button></div>'
          + '<div class="ckstrip">' + strip + '</div>'
          + '<button class="ckbtn' + (done ? ' done' : '') + '" data-cktask="' + t.id + '">'
          + (done ? '✓ 今天已打卡（取消）' : '○ 今天打卡') + '</button></div>';
      }).join('');
    }
    // 全部任务的汇总
    const total = tasks.reduce((n, t) => n + taskDates(t).length, 0);
    const best = tasks.reduce((n, t) => Math.max(n, taskStreak(t)), 0);
    const todayDone = tasks.filter(t => taskDone(t, todayKey())).length;
    $('ckTotal').textContent = total;
    $('ckStreak').textContent = best;
    $('ckMonth').textContent = tasks.length ? (todayDone + '/' + tasks.length) : '0';
    const allDone = tasks.length > 0 && todayDone === tasks.length;
    const btn = $('ckToday');
    if (btn) {
      btn.textContent = allDone ? '✓ 今天全部打完啦' : '○ 还有 ' + (tasks.length - todayDone) + ' 项没打';
      btn.classList.toggle('done', allDone);
    }
  }

  /* ================= 倒数 ================= */

  function renderDue() {
    const list = DB.dues
      .map(d => ({ ...d, diff: dayDiff(d.date) }))
      .filter(d => d.diff >= 0)
      .sort((a, b) => a.diff - b.diff);

    if (!list.length) {
      $('dueList').innerHTML = '<div class="empty">还没有倒数 · 下面加一个</div>';
    } else {
      $('dueList').innerHTML = list.map(d => {
        const c = d.diff === 0 ? '就是今天'
          : '<span class="c">' + d.diff + '<small>天</small></span>';
        return '<div class="due' + (d.diff <= 7 ? ' soon' : '') + '">' +
          '<span class="n">' + esc(d.name) + '</span>' +
          '<span class="d">' + d.date.slice(5).replace('-', '/') + '</span>' +
          (d.diff === 0 ? '<span class="c" style="font-size:11px">今天</span>' : c) +
          '<button class="x" data-del="' + d.id + '">×</button></div>';
      }).join('');
    }

    $('dueChips').innerHTML = PRESETS
      .filter(p => dayDiff(p.d) >= 0 && !DB.dues.some(x => x.name === p.n))
      .map(p => '<button class="chip" data-preset="' + p.d + '" data-name="' + p.n + '">+ ' + p.n + '</button>')
      .join('');
  }

  /* ================= 错题本（v153） =================
     一道题按 1/3/7/15/30 天滚着过；面板里看今天该过哪几道，点一下「过一遍」。 */
  function renderMistake() {
    const box = $('mkList');
    if (!box) return;
    const tk = todayKey();
    const all = (DB.mistakes || []).slice();
    const st = PURE.mistakeStats(all, tk);
    const em = $('moreMkS');
    if (em) em.textContent = st.total ? (st.due ? st.due + ' 道待过' : st.total + ' 道') : '—';
    if (!all.length) {
      box.innerHTML = '<div class="empty">还没有错题 · 下面记一道</div>';
      return;
    }
    const list = all.slice().sort((a, b) => {
      if (!!a.archived !== !!b.archived) return a.archived ? 1 : -1;
      return String(a.next || '9').localeCompare(String(b.next || '9'));
    });
    box.innerHTML = list.map(m => {
      const due = !m.archived && m.next && m.next <= tk;
      const when = m.archived ? '记住了' : (due ? '今天该过' : (m.next ? m.next.slice(5).replace('-', '/') : '—'));
      const kindLabel = m.kind === 'doubt' ? '疑惑' : '错题';
      const catLabel = m.category ? ' · ' + esc(m.category) : '';
      const tagLabel = Array.isArray(m.tags) && m.tags.length ? ' · #' + m.tags.map(esc).join(' #') : '';
      return '<div class="task' + (m.archived ? ' off' : '') + '">'
        + '<div class="task-h"><b>' + esc(String(m.text || '').slice(0, 60)) + '</b><em>' + esc(when) + '</em></div>'
        + '<div class="task-m">' + kindLabel + ' · ' + esc(m.subject || '未分类') + catLabel + tagLabel
        + (m.why ? ' · ' + esc(String(m.why).slice(0, 40)) : '')
        + (m.hits ? ' · 过了 ' + m.hits + ' 遍' : '') + '</div>'
        + '<div class="task-b">'
        + (m.archived ? '' : '<button data-mkrev="' + esc(m.id) + '">过一遍</button>')
        + '<button data-mkdel="' + esc(m.id) + '" class="ghostb">删掉</button>'
        + '</div></div>';
    }).join('');
  }
  window.__mkState = function () {
    return { stats: PURE.mistakeStats(DB.mistakes || [], todayKey()),
             list: (DB.mistakes || []).map(m => ({ id: m.id, subject: m.subject, text: m.text,
               next: m.next, stage: m.stage || 0, archived: !!m.archived })) };
  };
  window.__mkRender = function () { renderMistake(); return 1; };

  /* v154：勾掉「过错题」这条待办 → 绑着的错题各推一档（同一条只推一次） */
  function mkApplyTodo(t) {
    if (!t || !Array.isArray(t.mkIds) || !t.mkIds.length || t.mkApplied) return 0;
    const tk = todayKey();
    let n = 0;
    t.mkIds.forEach(id => {
      const m = (DB.mistakes || []).find(x => x.id === id && !x.archived);
      if (!m) return;
      const r = PURE.mistakeReview(m, tk);
      m.stage = r.stage;
      m.hits = (m.hits || 0) + 1;
      m.lastAt = new Date().toISOString();
      if (r.done) { m.archived = true; m.next = ''; } else { m.next = r.next; }
      n++;
    });
    t.mkApplied = true;
    if (n) { saveDB(); renderMistake(); }
    return n;
  }

  /* ================= 待办 ================= */
  const expandedTodoIds = new Set();

  function todoEntries(t) {
    return Array.isArray(t.entries) ? t.entries.filter(e => e && typeof e === 'object') : [];
  }

  function todoSubPanelHTML(t) {
    if (!expandedTodoIds.has(t.id)) return '';
    const entries = todoEntries(t);
    const rows = entries.length ? entries.map(e => {
      return '<div class="subtask-row' + (e.done ? ' done' : '') + '">'
        + '<span class="sub-ck' + (e.done ? ' on' : '') + '" data-entry-toggle="' + esc(e.id)
        + '" role="checkbox" aria-checked="' + (e.done ? 'true' : 'false') + '"></span>'
        + '<span class="sub-tx">' + esc(e.text || '') + '</span>'
        + (e.at ? '<span class="sub-time">' + esc(e.at) + '</span>' : '')
        + '<button class="sub-x" type="button" data-entry-del="' + esc(e.id)
        + '" aria-label="删除子项">×</button></div>';
    }).join('') : '<div class="subtask-empty">还没有子项，可记录每次进展。</div>';
    return '<div class="subtask-panel" data-entry-panel="' + esc(t.id) + '">'
      + rows
      + '<form class="subtask-form" data-entry-form="' + esc(t.id) + '">'
      + '<input class="subtask-input" data-entry-input maxlength="120" placeholder="补一条进展或子项，回车保存">'
      + '<button type="submit">添加</button></form></div>';
  }

  function renderTodo() {
    const list = DB.todos.slice().sort((a, b) => {
      if (a.done !== b.done) return a.done ? 1 : -1;
      if (a.done) return Number(b.doneAt || 0) - Number(a.doneAt || 0);
      if (a.date && b.date) return a.date < b.date ? -1 : 1;
      if (a.at && b.at) return a.at < b.at ? -1 : 1;
      if (a.date || a.at) return -1;
      if (b.date || b.at) return 1;
      return 0;
    });

    const todoRowHTML = t => {
      const entries = todoEntries(t);
      const doneN = entries.filter(e => e.done).length;
      const open = expandedTodoIds.has(t.id);
      const countLabel = entries.length ? doneN + '/' + entries.length : '子项';
      return '<div class="todo-wrap' + (open ? ' open' : '') + '">'
        + '<div class="todo' + (t.done ? ' done' : '') + '">'
        + '<div class="ck' + (t.done ? ' on' : '') + '" data-ck="' + esc(t.id) + '"></div>'
        + '<div class="tx">' + esc(t.text) + todoScheduleHTML(t) + '</div>'
        + '<button class="todo-expand' + (entries.length ? ' has-items' : '') + '" type="button" '
        + 'data-expand="' + esc(t.id) + '" aria-expanded="' + open + '" title="展开子项/进展">'
        + '<span class="todo-expand-arrow">▸</span>' + esc(countLabel) + '</button>'
        + '<button class="todo-schedule-edit" type="button" data-todo-schedule="' + esc(t.id) + '">安排</button>'
        + '<button class="x" data-tdel="' + esc(t.id) + '" aria-label="删除待办">×</button></div>'
        + todoSubPanelHTML(t) + '</div>';
    };

    if (!list.length) {
      $('todoList').innerHTML = '<div class="empty wp-empty">' + wpEmptyArt('todo') + '<span class="wp-empty-tx">暂无待办</span></div>';
    } else {
      const groups = PURE.groupDoneTodos ? PURE.groupDoneTodos(list) : list.map(t => ({ type: 'single', todo: t }));
      $('todoList').innerHTML = groups.map(g => {
        if (g.type !== 'doneGroup' || g.count < 2) return todoRowHTML(g.todo || g.head);
        const older = (g.rest || []).map(todoRowHTML).join('');
        return '<div class="todo-dup-group">'
          + todoRowHTML(g.head)
          + '<details class="todo-dup-details"><summary>还有 ' + (g.count - 1) + ' 条同名完成记录</summary>'
          + '<div class="todo-dup-older">' + older + '</div></details>'
          + '</div>';
      }).join('');
    }

    const undone = DB.todos.filter(t => !t.done).length;
    const b = $('badge');
    b.hidden = undone === 0;
    b.textContent = undone;
    const doneN = DB.todos.length - undone;
    const clr = $('tdClearDone'), clrH = $('tdDoneHint');
    if (clr) {
      clr.hidden = doneN === 0;
      clr.textContent = '清除已完成' + (doneN ? '（' + doneN + '）' : '');
    }
    if (clrH) clrH.textContent = doneN ? '今天勾掉的留到明天再清，点错还能改回来' : '';
    if (typeof renderToday === 'function') renderToday();
  }

  function esc(s) {
    return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

  function validTodoDate(ds) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(ds)) return false;
    const d = new Date(ds + 'T00:00:00');
    return !isNaN(d.getTime()) && ymd(d) === ds;
  }

  function todoScheduleLabel(ds) {
    if (!validTodoDate(ds)) return '';
    const gap = dayDiff(ds);
    if (gap === 0) return '今天';
    if (gap === 1) return '明天';
    const [year, month, day] = ds.split('-').map(Number);
    return (year === new Date().getFullYear() ? '' : year + ' 年 ') + month + ' 月 ' + day + ' 日';
  }

  function todoScheduleHTML(t) {
    const ds = todoScheduleLabel(t.date || '');
    const at = String(t.at || '');
    const when = todoScheduleLabel(at.slice(0, 10));
    const parts = [];
    if (ds) parts.push('<span>' + esc(ds) + '</span>');
    if (when) parts.push('<span class="todo-reminder-chip">提醒 · ' + esc(when + ' ' + at.slice(11, 16)) + '</span>');
    return parts.length ? '<div class="todo-schedule-meta">' + parts.join('') + '</div>' : '';
  }

  /* v197：旧日期选择器机制（todoPickerOwner/Month、syncTodoForm、closeTodoPicker、
     placeTodoPicker、renderTodoPicker、openTodoPicker）已删除。
     日期弹层完全由 Vue TodoForm 自带（Teleport 到 #todoDatePicker 空壳）。 */

  function resetTodoForm(form) {
    const v = window.__todoFormVue && window.__todoFormVue.get(form);
    if (v) v.reset();
  }

  function editTodoSchedule(form, t) {
    if (!t) return;
    const v = window.__todoFormVue && window.__todoFormVue.get(form);
    if (v) v.edit(t);
  }

  /* v183：界面上的写入统一交给 Python 领域服务（SQLite 事务 + 回执 + 域版本）。
     网页只负责收集表单、看回执、按 __domainSync 推回来的结果重渲染。 */
  function applyOp(op) {
    const a = api();
    if (!a || typeof a.learn_apply !== 'function') {
      return Promise.resolve({ ok: false, err: '这个版本没带写入接口，重启一次再试' });
    }
    return Promise.resolve(a.learn_apply(op)).catch(e => ({
      ok: false, err: (e && e.message) || String(e) }));
  }

  function bindTodoForms() {
    const form = $(CHAT_ONLY ? 'cwTodoForm' : 'mainTodoForm');
    if (!form) return;
    const vue = window.__todoFormVue;
    if (!vue) return;   // v197：表单完全由 Vue 接管，没有旧回退
    window.__todoFormBridge = {
      async submit(op, mode) {
        const result = mode === 'chat' ? await cwApply(op) : await applyOp(op);
        if (result && result.ok && mode !== 'chat') {
          renderSelectedDay();
          showBubble(result.summary || '已保存');
        }
        return result;
      }
    };
    vue.mount(form);
  }

  /* ================= 提醒 ================= */
  /* v149：一天只说一次——以前记在内存 Set 里，重启就忘了，同一件事又提醒一遍。
     现在落到 data.json 的 said 台账（只留当天），重启、关窗再开都不会重说。 */
  function saidStore() {
    const d = todayKey();
    if (!DB.said || DB.said.day !== d || !DB.said.keys || typeof DB.said.keys !== 'object') {
      DB.said = { day: d, keys: {} };
    }
    return DB.said;
  }
  function saidHas(k) { return !!saidStore().keys[k]; }
  function saidMark(k) {
    const s = saidStore();
    s.keys[k] = Date.now();
    const ks = Object.keys(s.keys);
    if (ks.length > 200) {                 // 只留最近的，台账别越积越大
      ks.sort((a, b) => (s.keys[a] || 0) - (s.keys[b] || 0)).slice(0, ks.length - 200)
        .forEach(x => { delete s.keys[x]; });
    }
    saveDB();
    return true;
  }
  /* v150：改了提醒时间要允许它再响一次，把这一条从台账上擦掉 */
  function saidForget(k) {
    const s = saidStore();
    if (s.keys[k]) { delete s.keys[k]; saveDB(); return true; }
    return false;
  }
  /* 第一次说返回 true 并记账，之后一律 false */
  function sayOnce(k) { return saidHas(k) ? false : saidMark(k); }
  window.__saidState = function () { return { day: saidStore().day, keys: Object.keys(saidStore().keys) }; };
  window.__saidMark = function (k) { return saidMark(String(k || '')); };
  window.__saidReset = function () { DB.said = { day: todayKey(), keys: {} }; saveDB(); return 1; };

  const notified = new Set();
  function checkReminders() {
    const now = Date.now();
    DB.todos.forEach(t => {
      if (t.done || !t.at || notified.has(t.id)) return;
      const due = new Date(t.at).getTime();
      if (!isNaN(due) && now >= due && now - due < 3600e3) {
        if (!sayOnce('todo:' + t.id)) return;      // v149：这条今天已经提醒过了
        notified.add(t.id);
        showBubble('⏰ ' + t.text);
        petReact('alert');
        notify('该做这件事了', t.text);
      }
    });
    // 打卡习惯每日提醒：到点且今天还没打卡时提醒一次（按 任务+提醒时间 记台账，改了时间允许重响）
    const nd = new Date();
    const nowMin = nd.getHours() * 60 + nd.getMinutes();
    getTasks().forEach(c => {
      const hm = String(c.remindAt || '');
      if (!/^\d{2}:\d{2}$/.test(hm)) return;
      const targetMin = Number(hm.slice(0, 2)) * 60 + Number(hm.slice(3, 5));
      if (nowMin < targetMin || nowMin - targetMin > 120) return;
      if (taskDone(c, todayKey())) return;
      if (!sayOnce('ck:' + c.id + ':' + hm)) return;
      showBubble('⏰ 该打卡啦：' + c.name);
      petReact('alert');
      notify('打卡提醒 ' + hm, c.name + (c.detail ? '：' + String(c.detail).slice(0, 40) : ''));
    });
  }

  // 供 Python 侧回调（系统通知弹不出时兜底）
  window.__nativeNotify = function (title, body) { showBubble(body || title); };

  // 只要系统通知，别动页面气泡（专注完成有自己的庆祝文案）
  function sysNotify(title, body) {
    const a = api();
    if (a && a.toast) {
      try { a.toast(title, body); } catch (e) { /* ignore */ }
      return true;
    }
    return false;
  }

  function notify(title, body) {
    const a = api();
    if (a && a.toast) {                     // 有托盘走 Windows 气泡，人不在电脑前也看得到
      try { a.toast(title, body); } catch (e) { /* ignore */ }
    }
    if (a && a.notify) {
      a.notify(title, body);
      try {
        if (window.Notification && Notification.permission === 'granted') {
          new Notification(title, { body });
        }
      } catch (e) { /* ignore */ }
      return;
    }
    if (window.Notification && Notification.permission === 'granted') {
      new Notification(title, { body });
    }
  }

  /* ================= 气泡 ================= */
  // 淡出后延迟 240ms 才真正 hidden。这 240ms 里如果来了新气泡，旧的 hidden 定时器
  // 会把新气泡一起藏掉，所以两个计时器都要能取消。
  let bubbleTimer = 0, bubbleHideTimer = 0;
  function hideBubble() {
    const b = $('bubble');
    clearTimeout(bubbleTimer);
    clearTimeout(bubbleHideTimer);
    if (!b) return;
    b.classList.remove('show');
    b.classList.remove('big');          // 下一次说话从 34% 的小样子开始
    bubbleHideTimer = setTimeout(() => { b.hidden = true; }, 240);
  }
  function showBubble(text, ms) {
    const t = String(text == null ? '' : text);
    // 独立聊天窗口没有宠物脑袋，气泡无处可挂：直接落成一行系统提示
    if (CHAT_ONLY) {
      try {
        const last = getChat().slice(-1)[0];
        /* 回复本身已经进了聊天流，别再重复一遍。
           模型那句话带【情绪】前缀，气泡里是去掉前缀的同一句，
           所以要比「去掉标签之后」的文本，否则同一条会落成 pet + sys 两条。 */
        const plain = stripEmoteTag(t).trim();
        const lastPlain = last ? stripEmoteTag(String(last.text || '')).trim() : '';
        const same = !!(last && (last.role === 'pet' || last.role === 'sys') && lastPlain && lastPlain === plain);
        if (!same) { pushMsg('sys', t); chatRender(); }
      } catch (e) { /* ignore */ }
      return;
    }
    const b = $('bubble');
    if (!b) return;                 // 防御：元素尚未挂载时别抛错打断后续逻辑
    b.textContent = t;
    b.hidden = false;
    b.classList.toggle('long', t.length > 40);
    // 话长了就多留一会儿：底 1.8 秒 + 每字 110ms，最多半分钟，别一直糊在脸上
    const dur = Math.max(ms || 2600, Math.min(30000, 1800 + t.length * 110));
    requestAnimationFrame(() => b.classList.add('show'));
    clearTimeout(bubbleTimer);
    clearTimeout(bubbleHideTimer);
    bubbleTimer = setTimeout(hideBubble, dur);
  }
  window.__bubble = showBubble;   // 验收脚本用：独立窗里气泡会落成系统提示，需要单独验证去重
  // 长回复要在气泡里滚动着看；点一下先放大到 56%，再点一下收起，不挡视线
  (function () {
    const b = $('bubble');
    if (!b) return;
    b.addEventListener('click', () => {
      const over = b.scrollHeight > b.clientHeight + 6;
      if (over && !b.classList.contains('big')) {
        b.classList.add('big');                 // 想看就给它更大的地方
        clearTimeout(bubbleTimer);
        bubbleTimer = setTimeout(hideBubble, 12000);
        return;
      }
      hideBubble();
    });
  })();

  /* ================= 桌面工具（模型贴图上的三个按钮） ================= */
  // 模型贴图里的纸上有 ↶ ✎ ⌫ 三个图标，本来只是画上去的。
  // 这里在同样位置叠透明按钮，让图标真的能用。
  let history = [];
  function snapshot() {
    try { history.push(JSON.stringify({ todos: DB.todos, dues: DB.dues })); if (history.length > 20) history.shift(); }
    catch (e) { /* ignore */ }
  }
  function undoLast() {
    if (!history.length) { showBubble('没有可撤销的操作'); return; }
    try {
      const o = JSON.parse(history.pop());
      DB.todos = o.todos || []; DB.dues = o.dues || [];
      saveDB(); renderTodo(); renderDue(); renderCalendar(); renderSelectedDay();
      showBubble('撤销啦');
    } catch (e) { showBubble('撤销失败'); }
  }
  /* v141：完成的待办及时清。
     规则——今天勾掉的先在列表里留一天（点错了还能取消），过夜自动归档；
     归档不是直接丢掉，会把「哪天完成了几件」记进 DB.doneDays，周报照样算得出来。
     force=true 就是手动「清除已完成」，今天的也一起收走。 */
  function todoDoneDay(t) {
    if (t.doneAt) {
      const d = new Date(t.doneAt);
      if (!isNaN(d.getTime())) return ymd(d);
    }
    return (t.date || (t.at || '').slice(0, 10) || todayKey());
  }
  function archiveDone(force) {
    const today = todayKey();
    DB.doneDays = DB.doneDays || {};
    DB.todos = DB.todos || [];
    const gone = [];
    const keep = DB.todos.filter(t => {
      if (!t.done) return true;
      const dk = todoDoneDay(t);
      if (!force && dk >= today) return true;      // 今天的先留着
      DB.doneDays[dk] = (DB.doneDays[dk] || 0) + 1;
      gone.push(t);
      return false;
    });
    if (!gone.length) return 0;
    DB.todos = keep;
    const cut = ymd(new Date(Date.now() - 90 * 86400000));
    Object.keys(DB.doneDays).forEach(k => { if (k < cut) delete DB.doneDays[k]; });
    saveDB();
    renderTodo();
    renderCalendar();
    renderSelectedDay();
    renderWeekly();
    return gone.length;
  }
  function clearDone() {
    const n = DB.todos.filter(t => t.done).length;
    if (!n) { showBubble('没有已完成的事'); return; }
    snapshot();
    const moved = archiveDone(true);
    showBubble('清掉了 ' + (moved || n) + ' 件已完成');
  }
  function gotoAdd() {
    document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x.dataset.tab === 'todo'));
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('on', v.dataset.view === 'todo'));
    curTab = 'todo';
    // v217：独立聊天窗/紧凑窗也可能绑定这个铅笔按钮，但那些窗口没有旧待办输入框，
    // 直接 .focus() 会抛 null.focus 并弹全局 ERR；找不到就只切 tab，不崩。
    const tdInput = $('tdText');
    if (tdInput && typeof tdInput.focus === 'function') tdInput.focus();
    showBubble('想做什么？');
  }
  // 以模型内容框为基准定位，窗口缩放/折叠后跟着走
  function placeDeskTools() {
    const box = $('deskTools');
    if (!box || box.hidden || !model || !app) return;
    const area = $('petArea');
    const aw = area.clientWidth, ah = area.clientHeight;
    const bx = model.x + bbox.x * baseW * model.scale.x;
    const by = model.y + bbox.y * baseH * model.scale.y;
    const bw = bbox.w * baseW * model.scale.x;
    const bh = bbox.h * baseH * model.scale.y;
    const set = (id, fx, fy) => {
      const b = $(id);
      if (!b) return;
      b.style.left = (bx + bw * fx) + 'px';
      b.style.top = (by + bh * fy) + 'px';
    };
    // 说明书纸片底部三个图标（相对角色内容框）
    set('deskUndo', 0.27, 0.84);
    set('deskPencil', 0.37, 0.84);
    set('deskErase', 0.47, 0.84);
  }
  function bindDeskTools() {
    const u = $('deskUndo'), p = $('deskPencil'), e = $('deskErase');
    if (u) u.addEventListener('click', ev => { ev.stopPropagation(); undoLast(); });
    if (p) p.addEventListener('click', ev => { ev.stopPropagation(); gotoAdd(); });
    if (e) e.addEventListener('click', ev => { ev.stopPropagation(); clearDone(); });
  }

  /* ================= Live2D ================= */
  let model = null, app = null, petW = 0, petH = 0, petTopY = 0;
  let baseW = 0, baseH = 0;   // 模型在 scale=1 时的原始尺寸，只量一次
  // 角色在画布里的实际内容框（归一化 0~1），Live2D 画布常远大于角色本身
  let bbox = { x: 0, y: 0, w: 1, h: 1 };
  let hitMaskGrid = null;

  function measureBBox() {
    try {
      const S = 256;
      const rt = PIXI.RenderTexture.create({ width: S, height: S });
      const s0 = baseW > 0 ? S / baseW : 1;
      model.scale.set(s0);
      model.position.set(0, 0);
      // 不要换成 extract.canvas(rt)：它把 PIXI 渲染背景改成不透明，
      // 整窗会变成一块黑底（踩过）。extract.pixels 的 alpha 在这套 WebGL
      // 环境里恒为 255，所以后面会自动退化成剪影掩码，不影响命中判定。
      app.renderer.render(model, { renderTexture: rt });
      const px = app.renderer.extract.pixels(rt);
      const P = window.WP_PURE || {};
      const detected = P.petPixelMask ? P.petPixelMask(px, S, S, 64) : null;
      rt.destroy(true);
      if (detected && detected.bbox) {
        bbox = detected.bbox;
        let bits = detected.bits;
        let mode = detected.mode;
        // 这套 WebGL 环境若连颜色也无法区分（整帧都被清成非黑不透明），
        // 才退回「头 + 身体」剪影近似，切掉顶部空白和四角。
        if (mode === 'opaque-failed') {
          const N = detected.w;
          bits = [];
          for (let j = 0; j < N; j++) {
            for (let i = 0; i < N; i++) {
              const u = (i + 0.5) / N, v = (j + 0.5) / N;
              const head = ((u - 0.5) / 0.30) ** 2 + ((v - 0.50) / 0.27) ** 2 <= 1;
              const body = v >= 0.60 && Math.abs(u - 0.5) <= 0.23 + (v - 0.60) * 0.22;
              bits.push((head || body) ? 1 : 0);
            }
          }
        }
        hitMaskGrid = { w: detected.w, h: detected.h, bits };
        try {
          const a = api();
          if (a && a.update_hitmask) {
            a.update_hitmask({ w: detected.w, h: detected.h, d: bits, fallback: mode !== 'color' });
            if (a.log) a.log('hitmask ' + mode);
          }
        } catch (e) { /* 掩码失败就退回矩形判定 */ }
      }
    } catch (e) {
      bbox = { x: 0, y: 0, w: 1, h: 1 };
    }
  }

  /* ================= 空闲降帧 =================
     桌宠全天挂机，没人互动时还满帧渲染纯属空转 GPU。按活跃度分档：
       直接互动（点击/菜单/动作播放中）→ 60fps
       鼠标在屏幕别处移动（__gaze 心跳）→ 30fps
       完全静止 → 15fps；页面不可见 → 5fps
     两个 ticker 必须一起调：app.ticker 管渲染和自定义动作，
     PIXI.Ticker.shared 管 Live2D 物理/眨眼（cubism4 默认注册在 shared 上）。
     deltaMS 是真实耗时，降帧不会拖慢动作和物理的时间轴。 */
  let lastDirect = performance.now();
  let lastGaze = 0;
  // 睡眠档：收起态且长时间无任何交互 → 停掉两条 ticker（角色定格睡觉），
  // 时钟是 DOM 秒更不受影响。任何 pointer/键盘/视线心跳立刻唤醒。
  const GOV = { sleepMs: 60000 };
  window.__govCfg = GOV;
  let sleeping = false;
  function markDirect() {
    lastDirect = performance.now();
    if (sleeping && window.__wakeGov) window.__wakeGov();
  }
  // 测试用：当前活跃度与帧率档位
  window.__fpsProbe = () => ({
    directMs: Math.round(performance.now() - lastDirect),
    gazeMs: Math.round(performance.now() - lastGaze),
    fps: app ? app.ticker.maxFPS : 0
  });

  // 调试/截图用：index.html?menu=skin|act 直接切到对应内页
  // &static=1 关掉视图淡入，headless 截图时虚拟时间不推进 CSS transition，
  // 否则会拍到两层视图叠在一起（只影响截图，正常使用保留过渡）。
  (function autoMenu() {
    const qs = new URLSearchParams(location.search);
    const m = qs.get('menu');
    if (!m) return;
    if (qs.get('static')) {
      const st = document.createElement('style');
      st.textContent = '.view{transition:none!important}';
      document.head.appendChild(st);
    }
    setTimeout(() => {
      try { goView(m === 'skin' ? 'dress' : 'act'); } catch (e) { /* ignore */ }
      if (qs.get('static')) {
        document.querySelectorAll('.view:not(.on)').forEach(v => { v.style.display = 'none'; });
      }
    }, 3000);
  })();

  // 自检：?selftest=1 跑一遍动作衔接，把结果写到 title（headless 用 --dump-dom 读）
  (function selfTest() {
    if (!new URLSearchParams(location.search).get('selftest')) return;
    setTimeout(() => {
      const out = { ok: true };
      try {
        __setParam('phone', 0.6);                 // 人为给个起点，看切换是否被瞬间覆盖
        playMotion('selfie');
        out.fade = act && act.fade;
        out.snapKeys = act && act.from ? Object.keys(act.from).length : 0;
        __frame(0.016);
        out.p_16ms = +(__getParam('phone') || 0).toFixed(3);
        __frame(0.4);
        out.p_after = +(__getParam('phone') || 0).toFixed(3);
        __actStep(5);                             // 推到动作结束
        out.afterEnd = __actName();               // 应该自动回到 idle
        out.propFaded = +(__getParam('phone') || 0).toFixed(3);
      } catch (e) {
        out.ok = false; out.err = String(e);
      }
      document.title = 'TEST ' + JSON.stringify(out);
    }, 3800);
  })();

  function startFpsGovernor() {
    const apply = () => {
      if (!app) return;
      const now = performance.now();
      const wantSleep = !document.hidden && collapsed
        && (now - lastDirect > GOV.sleepMs) && (now - lastGaze > GOV.sleepMs);
      if (wantSleep && !sleeping) {
        sleeping = true;
        try { app.ticker.stop(); PIXI.Ticker.shared.stop(); } catch (e) { /* ignore */ }
        showBubble('zzZ…', 2600);
        return;
      }
      if (!wantSleep && sleeping) {
        sleeping = false;
        try { app.ticker.start(); PIXI.Ticker.shared.start(); } catch (e) { /* ignore */ }
      }
      if (sleeping) return;
      let fps;
      if (document.hidden) fps = 5;
      else if (now - lastDirect < 12000 || (act && act.name !== 'idle' && !act.loop)) fps = 60;
      else if (now - lastGaze < 4000) fps = 30;
      else fps = 15;
      if (app.ticker.maxFPS !== fps) {
        app.ticker.maxFPS = fps;
        try { PIXI.Ticker.shared.maxFPS = fps; } catch (e) { /* ignore */ }
      }
    };
    window.__wakeGov = apply;
    window.__sleepProbe = () => ({
      sleeping,
      fps: app ? app.ticker.maxFPS : null,
      tickerStarted: app ? app.ticker.started : null
    });
    setInterval(apply, 1500);
    document.addEventListener('visibilitychange', apply);
    ['pointermove', 'pointerdown', 'keydown', 'wheel'].forEach(ev =>
      window.addEventListener(ev, markDirect, { passive: true }));
    window.addEventListener('focus', markDirect);
    apply();
  }

  async function initPet() {
    const area = $('petArea');
    petW = area.clientWidth || 380;
    petH = area.clientHeight || 380;

    app = new PIXI.Application({
      view: $('l2d'),
      width: petW, height: petH,
      backgroundAlpha: 0,
      antialias: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true
    });

    model = await PIXI.live2d.Live2DModel.from('assets/model/c_0120.model3.json', { autoInteract: false });
    app.stage.addChild(model);

    model.scale.set(1);
    model.position.set(0, 0);
    baseW = model.width || model.internalModel.width;
    baseH = model.height || model.internalModel.height;

    measureBBox();
    fitPet();
    playMotion('idle');

    // 布局还没稳定时宠物区可能量到 0，这里补几次
    [60, 200, 500, 1000].forEach(ms => setTimeout(fitPet, ms));
    if (window.ResizeObserver) {
      let rafFit = 0;
      new ResizeObserver(() => {
        cancelAnimationFrame(rafFit);
        rafFit = requestAnimationFrame(fitPet);
      }).observe(area);
    }
    window.__petDump = () => JSON.stringify({
      w: petW, h: petH, baseW, baseH, bbox,
      sx: model.scale.x, x: model.x, y: model.y
    });

    // 视线跟随：鼠标在窗口里时看鼠标；窗口外由 main.py 的 follow_loop 推方向过来
    const gaze = { nx: 0, ny: 0 };
    window.__gaze = (nx, ny) => {
      gaze.nx = nx || 0; gaze.ny = ny || 0;
      lastGaze = performance.now();   // 后端只在光标移动/拖拽时推，这就是活动心跳
      if (sleeping && window.__wakeGov) window.__wakeGov();
    };
    area.addEventListener('mousemove', e => {
      const r = area.getBoundingClientRect();
      gaze.nx = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / Math.max(1, r.width / 2)));
      gaze.ny = Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / Math.max(1, r.height / 2)));
    });

    // 皮肤参数包一层 set/get，Cubism coreModel 只认 setParameterValueById
    skinParams = {
      setValue(id, v) {
        try { model.internalModel.coreModel.setParameterValueById(id, v); } catch (e) { /* ignore */ }
      }
    };
    actCore = model.internalModel.coreModel;
    applySkin();

    app.ticker.add((delta) => {
      if (!model) return;
      // 兜底：任何提取/离屏渲染都可能把 renderer 清色改成不透明黑，
      // 每帧压回 alpha=0，别让窗口变成一块黑板。
      const bg = app.renderer.background;
      if (bg && bg.alpha !== 0) bg.alpha = 0;
      const w2 = area.clientWidth, h2 = area.clientHeight;
      model.focus(gaze.nx * w2 * 0.45, gaze.ny * h2 * 0.35);
      // 顺序不能乱：先减掉上一帧的表情叠加量，再让动作/皮肤用绝对值覆盖，
      // 最后才叠加本帧表情。反了会累积漂移或表情被动作冲掉。
      expRestore();
      tickAct((delta || 1) / 60);
      stepPropFade((delta || 1) / 60);   // 道具淡出要排在动作之后
      stepSplash((delta || 1) / 60);     // 喷水粒子独立于模型参数
      applySkin();
      expApply();
    });

    // 每隔一会儿轮播一个待机动作（洗牌队列，播完回 idle，不会一直重样）
    setInterval(() => {
      if (document.hidden) return;
      idleAction();
    }, 16000);

    // 偶尔自言自语（v281 #11：这类不走模型的气泡提醒间隔拉长，75s → 180s，不再频繁打扰）
    setInterval(() => {
      if (document.hidden || isFocusing()) return;
      if (Math.random() < 0.3) showBubble(TALKS[(Math.random() * TALKS.length) | 0], 3000);
    }, 180000);

    startFpsGovernor();
  }

  function fitPet() {
    if (!model || !app) return;
    const area = $('petArea');
    const w = area.clientWidth, h = area.clientHeight;
    if (w <= 0 || h <= 0) return;
    app.renderer.resize(w, h);

    const cw = baseW * bbox.w;          // 角色实际宽（模型单位）
    const ch = baseH * bbox.h;          // 角色实际高
    const zoom = DB.zoom || 1;          // 用户滚轮缩放，记忆在 localStorage
    // 收起态底部有 #miniBar（说一句气泡 + 时间框），它是 absolute 浮层。
    // 角色原来按整窗高度贴底，桌面和身体就正好被底栏压住；
    // 这里把可用高度扣掉底栏，角色整体上移，底栏落在它脚下。
    const bar = $('miniBar');
    const padBottom = (document.body.classList.contains('collapsed') && bar && !bar.hidden)
      ? Math.round(bar.getBoundingClientRect().height) + 6 : 0;
    const availH = Math.max(120, h - padBottom);
    let s = Math.min(w / cw, (availH * 0.98) / ch) * zoom;
    // 换装/动作改到面板内页后，角色不再被浮层遮挡，这里不需要为菜单让位。
    model.scale.set(s);
    // 把内容框中心对齐水平中线，底边贴住宠物区底部
    model.x = w / 2 - (bbox.x * baseW + cw / 2) * s;
    model.y = availH - (bbox.y * baseH + ch) * s;
    petW = w; petH = h;
    // 角色头顶在宠物区里的 y（角色底边贴底，所以顶部 = h - 高度）
    petTopY = availH - ch * s;
    layoutMenus();
    placeDeskTools();
    fitHead();
    refreshHitRects();
  }

  /* 顶部那一行（时钟 + 7 个工具按钮）在窄面板里会顶出去，
     最右的 ✕ 落到面板外 → 命中矩形不覆盖 → 点不到。
     这里量一次实际溢出量，超了就加 .tight 收成小一号（CSS 里定义的紧凑档）。
     注意两点：
     1) 不能量 #head.scrollWidth —— flex 会把时钟压扁，scrollWidth 恒等于 clientWidth；
        按钮组是 flex:0 0 auto（不收缩），量它才准。
     2) 紧凑档本身会改变按钮宽度，所以「自然宽度」只在首次量一次并缓存，
        否则会永远在 tight / 不 tight 之间来回抖。 */
  let headNeedW = 0;
  function fitHead() {
    const pn = $('panel'), hd = $('head'), wb = $('wbtns'), cb = $('clockBox');
    if (!pn || !hd || !wb) return;
    if (hd.clientWidth <= 0) return;          // 面板还没排版，等 ResizeObserver 再来
    if (!headNeedW) {
      const wasTight = pn.classList.contains('tight');
      pn.classList.remove('tight');
      // 时钟块的真实宽度要量出来：估 104 会偏小 30px 左右，
      // 导致「明明溢出了却不加 tight」（680 宽窗口就这么漏过）。
      headNeedW = wb.scrollWidth + (cb ? cb.scrollWidth : 120) + 8;
      if (wasTight) pn.classList.add('tight');
    }
    const want = headNeedW > hd.clientWidth;
    if (want !== pn.classList.contains('tight')) {
      pn.classList.toggle('tight', want);
      refreshHitRects();
    }
  }

  /* 面板宽度会随「展开 / 收起 / 窗口缩放」变化，宽了就重新判一次紧凑档，
     否则刚启动时面板还是 0 宽，判成「不溢出」，之后一路都溢出。 */
  function watchHead() {
    try {
      let raf = 0;
      const ro = new ResizeObserver(() => {
        if (raf) return;
        raf = requestAnimationFrame(() => { raf = 0; fitHead(); });
      });
      const pn = $('panel');
      if (pn) ro.observe(pn);
      window.addEventListener('resize', () => { setTimeout(fitHead, 100); });
    } catch (e) { /* 老浏览器没有 ResizeObserver，靠 resize 兜底 */ }
  }

  /* 动作页的网格高度跟着宠物区走（面板内页，滚动在面板里完成） */
  function layoutMenus() {
    const ag = $('actGrid');
    if (ag) ag.style.maxHeight = Math.max(80, Math.round((petH || 400) - 120)) + 'px';
  }

  /* —— 鼠标穿透矩形上报 ——
     透明置顶窗口会挡住下面的点击。原生层每 40ms 轮询全局光标，
     命中这些矩形（面板/迷你底栏/角色包围盒）才收鼠标，否则整窗穿透。
     小窗那行输入以前没上报，点在输入框上会被当成「摸桌宠」——
     v127 起 #miniBar（气泡/输入行）和 #bubble 也算 UI，点它们不再穿透。 */
  const SOLID_SEL = '#panel, #miniBar, #miniClock, #bubble, #todoDatePicker, #miniChat, #fxFloat, #usageBadge, #deskTools, #todayPop, #weekPop, #miniRecall, #usagePop';
  window.__solidSel = SOLID_SEL;          // 验收脚本用它核对「输入区算不算 UI」
  window.__refreshHitRects = refreshHitRects;

  function isHitElementVisible(el) {
    if (!el || !el.getBoundingClientRect) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || el.hidden) return false;
    const cs = getComputedStyle(el);
    const ancestors = [];
    let node = el.parentElement;
    while (node && node !== document.documentElement) {
      ancestors.push(getComputedStyle(node));
      node = node.parentElement;
    }
    const P = window.WP_PURE || {};
    if (P.hitRectVisible) return P.hitRectVisible(r, cs, ancestors);
    return cs.display !== 'none' && cs.visibility !== 'hidden' && cs.opacity !== '0' && cs.pointerEvents !== 'none';
  }

  function refreshHitRects() {
    const rects = [];
    try {
      document.querySelectorAll(SOLID_SEL).forEach(el => {
        // 气泡淡出后文本仍在 DOM 里、日期弹层 hidden 后也可能保留尺寸；
        // 只按 width/height 上报会让一块看不见的旧矩形继续吃掉点击。
        if (el.id === 'bubble' && !el.classList.contains('show')) return;
        if (!isHitElementVisible(el)) return;
        const r = el.getBoundingClientRect();
        const cs = getComputedStyle(el);
        let pad = 6;
        if (el.id === 'panel') pad = 22;
        else if (el.id === 'bubble' || el.id === 'todoDatePicker') pad = 10;
        else if (['todayPop', 'weekPop', 'miniRecall', 'usagePop', 'miniChat'].includes(el.id)) pad = 12;
        const radius = parseFloat(cs.borderTopLeftRadius) || 0;
        rects.push({ x: r.left, y: r.top, w: r.width, h: r.height, kind: 'ui', pad, radius });
      });
    } catch (e) { /* ignore */ }
    // 弹出菜单已改到面板内页（dress/act 两个 .view），矩形天然被 #panel 覆盖，无需单独上报。
    try {
      const r = whaleCssRect();
      if (r && r.w > 0 && r.h > 0) rects.push({ x: r.x, y: r.y, w: r.w, h: r.h, kind: 'whale' });
    } catch (e) { /* ignore */ }
    try {
      const a = api();
      if (a && a.update_rects) a.update_rects(rects);
    } catch (e) { /* ignore */ }
  }

  let hitWatchersBound = false;
  let hitRectFrame = 0;
  function scheduleHitRects() {
    if (hitRectFrame) return;
    hitRectFrame = requestAnimationFrame(() => {
      hitRectFrame = 0;
      refreshHitRects();
    });
  }
  function bindHitRectWatchers() {
    if (hitWatchersBound || typeof MutationObserver === 'undefined') return;
    hitWatchersBound = true;
    try {
      const mo = new MutationObserver(scheduleHitRects);
      const attrOpt = { attributes: true, attributeFilter: ['class', 'hidden'] };
      mo.observe(document.documentElement, attrOpt);
      mo.observe(document.body, attrOpt);
      document.querySelectorAll(SOLID_SEL).forEach(el => {
        mo.observe(el, {
          subtree: true,
          childList: true,
          characterData: true,
          attributes: true,
          attributeFilter: ['class', 'hidden', 'style']
        });
      });
      if (typeof ResizeObserver !== 'undefined') {
        const ro = new ResizeObserver(scheduleHitRects);
        document.querySelectorAll(SOLID_SEL + ', #petArea').forEach(el => ro.observe(el));
      }
      window.addEventListener('resize', scheduleHitRects);
      document.addEventListener('transitionend', scheduleHitRects, true);
    } catch (e) { /* 观察器只是加速更新，失败时仍有布局节点的定时刷新 */ }
  }
  bindHitRectWatchers();

  /* ================= 自由搭配（换装） =================
     模型自带一批「外观参数」（exp3 里的装扮开关），但 model3.json 没注册
     Expressions，pixi-live2d-display 调 expression() 是空转。
     所以这里每帧直接写 coreModel 参数。
     旧版是 48 套写死的预设（眼镜+头饰打包卖），不能自由组合。
     现在按部位拆开：每个部位单选，四个部位任意组合，还能再点一次取消。 */

  // 配色是一行色点，不占手风琴的高度（面板只有 140px 可视高）

  // 菜单里显示的短名（数据 key 用原文件名）

  const wearLabel = n => WEAR_SHORT[n] || n;

  // 所有部位用到的参数并集 —— 每帧先整体清零再叠加，避免换装残留
  const WEAR_KEYS = [...new Set(
    WEAR_PARTS.flatMap(pt => pt.opts.flatMap(o => (((window.EXPRESSIONS || {})[o] || {}).Parameters) || []))
      .map(x => x.Id)
  )];

  let skinParams = null;   // coreModel 引用，模型加载后设置

  /* 动作正在驱动的参数集合。换装系统每帧会把这批参数整体清零再叠加，
     而番茄酱/开瓶盖/喷水用的正是同一批（danbaoX/Y/z、phone2/4/6、pengshui），
     于是动作画出来的道具当帧就被抹掉，看起来「点了没反应」。
     规则：非待机动作播放期间，它驱动的参数优先，换装暂时让位；
     动作结束回到待机后自动恢复。 */
  let actIds = null;

  /* 旧版本存的是 DB.skin（48 套写死预设的 id），现在改成自由搭配。
     首次升级时没法百分百还原（预设是参数组合，没有部位信息），
     所以只做「干净初始化」：DB.wear 为空 = 原味，用户自己重新搭。 */
  function migrateWear() {
    if (!DB.wear || typeof DB.wear !== 'object') DB.wear = {};
  }

  /* v242：深浅色只在 <html data-theme> 上打标，样式全部在 style.css 的暗色块里。
     桌面宠物透明窗本身不改，只影响面板/聊天/设置/独立聊天窗。 */
  function applyUiTheme() {
    const dark = !!(DB && DB.uiTheme === 'dark');
    try {
      document.documentElement.dataset.theme = dark ? 'dark' : 'light';
      document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
    } catch (e) {}
    ['uiDark', 'chatDark'].forEach(id => {
      const el = $(id);
      if (el) el.checked = dark;
    });
    const lb = $('uiDarkLabel');
    if (lb) lb.textContent = dark ? '深色模式已开启' : '浅色模式';
  }
  window.__applyUiTheme = applyUiTheme;

  function applySkin(remember) {
    migrateWear();
    if (skinParams) {
      // 1) 先把这个部位体系用到的参数全清零（动作正在用的参数除外）
      for (const k of WEAR_KEYS) {
        if (actIds && actIds.has(k)) continue;
        try { skinParams.setValue(k, 0); } catch (e) {}
      }
      // 2) 再把各部位选中的装扮叠加回去（头饰可同时戴 2 件，值是数组）
      for (const part of WEAR_PARTS) {
        if (part.theme) continue;                    // 配色走滤镜，不写参数
        const raw = DB.wear[part.id];
        const sels = Array.isArray(raw) ? raw : (raw ? [raw] : []);
        for (const sel of sels) {
          const e = (window.EXPRESSIONS || {})[sel];
          if (!e) continue;
          for (const pp of e.Parameters) {
            if (actIds && actIds.has(pp.Id)) continue;
            try { skinParams.setValue(pp.Id, +pp.Value || 0); } catch (err) {}
          }
        }
      }
    }
    applyTheme();
    if (remember) saveDB();
  }

  /* 模型只有一套衣服贴图（作者没做第二套），所以「更多衣服」改成「整套配色」：
     渲染层滤镜试过两轮都不行（pixi 精简包没有 ColorMatrixFilter；自己写 PIXI.Filter
     能挂上、能编译，但 pixi-live2d-display 的 mesh 渲染路径不经过容器 filter，
     像素完全不变）。最后用 CSS filter 直接作用在 canvas 上 —— 由合成器处理，
     不占 JS/GL 主流程，而且一定生效。canvas 里只有角色，不波及 HTML 界面。 */


  function applyTheme() {
    const cv = (app && app.view) || document.querySelector('#l2d canvas');
    if (!cv) return;
    cv.style.filter = (DB.theme && THEMES[DB.theme]) || '';
  }

  /* 手风琴保留：面板高度也就 330px，四个部位全展开要 500+px。
     折叠后 4 行标题 + 一个部位的 3 列网格刚好一屏放得下。 */
  let wearOpen = '';        // 当前展开的部位 id
  // 面板当前视图 / 进入换装、动作页之前的视图（返回时回到它）
  let curTab = 'cal';
  let prevTab = 'cal';

  /* 统一视图切换。
     日历/打卡/… 有各自的 tab 按钮；换装和动作是从顶部 ✿/▶ 进的内页，
     没有对应 tab，所以切过去时把所有 tab 的 on 清掉（不假装高亮某一页）。 */
  function goView(name) {
    if (name === 'dress' || name === 'act') prevTab = curTab;
    document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x.dataset.tab === name));
    curTab = name;
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('on', v.dataset.view === name));
    renderFxFloat();          // 切页时决定要不要显示角落的小倒计时
    /* 导入面板现在浮在整窗上：切走就收起来，别让它挡着日历 */
    if (name !== 'more') {
      const imp = $('csImport');
      if (imp && !imp.hidden) closeImport();
    }
    const pn = $('panel');
    if (pn) {
      pn.classList.toggle('chatmode', curTab === 'chat');
      // 换装/动作是内页，顶部那排 tab 在这两页没用；隐藏它把 44px 让给内容
      pn.classList.toggle('subview', curTab === 'dress' || curTab === 'act');
    }
    // 按需渲染，避免开机就画全部（面板小、数据多时明显掉帧）
    if (name === 'ck') renderCheckin();
    if (name === 'focus') { fxRender(); if (typeof renderFxEnd === 'function') renderFxEnd(); }
    if (name === 'todo') renderTodo();
    if (name === 'more') { subShow(''); refreshMoreCounts(); }
    if (name === 'chat') { chatRender(); chatMarkRead(true); }
    if (name === 'dress') {
      renderSkinMenu();
    }
    if (name === 'act') renderActGrid();
    setTimeout(refreshHitRects, 40);
  }

  function renderSkinMenu() {
    const pane = $('dressPane');
    if (!pane) return;
    migrateWear();
    // 4 个部位排成 2×2 网格（竖排 4 行 + 展开区在 146px 的可视高度里放不下）
    const heads = WEAR_PARTS.map(part => {
      const raw = DB.wear[part.id];
      const sels = Array.isArray(raw) ? raw : (raw ? [raw] : []);
      const open = wearOpen === part.id;
      const has = sels.length > 0;
      const valText = has
        ? (part.multi ? sels.map(wearLabel).join(' + ') : wearLabel(sels[0]))
        : '未选';
      return '<button class="parthead' + (open ? ' open' : '') + (has ? ' has' : '') +
        '" data-open="' + part.id + '">' +
        '<span class="pic">' + part.icon + '</span>' +
        '<span class="ptext"><b>' + part.name + '</b><i>' + valText + '</i></span>' +
        '</button>';
    }).join('');

    const cur = WEAR_PARTS.find(pt => pt.id === wearOpen);
    let chips = '';
    if (cur) {
      const raw = DB.wear[cur.id];
      const sels = Array.isArray(raw) ? raw : (raw ? [raw] : []);
      chips = '<div class="partchips" data-row="' + cur.id + '">' +
        cur.opts.map(o => {
          const on = sels.includes(o);
          return '<button class="chip' + (on ? ' on' : '') + '" data-part="' + cur.id +
            '" data-val="' + o + '">' + wearLabel(o) + '</button>';
        }).join('') + '</div>';
    } else {
      chips = '<div class="chipempty">上面选一个部位，这里挑具体款式</div>';
    }

    const dots = THEME_DOTS.map((t, i) =>
      '<button class="dot' + (DB.theme === t.n || (!DB.theme && t.n === '原色') ? ' on' : '') +
      '" data-theme="' + t.n + '" title="' + t.n + '" style="--c:' + t.c +
      ';background-image:url(assets/theme_' + i + '.png)"></button>'
    ).join('');
    pane.innerHTML =
      '<div class="themerow">' + dots +
      '<button class="wearnaked" data-naked="1">全部脱掉</button></div>' +
      '<div class="partgrid">' + heads + '</div>' +
      '<div class="chipbox">' + chips + '</div>';
  }

  function bindSkins() {
    const pane = $('dressPane');
    if (!pane) return;
    renderSkinMenu();
    pane.addEventListener('click', e => {
      if (e.target.closest('[data-naked]')) {
        DB.wear = {};
        DB.theme = '';
        applySkin(true); renderSkinMenu();
        showBubble('都脱掉啦', 1100);
        return;
      }
      const oh = e.target.closest('[data-open]');
      if (oh) {
        const id = oh.dataset.open;
        wearOpen = (wearOpen === id) ? '' : id;
        renderSkinMenu();
        // 面板可视高度有限，展开后把选项区滚进视野，否则只看到一排标题
        if (wearOpen) setTimeout(() => {
          const v = pane.closest('.view');
          const el = pane.querySelector('[data-row="' + wearOpen + '"]');
          if (v && el) {
            const top = el.getBoundingClientRect().top - v.getBoundingClientRect().top + v.scrollTop;
            v.scrollTop = Math.max(0, top - 6);
          }
        }, 40);
        return;
      }
      const dt = e.target.closest('[data-theme]');
      if (dt) {
        const n = dt.dataset.theme;
        DB.theme = (n === '原色' || DB.theme === n) ? '' : n;
        applyTheme(); saveDB(); renderSkinMenu();
        showBubble(DB.theme ? '换成「' + n + '」配色' : '回到原色', 1000);
        return;
      }
      const b = e.target.closest('[data-part]');
      if (!b) return;
      const part = b.dataset.part, val = b.dataset.val;
      const cfg = WEAR_PARTS.find(x => x.id === part);

      DB.wear = DB.wear || {};
      if (cfg && cfg.multi) {
        // 可叠穿部位：点一次戴上/取下，最多 cfg.multi 件（满了顶掉最早的那件）
        let arr = Array.isArray(DB.wear[part]) ? DB.wear[part].slice() : (DB.wear[part] ? [DB.wear[part]] : []);
        const i = arr.indexOf(val);
        if (i >= 0) arr.splice(i, 1);
        else { if (arr.length >= cfg.multi) arr.shift(); arr.push(val); }
        DB.wear[part] = arr;
        applySkin(true); renderSkinMenu();
        showBubble(i >= 0 ? '取下「' + wearLabel(val) + '」' : '戴上「' + wearLabel(val) + '」', 1000);
        return;
      }

      // 同一个再点一次 = 脱下
      DB.wear[part] = (DB.wear[part] === val) ? '' : val;
      applySkin(true);
      renderSkinMenu();
      showBubble(DB.wear[part] ? '戴上「' + wearLabel(val) + '」' : '取下「' + wearLabel(val) + '」', 1000);
    });
    const btn = $('btnSkin');
    if (btn) btn.addEventListener('click', ev => {
      ev.stopPropagation();
      // 再点一次同一个按钮 = 回上一步，不用专门找返回键
      goView(curTab === 'dress' ? prevTab : 'dress');
    });
    const back = $('dressBack');
    if (back) back.addEventListener('click', () => goView(prevTab));
  }

  function bindActs() {
    // 动作页的静态结构写在 index.html 里（面板内页，不再动态塞浮层）
    renderActGrid();
    const grid = $('actGrid');
    if (grid) grid.addEventListener('click', e => {
      const f = e.target.closest('[data-feed]');
      if (f) { feedPet(); return; }
      const x = e.target.closest('[data-exp]');
      if (x) {
        playExp(x.dataset.exp, 4200);
        showBubble('「' + x.dataset.exp + '」', 1100);
        return;
      }
      const b = e.target.closest('[data-act]');
      if (!b) return;
      const id = b.dataset.act;
      const cfg = ACTS.find(a => a.id === id);
      const isLoop = !!(cfg && cfg.loop);
      playMotion(id, { loop: isLoop, onEnd: () => { if (!act) playMotion('idle'); } });
      grid.querySelectorAll('.actbtn').forEach(y => y.classList.toggle('on', y.dataset.act === id));
      showBubble('好哒～ 表演「' + (cfg ? cfg.name : id) + '」', 1300);
    });
    document.querySelectorAll('.acttab').forEach(t => {
      t.addEventListener('click', () => {
        actTab = t.dataset.acttab;
        document.querySelectorAll('.acttab').forEach(x => x.classList.toggle('on', x.dataset.acttab === actTab));
        renderActGrid();
      });
    });
    const btn = $('btnAct');
    if (btn) btn.addEventListener('click', ev => {
      ev.stopPropagation();
      goView(curTab === 'act' ? prevTab : 'act');
    });
    const back = $('actBack');
    if (back) back.addEventListener('click', () => goView(prevTab));
  }

  function renderActGrid() {
    const grid = $('actGrid');
    if (!grid) return;
    if (actTab === 'act') {
      grid.innerHTML = ACTS.map(a =>
        '<button class="actbtn' + (act && act.name === a.id ? ' on' : '') +
        '" data-act="' + a.id + '">' + a.name + '</button>').join('') +
        '<button class="actbtn feed" data-feed="1">投喂</button>';
    } else {
      grid.innerHTML = EMOTES.filter(n => EXPR()[n]).map(n =>
        '<button class="actbtn' + (n === emoteName ? ' on' : '') +
        '" data-exp="' + n + '">' + expLabel(n) + '</button>').join('');
    }
  }





  /* ================= 表情播放器 =================
     model.expression() 同样是空转：c_0120.model3.json 里根本没有 Expressions 段
     （FileReferences 只有 Moc/Textures/Physics/DisplayInfo/Motions），
     所以以前所有 setExp() 调用都是死代码 —— 那 44 个 exp3.json 从没被加载过。
     现在直接读它们（assets/vendor/expressions.js），按 exp3 的语义自己写参数。
     exp3 全是 Blend=Add：value 应叠加在「当前基础值」上，
     所以每帧要先把自己上一帧加的量减回去（expRestore），再叠新的，
     否则非动作驱动的参数会逐帧累积漂移。ticker 里的顺序必须是：
       expRestore → tickAct → applySkin → expApply
     先还原，动作和皮肤用绝对值覆盖，最后才叠加表情。 */
  const EXPR = () => window.EXPRESSIONS || {};

  // 情绪/面孔：短暂播放（脸、眉、眼、嘴）

  // 长名字在 2 列小按钮里放不下，显示时用短名（数据 key 仍是原名）

  const expLabel = n => EXP_SHORT[n] || n;

  let emoteName = '';        // 当前情绪名
  let emoteUntil = 0;        // 到期时间戳
  let expLast = [];          // 上一帧写入的 [id, delta]
  let actTab = 'act';        // 动作菜单当前页

  function pGet(id) { try { return actCore ? actCore.getParameterValueById(id) : 0; } catch (e) { return 0; } }
  function pSet(id, v) { try { if (actCore) actCore.setParameterValueById(id, v); } catch (e) {} }

  // 把上一帧叠加的量减回去，回到「动作/皮肤写出来」的基础值
  function expRestore() {
    if (!expLast.length) return;
    for (const it of expLast) pSet(it[0], pGet(it[0]) - it[1]);
    expLast = [];
  }
  function expActiveList() {
    const list = [];
    if (emoteName) {
      if (performance.now() > emoteUntil) { emoteName = ''; reflectExpMenu(); }
      else { const e = EXPR()[emoteName]; if (e) list.push(e.Parameters); }
    }
    return list;
  }
  function expApply() {
    const groups = expActiveList();
    if (!groups.length) return;
    for (const ps of groups) {
      for (const p of ps) {
        const v = +p.Value || 0;
        const id = p.Id;
        if (p.Blend === 'Overwrite') pSet(id, v);
        else if (p.Blend === 'Multiply') pSet(id, pGet(id) * v);
        else { pSet(id, pGet(id) + v); expLast.push([id, v]); }
      }
    }
  }
  // 播一个情绪（ms 后自动消失；不传就用 3200）
  function playExp(name, ms) {
    if (!EXPR()[name]) return false;
    emoteName = name;
    emoteUntil = performance.now() + (ms || 3200);
    reflectExpMenu();
    return true;
  }
  function reflectExpMenu() {
    const grid = $('actGrid');
    if (!grid || actTab !== 'exp') return;
    grid.querySelectorAll('[data-exp]').forEach(b => b.classList.toggle('on', b.dataset.exp === emoteName));
  }

  function setExp(name, ms) {
    playExp(name, ms);          // 走自研播放器，不再碰 model.expression()
  }

  /* ================= 动作播放器 =================
     模型自带的 model.motion() 在这个打包环境里是空转（motionGroups 全空），
     所以直接解析 motion3.json 曲线，逐帧把值写进 coreModel 参数。 */

  let act = null;        // { data, t, dur, loop, onEnd }
  let actCore = null;    // coreModel 引用

  // motion3 曲线求值：时间 t -> 参数值
  function evalCurve(seg, t) {
    const n = seg.length;
    if (n < 3) return 0;
    let curT = seg[0], curV = seg[1], i = 2;
    while (i < n) {
      const type = seg[i++];
      if (type === 2) {                    // 阶跃
        const t1 = seg[i++], v1 = seg[i++];
        if (t <= t1) return curV;
        curT = t1; curV = v1; continue;
      }
      if (type === 0) {                    // 线性
        const t1 = seg[i++], v1 = seg[i++];
        if (t <= t1) {
          const d = t1 - curT;
          return d > 0 ? curV + (v1 - curV) * ((t - curT) / d) : v1;
        }
        curT = t1; curV = v1; continue;
      }
      if (type === 1) {                    // 贝塞尔
        const c1x = seg[i++], c1y = seg[i++], c2x = seg[i++], c2y = seg[i++],
              t1 = seg[i++], v1 = seg[i++];
        if (t <= t1) {
          const span = t1 - curT;
          if (span <= 0) return v1;
          const x = (t - curT) / span;
          let s = x;
          for (let k = 0; k < 8; k++) {
            const inv = 1 - s;
            const bx = 3 * inv * inv * s * c1x + 3 * inv * s * s * c2x + s * s * s;
            const dbx = 3 * inv * inv * c1x + 6 * inv * s * (c2x - c1x) + 3 * s * s * (1 - c2x);
            if (Math.abs(dbx) < 1e-6) break;
            s -= (bx - x) / dbx;
            if (s < 0) s = 0; if (s > 1) s = 1;
          }
          const inv = 1 - s;
          const by = 3 * inv * inv * s * c1y + 3 * inv * s * s * c2y + s * s * s;
          return curV + (v1 - curV) * by;
        }
        curT = t1; curV = v1; continue;
      }
      break;
    }
    return curV;
  }

  /* 一次性道具参数：动作播完必须清零，否则会一直留在画面上
     （自拍的手机会一直举着、番茄酱的蛋包饭一直留在桌上、喷水一直喷）。
     注意：这里不能包含皮肤参数（mozhua/cc2/fx1/shouji/jingyu/ParamCheekXX 等）。 */
  const PROP_RESET = [
    'Param70',                                            // aidale 的大锤
    'danbaofan', 'danbaofan2', 'danbaoX', 'danbaoY', 'danbaoz',   // 蛋包饭
    'phone', 'phone2', 'phone3', 'phone4', 'phone5', 'phone6', 'phone7', 'phone8',
    'maoshou', 'maoshou2', 'maoshou3', 'maoshou4', 'maoshou5', 'maoshou6', 'maoshou7',
    'paopao', 'paopao2', 'paopao3', 'paopao4', 'paopao5',
    'chuipaopao', 'chuipaopao1', 'chuipaopao2', 'chuipaopao3', 'chuipaopao4',
    'chuipaopao5', 'chuipaopao6', 'chuipaopao7',
    'point', 'pointX', 'pointY', 'pointY2', 'pointZ', 'pointZ2',
    'ji', 'bi', 'pi', 'chehui', 'pengshui', 'aixing', 'keyboard', 'baleite'
  ];
  /* 某些动作里混着不想要的彩蛋时，播放时可以按住这些参数（不写曲线值，强制 0）。
     目前留空 —— aidale 的「大锤敲头」保留成偶尔的彩蛋，靠待机轮播降频，
     而不是删掉（鱼汤 11-25 决定）。 */
  const ACT_MUTE = {};

  /* ================= 动作衔接 =================
     以前 playMotion 直接把 t=0 的曲线值写到参数上：上一帧还在做动作 A，
     这一帧瞬间变成 B 的第一帧 → 姿态跳变，看起来就是「抽搐」。
     Live2D 官方 fade 语义：切换时 A 的淡出与 B 的淡入同时开始，
     混合期长度由 B 的淡入时长决定（未设置时默认 1 秒）。
     这里没有用 Cubism 的 MotionManager（本项目是直接写 coreModel 参数），
     所以按同一语义自己实现：
       1) 切换瞬间快照当前参数值；
       2) 开头 FADE 秒内用 smoothstep 权重从快照混到新曲线。
     用 smoothstep 而不是线性，是因为线性混合在两端会有明显的速度突变，
     动作起步仍然「顿」一下。 */
  const FADE_IN = 0.28;     // 普通动作
  const FADE_IDLE = 0.36;   // 回到待机收得更慢一点，自然
  const PROP_FADE = 0.22;   // 一次性道具消失的时长
  // 单帧允许走完值域的比例：约 7 帧（0.11s）走完全程。
  // 模型里存在 0.04s 内从 360 掉到 0 的曲线（ParamCheek28），
  // 60fps 下只有 2~3 帧，渲染出来就是脸上「抽一下」。限速后变成快速收拢。
  const LIMIT_RATIO = 0.15;

  /* 曲线的值域（含贝塞尔控制点，宁可放宽覆盖过冲） */
  function curveRange(seg) {
    let mn = Infinity, mx = -Infinity;
    if (seg.length < 2) return 0;
    mn = Math.min(mn, seg[0]); mx = Math.max(mx, seg[0]);
    mn = Math.min(mn, seg[1]); mx = Math.max(mx, seg[1]);
    let i = 2;
    while (i < seg.length) {
      const ty = seg[i++];
      if (ty === 0 || ty === 2) { i++; const v = seg[i++]; mn = Math.min(mn, v); mx = Math.max(mx, v); }
      else if (ty === 1) {
        const c1y = seg[i + 1], c2y = seg[i + 3], v1 = seg[i + 5];
        i += 6;
        mn = Math.min(mn, c1y, c2y, v1); mx = Math.max(mx, c1y, c2y, v1);
      } else break;
    }
    return mx - mn;
  }

  function smoothstep(x) {
    x = x < 0 ? 0 : (x > 1 ? 1 : x);
    return x * x * (3 - 2 * x);
  }

  /* 动作结束后，一次性道具（手机/蛋包饭/泡泡…）不能「啪」地没了：
     原来是单帧直接清零，视觉上像眨眼间被抽走。改成 0.22s 降到 0。 */
  let propFade = null;      // { from: {id: 起始值}, t, dur }

  function startPropFade() {
    if (!actCore) { propFade = null; return; }
    const from = {};
    let any = false;
    for (const id of PROP_RESET) {
      try {
        const v = actCore.getParameterValueById(id);
        if (v) { from[id] = v; any = true; }
      } catch (e) { /* ignore */ }
    }
    propFade = any ? { from, t: 0, dur: PROP_FADE } : null;
  }

  function stepPropFade(dt) {
    if (!propFade || !actCore) return;
    propFade.t += dt;
    const w = 1 - smoothstep(propFade.t / propFade.dur);   // 1 → 0
    for (const id in propFade.from) {
      try { actCore.setParameterValueById(id, propFade.from[id] * w); } catch (e) { /* ignore */ }
    }
    if (propFade.t >= propFade.dur) propFade = null;
  }

  /* 喷水的视觉：模型里 pengshui 是空参数（作者没绑图形），水花用 PIXI 粒子层补。
     只在 splash 动作 0.22~0.80s 窗口从嘴部喷出一束水滴，重力下落 + 渐隐。
     粒子挂在 stage 最上层，不碰模型参数，和物理/动作播放器零冲突。 */
  let splashFx = null;   // {t, drops:[{x,y,vx,vy,life,r}]}
  let splashG = null;    // PIXI.Graphics
  function splashOrigin() {
    // 嘴部大致位置：角色水平居中、垂直约 55% 身高（头身比决定的嘴线），跟随缩放/位移
    return { x: model.x + petW * 0.5, y: model.y + petH * 0.55 };
  }
  function startSplash() {
    if (!app) return;
    if (!splashG) { splashG = new PIXI.Graphics(); app.stage.addChild(splashG); }
    splashFx = { t: 0, drops: [] };
  }
  function stepSplash(dt) {
    if (!splashFx || !splashG) return;
    const f = splashFx; f.t += dt;
    if (f.t > 0.22 && f.t < 0.80) {
      const o = splashOrigin();
      for (let i = 0; i < 4; i++) {
        f.drops.push({
          x: o.x + (Math.random() - 0.5) * 8, y: o.y + (Math.random() - 0.5) * 6,
          vx: 70 + Math.random() * 160, vy: -210 - Math.random() * 130,
          life: 0.8 + Math.random() * 0.4, r: 2.0 + Math.random() * 2.6
        });
      }
    }
    splashG.clear();
    for (let i = f.drops.length - 1; i >= 0; i--) {
      const d = f.drops[i];
      d.life -= dt; if (d.life <= 0) { f.drops.splice(i, 1); continue; }
      d.vy += 620 * dt; d.x += d.vx * dt; d.y += d.vy * dt;
      const a = Math.min(1, d.life / 0.5);
      splashG.beginFill(0x8fd0f0, a * 0.9).drawCircle(d.x, d.y, d.r).endFill();
      splashG.beginFill(0xffffff, a * 0.5).drawCircle(d.x - d.r * 0.3, d.y - d.r * 0.3, d.r * 0.4).endFill();
    }
    if (f.t > 1.6 && !f.drops.length) { splashFx = null; splashG.clear(); }
  }
  window.__splashProbe = () => (splashFx ? { t: +splashFx.t.toFixed(2), n: splashFx.drops.length } : null);

  function tickAct(dt) {
    if (!act || !actCore) return;
    act.t += dt * (act.speed || 1);
    let t = act.t;
    if (act.pingpong) {
      // 待机动画首尾姿态不一致（实测回绕处单帧参数跳变 355，正常帧只有 13），
      // 直接 t % dur 回绕会瞬间「跳帧」。改为正放→倒放交替：
      // 走到末尾后沿原路倒回去，位置和姿态在折返点天然连续，不会有任何跳变。
      const P = act.dur * 2;
      if (act.t >= P) act.t = act.t % P;
      t = act.t <= act.dur ? act.t : (2 * act.dur - act.t);
    }
    const mute = ACT_MUTE[act.name] || [];
    const fade = act.fade || 0;
    const from = act.from || {};
    // 淡入权重按「进入本动作后的累计时间」算，不能用曲线时间 tt：
    // 循环动作回绕时 tt 会突然变小，会被误判成刚起步又重新淡入一遍。
    const w = (fade > 0 && act.t < fade) ? smoothstep(act.t / fade) : 1;
    const last = act.last || (act.last = Object.assign({}, from));
    const limit = act.limit || {};
    const writeFrame = tt => {
      for (const c of act.data.Curves) {
        if (c.Target !== 'Parameter') continue;
        if (mute.indexOf(c.Id) >= 0) continue;          // 屏蔽彩蛋参数
        let v = evalCurve(c.Segments, tt);
        const f = from[c.Id];
        if (w < 1 && f !== undefined) v = f * (1 - w) + v * w;
        // 陡变限速：模型里个别曲线 0.04s 内跨完整值域，直接写会「抽」一下
        const lim = limit[c.Id], pv = last[c.Id];
        if (lim > 0 && pv !== undefined) {
          const d = v - pv;
          if (d > lim) v = pv + lim;
          else if (d < -lim) v = pv - lim;
        }
        last[c.Id] = v;
        try { actCore.setParameterValueById(c.Id, v); } catch (e) {}
      }
      for (const id of mute) { try { actCore.setParameterValueById(id, 0); } catch (e) {} }
    };
    if (t >= act.dur) {
      if (act.loop) { act.t = t = t % act.dur; }
      else {
        // 播完：写末帧（跳过屏蔽项），再把一次性道具淡出，交还控制权
        writeFrame(act.dur);
        const cb = act.onEnd; act = null; actIds = null;
        if (cb) cb();
        // 以前动作播完 act 就是 null，没人再写参数 → 人物定格在最后一帧，
        // 看起来像「做完一个动作就不动了」。这里统一自动回到待机。
        if (!act) playMotion('idle');
        // 淡出必须在 playMotion 之后启动：playMotion 会清掉旧的淡出状态，
        // 若先启动就会被它一并清空（手机/蛋包饭将永远停在原位）。
        // 只有回到 idle 时才淡出，若 onEnd 又接了新动作则由新动作接管道具。
        if (!act || act.name === 'idle') startPropFade();
        return;
      }
    }
    writeFrame(t);
  }

  function playMotion(name, opts) {
    const data = window.MOTIONS && window.MOTIONS[name];
    if (!data || !actCore) return;
    markDirect();   // 动作播放期间保持满帧
    if (name !== 'chew') restoreFeed();   // 咀嚼被打断：先恢复原手持再播新动作
    const cfg = ACTS.find(a => a.id === name);
    const loop = (opts && opts.loop) || (cfg && cfg.loop) || false;
    // 切换瞬间快照当前参数值作为淡入起点（此刻还没被新曲线覆盖）
    const snap = {}, limit = {}, ids = [];
    for (const c of data.Curves) {
      if (c.Target !== 'Parameter') continue;
      ids.push(c.Id);
      try { snap[c.Id] = actCore.getParameterValueById(c.Id); } catch (e) { /* ignore */ }
      const range = curveRange(c.Segments);
      if (range > 0.05) limit[c.Id] = range * LIMIT_RATIO;   // 值域太小的参数（眨眼等）不限速
    }
    // 待机不参与「动作优先」，否则待机会长期压住换装；短动作的淡入不能吃掉整段
    actIds = (name === 'idle') ? null : new Set(ids);
    propFade = null;   // 新动作接管道具，别和残留淡出打架
    act = {
      data, name, t: 0, dur: data.Meta.Duration, loop,
      onEnd: opts && opts.onEnd,
      from: snap,
      limit,
      // 短动作（喷水只有 0.47s）不能用 0.28s 淡入，否则刚混完就结束了
      fade: name === 'idle' ? FADE_IDLE : Math.min(FADE_IN, data.Meta.Duration * 0.35),
      // 喷水这类动作只有 0.47 秒，一眨眼就过去了；1 秒的动作（开瓶盖）也偏快，
      // 都放慢一些，道具才有存在感。
      speed: (name !== 'idle' ? (data.Meta.Duration < 0.7 ? 0.6 : (data.Meta.Duration < 1.4 ? 0.8 : 1)) : 1),
      // 待机用正放倒放交替，彻底消除循环接缝的跳变
      pingpong: (name === 'idle')
    };
    if (name === 'splash') startSplash();   // 水花粒子与姿态同步启动
  }
  function stopMotion() { act = null; actIds = null; }
  window.__actStep = function (sec) { tickAct(sec || 0.5); };  // 测试用：手动推进动作
  window.__actName = function () { return act ? act.name : null; };   // 测试用：当前动作名
  window.__play = function (n) { playMotion(n); return act ? { name: act.name, fade: act.fade, keys: Object.keys(act.from || {}).length } : null; };
  window.__actFade = function () { return act ? { name: act.name, fade: act.fade, snap: Object.keys(act.from || {}).length, t: act.t } : null; };
  // 测试用：冻结/恢复渲染循环，配合 __draw 精确截取某一时刻的画面
  window.__freeze = function (on) {
    try {
      if (on) { app.ticker.stop(); PIXI.Ticker.shared.stop(); }
      else { app.ticker.start(); PIXI.Ticker.shared.start(); }
    } catch (e) {}
    return true;
  };
  window.__draw = function () { try { app.renderer.render(app.stage); } catch (e) {} return true; };
  // 静止重绘：让 PIXI 的 ticker 走一帧（delta≈0，动画不前进），
  // 再渲染。必须走 ticker —— 直接 renderer.render 不会提交新合成帧，
  // 截图会一直拿到旧画面（之前所有参数/部件探测的 diff 都一样就是这个原因）。
  let _paintNow = 0;
  window.__paint = function () {
    if (!_paintNow) _paintNow = performance.now();
    _paintNow += 0.01;
    try { PIXI.Ticker.shared.update(_paintNow); } catch (e) {}
    try { app.ticker.update(_paintNow); } catch (e) {}
    return true;
  };
  // 测试用：推进 N 帧并真的渲染（headless 下 rAF 会停，靠这个摆到任意动作时刻）
  let _vt = 0;
  window.__step = function (sec) {
    _vt += 16;
    __frame(sec || 0.016);
    try { PIXI.Ticker.shared.update(performance.now() + _vt); } catch (e) {}
    try { app.ticker.update(performance.now() + _vt); } catch (e) {}
    return act ? { name: act.name, t: +act.t.toFixed(2) } : null;
  };
  window.__idleTick = function () { idleAction(); };                  // 测试用：手动触发一次待机轮播
  // 测试用：表情/配饰
  window.__setExp = function (n, ms) { return playExp(n, ms); };
  // 测试用：手动跑一帧（顺序与 ticker 完全一致），headless 里 rAF 被节流时靠它驱动
  window.__frame = function (sec) { expRestore(); tickAct(sec || 0.016); stepPropFade(sec || 0.016); stepSplash(sec || 0.016); applySkin(); expApply(); };
  window.__wear = function () { return DB.wear || {}; };        // 测试用：当前搭配
  window.__model = function () { return model; };               // 测试用：PIXI 模型引用
  window.__theme = function () { return DB.theme || ''; };
  window.__aff = function () { return { v: affVal(), lv: affLevel().name, gain: (DB.aff && DB.aff.gain) || 0 }; };
  window.__rest = function () { return restCfg(); };                // 测试用：提醒开关
  window.__focus = function () { return { run: fx.running, left: fx.left, mode: fx.mode, total: fx.total }; };
  window.__fxJump = function (sec) { fx.left = Math.max(1, sec | 0); fxRender(); return fx.left; };  // 测试用：把倒计时拨到剩 N 秒
  window.__chat = function () { return { n: getChat().length, busy: chatBusy, ready: chatReady() }; };
  window.__memo = function () { return chatMemo(); };               // 测试用：长期记忆
  window.__courses = function () { return getCourses(); };           // 测试用：当前课程
  window.__week = function () { return currentWeek(); };             // 测试用：当前第几周
  window.__chatTurns = function () { return chatTurns; };
  window.__bumpAff = function (n) { bumpAffinity(n || 5, 'test'); return affVal(); };
  window.__petPoke = function (y) { payAttention(y); return lastTapAct; };  // 测试用：模拟点角色（y 视口坐标）
  window.__expProbe = function () {
    return {
      emote: emoteName,
      stacked: expLast.length,
      sample: {
        cheek20: pGet('ParamCheek20'), cheek71: pGet('ParamCheek71'),
        mouthForm: pGet('ParamMouthForm'), eyeL: pGet('ParamEyeLOpen'),
        love: pGet('love'), jingyu: pGet('jingyu'), hh2: pGet('Paramhh2')
      }
    };
  };
  // 测试用：把某个动作定位到某个时间点（不循环，便于截图排查道具）
  window.__setMotionTime = function (name, t) {
    const data = window.MOTIONS && window.MOTIONS[name || 'idle'];
    if (!data || !actCore) return false;
    stopMotion();
    for (const c of data.Curves) {
      if (c.Target !== 'Parameter') continue;
      try { actCore.setParameterValueById(c.Id, evalCurve(c.Segments, t)); } catch (e) {}
    }
    return true;
  };
  window.__setIdleTime = function (t) { return window.__setMotionTime('idle', t); };
  window.__setParam = function (id, v) { if (actCore) { try { actCore.setParameterValueById(id, v); } catch (e) {} } };
  // 探测用：模型部件的可见性（换装/换发型靠这个，Live2D 官方做法是部件叠放+透明度切换）
  window.__parts = function () {
    if (!model) return [];
    const cm = model.internalModel.coreModel;
    const out = [];
    const n = (cm.getPartCount && cm.getPartCount()) || 0;
    for (let i = 0; i < n; i++) {
      let id = '', op = 0;
      try { id = cm.getPartId(i); } catch (e) {}
      try { op = cm.getPartOpacityByIndex(i); } catch (e) {}
      out.push([id, +(+op).toFixed(3)]);
    }
    return out;
  };
  window.__partGet = function (id) {
    if (!model) return null;
    const cm = model.internalModel.coreModel;
    try { return +(+cm.getPartOpacityById(id)).toFixed(3); } catch (e) {}
    try {
      const n = cm.getPartCount();
      for (let i = 0; i < n; i++) { if (cm.getPartId(i) === id) return +(+cm.getPartOpacityByIndex(i)).toFixed(3); }
    } catch (e) {}
    return null;
  };
  window.__partSet = function (id, v) {
    const cm = model.internalModel.coreModel;
    try { cm.setPartOpacityById(id, v); return 'byId'; } catch (e) {}
    try {
      const n = cm.getPartCount();
      for (let i = 0; i < n; i++) {
        if (cm.getPartId(i) === id) { cm.setPartOpacityByIndex(i, v); return 'byIndex'; }
      }
    } catch (e) { return String(e); }
    return 'not-found';
  };
  window.__cm = function () { return actCore; };
  // Cubism Core 的参数范围 API 是「按 index」的：getParameterMinimumValue(i)
  window.__paramRange = function (id) {
    if (!actCore) return null;
    try {
      const i = actCore.getParameterIndex(id);
      if (i < 0) return null;
      return [+actCore.getParameterMinimumValue(i), +actCore.getParameterMaximumValue(i),
              +actCore.getParameterDefaultValue(i)];
    } catch (e) { return null; }
  };
  window.__getParam = function (id) {
    try { return actCore ? +actCore.getParameterValueById(id).toFixed(4) : null; } catch (e) { return null; }
  };
  // 调试/测试钩子：返回当前动作状态与关键参数值
  window.__actProbe = function () {
    const o = { playing: act ? act.data.Meta : null, act: act ? act.t : -1 };
    if (actCore) {
      for (const k of ['ParamAngleX', 'ParamBodyAngleX', 'ParamEyeLOpen', 'ParamMouthOpenY', 'fx1']) {
        try { o[k] = +actCore.getParameterValueById(k).toFixed(4); } catch (e) {}
      }
    }
    return o;
  };

  const backToIdle = () => { if (!act) playMotion('idle'); };
  function petReact(kind) {
    if (!model) return;
    if (kind === 'alert') {
      playMotion('openLid', { onEnd: backToIdle });
      setExp('感叹号', 3500);
      return;
    }
    if (kind === 'done') {
      playMotion('ketchup', { onEnd: backToIdle });
      setExp('开心兴奋', 4000);
      return;
    }
    const r = Math.random();
    if (r < 0.45) {
      playMotion(Math.random() < 0.5 ? 'selfie' : 'selfieQuick', { onEnd: backToIdle });
      setExp(HAPPY_EXP[(Math.random() * HAPPY_EXP.length) | 0], 3200);
    } else if (r < 0.75) {
      playMotion('openLid', { onEnd: backToIdle });
      setExp(IDLE_EXP[(Math.random() * IDLE_EXP.length) | 0], 3000);
    } else {
      // 原来是 splash（喷水），作者没绑定图形、点了没画面，换成吹泡泡
      playMotion('bubble', { onEnd: backToIdle });
      setExp(HAPPY_EXP[(Math.random() * HAPPY_EXP.length) | 0], 2600);
    }
  }

  /* 待机表演池：除基础 idle 外的动作，洗牌成队列轮流播，
     播完自动回到 idle。这样「锤子敲头」(aidale) 变成偶尔一次的彩蛋，
     而不是一直挨打 —— 一轮 5 个动作，约 1~2 分钟才轮到一次。 */

  let showQueue = [];
  let lastShow = '';
  function nextShow() {
    if (!showQueue.length) {
      showQueue = IDLE_SHOWS.slice();
      for (let i = showQueue.length - 1; i > 0; i--) {   // 洗牌
        const j = (Math.random() * (i + 1)) | 0;
        const tmp = showQueue[i]; showQueue[i] = showQueue[j]; showQueue[j] = tmp;
      }
      // 别让上一轮最后一个和这一轮第一个撞车
      if (showQueue[showQueue.length - 1] === lastShow) {
        const sw = showQueue[0]; showQueue[0] = showQueue[showQueue.length - 1]; showQueue[showQueue.length - 1] = sw;
      }
    }
    const name = showQueue.pop();
    lastShow = name;
    return name;
  }
  function idleAction() {
    if (!model) return;
    if (isFocusing()) return;                  // 专注时安静陪着，不表演
    if (!restCfg().idle) return;               // 用户在「更多 → 休息提醒」里关了
    if (!companionAllow('idle')) return;       // v142：安静档 / 免打扰时段不轮播动作
    if (act && act.name !== 'idle') return;    // 正在表演，别打断
    const name = nextShow();
    playMotion(name, { onEnd: () => { if (!act) playMotion('idle'); } });
  }

  /* ================= 拖动 / 点击 =================
     窗口移动只由 main.py 的原生轮询负责（GetAsyncKeyState 全局可靠）。
     以前这里也调 api.nudge()，两边同时移动 → 窗口位移翻倍，
     表现就是「一打开应用鼠标就乱跑、拖着拖着鲸鱼脱离光标」。
     所以 JS 侧只留下「点一下 vs 拖了一下」的判定，不再碰窗口坐标。 */
  const PET_CONTROL_SEL = '#miniBar, #miniClock, #miniChat, #deskTools, #bubble, #fxFloat, #usageBadge';

  function whaleCssRect() {
    if (!model || !app) return null;
    const cv = app.view || app.canvas;
    const cr = cv.getBoundingClientRect();
    const s = model.scale.x;
    return {
      x: cr.left + model.x + bbox.x * baseW * s,
      y: cr.top + model.y + bbox.y * baseH * s,
      w: bbox.w * baseW * s,
      h: bbox.h * baseH * s
    };
  }

  function petPixelAllows(clientX, clientY) {
    const r = whaleCssRect();
    if (!r || r.w <= 0 || r.h <= 0) return true;
    const u = (clientX - r.x) / r.w;
    const v = (clientY - r.y) / r.h;
    if (u < 0 || u > 1 || v < 0 || v > 1) return false;
    const grid = hitMaskGrid;
    if (!grid || !Array.isArray(grid.bits) || !grid.w || !grid.h) return true;
    const ix = Math.floor(u * grid.w);
    const iy = Math.floor(v * grid.h);
    for (let dy = -1; dy <= 1; dy++) {
      for (let dx = -1; dx <= 1; dx++) {
        const x = ix + dx, y = iy + dy;
        if (x >= 0 && x < grid.w && y >= 0 && y < grid.h && grid.bits[y * grid.w + x]) return true;
      }
    }
    return false;
  }

  function bindPetDrag() {
    const area = $('petArea');
    let dragging = false, moved = 0, lastX = 0, lastY = 0;
    let holdTimer = 0, holdFired = false, lifted = false;

    area.addEventListener('mousedown', e => {
      if (e.button !== 0) return;
      // 菜单是 petArea 的子元素，点菜单会一路冒泡上来被当成「摸宠物」，
      // 表现就是「换个衣服它还在那儿做动作」。所有浮层按钮一律不参与拖动/点击判定。
      if (e.target.closest(PET_CONTROL_SEL)) return;
      if (!petPixelAllows(e.clientX, e.clientY)) return;
      dragging = true; moved = 0; holdFired = false; lifted = false;
      lastX = e.screenX; lastY = e.screenY;
      // 长按 700ms 不动 = 摸头陪伴（跟 electron-live2d 的做法一致）
      clearTimeout(holdTimer);
      holdTimer = setTimeout(() => {
        if (!dragging || moved >= 6) return;
        holdFired = true;
        playMotion('bubble', { onEnd: backToIdle });
        setExp('闭眼口水', 3200);
        showBubble(pick(['……就这样待一会儿吧', '好暖和', '别动，让我靠一下']), 2600);
        bumpAffinity(1, 'hold');
      }, 700);
    });

    window.addEventListener('mousemove', e => {
      if (!dragging) return;
      const dx = e.screenX - lastX, dy = e.screenY - lastY;
      if (!dx && !dy) return;
      lastX = e.screenX; lastY = e.screenY;
      moved += Math.abs(dx) + Math.abs(dy);
      if (moved >= 6) clearTimeout(holdTimer);
      // 一旦被提起来（位移过阈）给一个「悬空」反应：惊讶 + 台词，全程保持满帧
      if (moved >= 6 && !lifted) {
        lifted = true;
        markDirect();
        playMotion('surprise', { onEnd: backToIdle });
        setExp('感叹号', 1400);
        showBubble(pick(['哇！要带我去哪？', '放我下来啦~', '晕…别晃']), 1600);
      }
    });

    window.addEventListener('mouseup', e => {
      if (!dragging) return;
      dragging = false;
      clearTimeout(holdTimer);
      if (holdFired) return;                    // 长按已经给过反应，不再算点击
      if (moved < 6) onPetClick(e);
      else if (model) {
        // 放下了：落地回弹（头/身先沉再弹），比原来的自拍更贴「被放下」
        playMotion('land', { onEnd: backToIdle });
        setExp('晕晕', 1800);
        if (Math.random() < 0.6) showBubble('唔…落地了', 1800);
      }
    });

    // 触摸：同样不自己移窗口
    let tStart = null;
    area.addEventListener('touchstart', e => {
      if (e.target.closest(PET_CONTROL_SEL)) return;
      const touchPoint = e.touches[0];
      if (touchPoint && !petPixelAllows(touchPoint.clientX, touchPoint.clientY)) return;
      const t = touchPoint; tStart = { x: t.screenX, y: t.screenY, m: 0 };
    }, { passive: true });
    area.addEventListener('touchmove', e => {
      if (!tStart) return;
      const t = e.touches[0];
      tStart.m += Math.abs(t.screenX - tStart.x) + Math.abs(t.screenY - tStart.y);
      tStart.x = t.screenX; tStart.y = t.screenY;
    }, { passive: true });
    area.addEventListener('touchend', () => {
      if (tStart && tStart.m < 6) onPetClick(null);
      tStart = null;
    });
  }

  /* WebView2 在透明窗口里其实能收到真实鼠标消息；原生轮询的 __tap 只是兜底。
     两边都触发会让「点日期→选中又取消」「勾选→立刻反选」。
     记录真实输入的时间戳，兜底注入时撞上就跳过。 */
  let lastRealInput = 0;
  // 只有浏览器自己产生的事件 isTrusted=true；__tap 里 dispatchEvent 造的是 false。
  // 用捕获阶段记时间，真实点击一定早于 40ms 后的原生轮询注入。
  ['pointerdown', 'mousedown', 'touchstart', 'dblclick'].forEach(type => {
    document.addEventListener(type, e => {
      if (e.isTrusted) lastRealInput = performance.now();
    }, true);
  });
  const nativeDup = () => (performance.now() - lastRealInput < 400);

  /* ---- 给原生层用的互动接口 ----
     透明窗口（colorkey 分层窗口）里 WebView2 收不到鼠标，
     所以点击/拖动都由 main.py 轮询光标后调这些函数。 */
  window.__tap = function (cssX, cssY) {
    // 真实鼠标消息已经到过页面就别再注入一次（否则按钮点两下、日期选完又取消）
    if (nativeDup()) return 'dup';
    try {
      const el = document.elementFromPoint(cssX, cssY);
      if (!el) return 'none';
      // dispatchEvent 造的 MouseEvent 不会触发浏览器默认的「点输入框获得焦点」，
      // 所以兜底注入时手动 focus，否则日历里那天的待办框点不出光标。
      if (el.matches && el.matches('input,textarea')) el.focus();
      ['mousedown', 'mouseup', 'click'].forEach(type => {
        el.dispatchEvent(new MouseEvent(type, {
          bubbles: true, cancelable: true, view: window,
          clientX: cssX, clientY: cssY, button: 0
        }));
      });
      return (el.id || el.className || el.tagName || '?') + '';
    } catch (e) { return 'err'; }
  };

  window.__petTap = function (cssY) {
    if (nativeDup()) return 'dup';
    payAttention(cssY);
    return 'ok';
  };

  window.__toggleFold = function () {
    if (nativeDup()) return 'dup';
    toggleCollapse();
    return 'ok';
  };

  window.__zoom = function (dir) {    const cur = DB.zoom || 1;
    const next = Math.min(1.9, Math.max(0.6, cur * (dir > 0 ? 1.1 : 0.909)));
    DB.zoom = Math.round(next * 100) / 100;
    saveDB();
    fitPet();
    showBubble('大小 ' + Math.round(DB.zoom * 100) + '%', 900);
    const a0 = api();
    if (a0 && a0.log) a0.log('zoom ' + DB.zoom);
    return DB.zoom;
  };
  // 测试用：直接设缩放 / 读角色头顶位置（菜单避让验证）
  window.__setZoom = function (z) { DB.zoom = Math.round(Math.min(1.9, Math.max(0.6, z)) * 100) / 100; fitPet(); return DB.zoom; };
  window.__zoomNow = function () { return DB.zoom || 1; };
  window.__petTop = function () { return petTopY; };

  /* ◎ 按钮的外观跟置顶状态一致：实心=置顶中，空心=未置顶 */
  function applyPinUI() {
    const b = $('btnPin');
    if (!b) return;
    b.classList.toggle('off', !DB.pin);
    b.title = DB.pin ? '取消置顶' : '窗口置顶';
    b.textContent = DB.pin ? '◎' : '○';
  }

  /* 自检：把日历当前状态写进日志，方便原生层验证 */
  window.__calState = function () {
    const info = hasLunar() && selectedDate ? lunarInfo(selectedDate) : null;
    const a = api();
    if (a && a.log) a.log('cal sel=' + selectedDate + ' lunar=' + (info ? info.text : '-')
      + ' todos=' + DB.todos.length + ' dayTodos=' + DB.todos.filter(t => t.date === selectedDate).length);
    return { sel: selectedDate, lunar: info ? info.text : '', todos: DB.todos.length };
  };

  /* Python 侧发现窗口尺寸和页面形态不一致时，用它强制对齐 */
  window.__forceMode = function (wantCollapsed) {
    if (!!wantCollapsed === !!collapsed) return false;
    collapsed = !!wantCollapsed;
    DB.collapsed = collapsed; saveDB();
    applyCollapse();
    return true;
  };

  /* 托盘里切换置顶后，把 ◎ 按钮的状态同步回来 */
  window.__setPinUI = function (on) {
    DB.pin = !!on;
    saveDB();
    applyPinUI();
    return DB.pin;
  };

  /* 滚轮缩放角色（0.6 ~ 1.9 倍），记在 localStorage 里。
     注意：菜单是 petArea 的子元素，滚轮会冒泡到这儿。以前无条件 preventDefault，
     导致在皮肤/动作菜单里滚轮既不能滚列表、也不能缩放——什么都滚不动。
     现在菜单内交给原生滚动，只有滚到顶/底才轮到缩放。 */
  function bindZoom() {
    const area = $('petArea');

    // 菜单内部的滚轮：自己处理，滚到边界才交出去
    area.addEventListener('wheel', e => {
      // v143：今天 / 本周卡片自己滚，滚到顶/底也不交给缩放——否则在卡片里滑一下就变成角色放大缩小
      const pop = e.target.closest('#todayPop, #weekPop, #miniRecall');
      if (pop) {
        const pmax = pop.scrollHeight - pop.clientHeight;
        if (pmax > 1) pop.scrollTop += e.deltaY;
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      // v143：收起小窗里滚轮不缩放。缩放在「打开面板」后才生效，小窗只留给当天/本周卡片滚动
      if (collapsed) {
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      // 浮层内滚动：先给菜单处理
      const inMenu = e.target.closest('.view, #panel');
      if (inMenu) {
        const max = inMenu.scrollHeight - inMenu.clientHeight;
        if (max > 1) {
          const atTop = inMenu.scrollTop <= 0;
          const atBottom = inMenu.scrollTop >= max - 1;
          if (!((e.deltaY < 0 && atTop) || (e.deltaY > 0 && atBottom))) {
            inMenu.scrollTop += e.deltaY;
            e.preventDefault();
            e.stopPropagation();
            return;
          }
        }
      }
      // 气泡里是长回复：滚轮要滚它自己。以前这里直接把滚轮拿去缩放角色，
      // 结果话一长就「只能看到上半截，怎么都翻不下去」。
      const bub = e.target.closest('#bubble');
      if (bub) {
        const bmax = bub.scrollHeight - bub.clientHeight;
        if (bmax > 1) {
          const bTop = bub.scrollTop <= 0;
          const bBottom = bub.scrollTop >= bmax - 1;
          if (!((e.deltaY < 0 && bTop) || (e.deltaY > 0 && bBottom))) {
            bub.scrollTop += e.deltaY;
          }
          // 到顶/底也不交给缩放：读字的时候角色突然变大变小很出戏
          e.preventDefault();
          e.stopPropagation();
          return;
        }
      }
      e.preventDefault();
      const cur = DB.zoom || 1;
      const next = Math.min(1.9, Math.max(0.6, cur * (e.deltaY < 0 ? 1.08 : 0.926)));
      if (Math.abs(next - cur) < 0.001) return;
      DB.zoom = Math.round(next * 100) / 100;
      saveDB();
      fitPet();
      const api0 = api();
      if (api0 && api0.log) api0.log('zoom ' + DB.zoom + ' scale=' + (model ? model.scale.x.toFixed(4) : '-'));
      showBubble('大小 ' + Math.round(DB.zoom * 100) + '%', 800);
    }, { passive: false });
  }


  /* ================= 好感度 =================
     参考 DesktopFriends / BANDORI-PET 的做法：点按、完成待办、打卡都涨好感，
     久不互动会掉。每天有上限，避免狂点刷满；数据存 DB.aff，
     联动效果：好感越高，待机台词越黏人，点击反应更亲昵。 */

  const AFF_DAY_CAP = 14;      // 每天最多涨 14，防狂点

  function affVal() {
    const v = (DB.aff && typeof DB.aff.v === 'number') ? DB.aff.v : 0;
    return Math.max(0, Math.min(100, v));
  }
  function affLevel() {
    const v = affVal();
    let lv = AFF_LEVELS[0];
    for (const l of AFF_LEVELS) if (v >= l.min) lv = l;
    return lv;
  }
  // 每天首次互动时重置当日上限；跨天且没互动就掉好感
  function affTick() {
    DB.aff = DB.aff || {};
    const today = todayKey();
    if (DB.aff.day !== today) {
      DB.aff.day = today;
      DB.aff.gain = 0;
      const last = DB.aff.lastDay;
      if (last && last !== today) {
        const days = Math.max(1, Math.round((new Date(today) - new Date(last)) / 86400000));
        if (days >= 2) DB.aff.v = Math.max(0, affVal() - Math.min(12, (days - 1) * 3));
      }
    }
  }
  // v205：关系值台账防抖镜像到 Python persona SQLite 域（计算仍在前端，落库走事务）
  let affSyncTimer = 0;
  function affPersist() {
    if (!DB.aff) return;
    const a = api();
    if (!a || typeof a.learn_apply !== 'function') return;
    clearTimeout(affSyncTimer);
    affSyncTimer = setTimeout(() => {
      const op = {
        kind: 'aff_sync',
        op_id: 'aff:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
        aff: {
          v: Number(DB.aff.v || 0), gain: Number(DB.aff.gain || 0),
          day: String(DB.aff.day || ''), lastDay: String(DB.aff.lastDay || '')
        }
      };
      Promise.resolve(a.learn_apply(op)).catch(() => {});
    }, 700);
  }
  function bumpAffinity(n, why) {
    if (!n) return;
    affTick();
    DB.aff = DB.aff || {};
    const used = DB.aff.gain || 0;
    if (used >= AFF_DAY_CAP) { DB.aff.lastDay = todayKey(); saveDB(); affPersist(); renderBond(); return; }
    const add = Math.min(n, AFF_DAY_CAP - used);
    const before = affVal();
    DB.aff.v = Math.min(100, before + add);
    DB.aff.gain = used + add;
    DB.aff.lastDay = todayKey();
    saveDB();
    affPersist();
    renderBond();
    // 升级时给个反馈
    const lvBefore = AFF_LEVELS.filter(l => before >= l.min).pop();
    const lvAfter = affLevel();
    if (lvBefore && lvAfter && lvBefore.name !== lvAfter.name) {
      showBubble('关系变成「' + lvAfter.name + '」啦', 2200);
      setExp('开心兴奋', 3000);
    }
  }

  function renderBond() {
    const fill = $('bondFill'), lab = $('bondLv'), tip = $('bondTip');
    if (!fill) return;
    const v = affVal();
    fill.style.width = v + '%';
    if (lab) lab.textContent = affLevel().name;
    if (tip) tip.textContent = affLevel().tip;
    const heart = $('bondHeart');
    if (heart) {
      heart.classList.toggle('warm', v >= 40);
      heart.classList.toggle('hot', v >= 70);
    }
  }

  /* ================= 点击互动 =================
     以前这里写死了：上半身 playMotion('selfie') 但紧接着被 petReact('tap') 的随机动作
     覆盖掉（等于没播），下半身直接 playMotion('aidale') —— 而 aidale 就是那把
     「锤子敲头」。点身体又多半点在下面的裙子上，所以永远是挨锤子。
     现在改成按部位各自一个反应池，用装袋队列抽（一轮不重样），锤子只留在
     待机彩蛋里。另外支持双击、三连戳、长按，跟主流桌宠的分层交互靠拢。 */

  // 每个部位一个装袋队列，档位（好感等级）变了就重新洗牌
  const tapBag = { head: { lv: '', list: [] }, body: { lv: '', list: [] }, cheek: { lv: '', list: [] } };
  let tapLastAt = 0, tapStreak = 0, tapStreakTimer = 0;
  let patState = { count: 0, cooldownUntil: 0, lastAt: 0 };   // v199 F6-3 摸头冷却
  let lastTapAct = '';
  let lastAffAt = 0;             // 上次因点击加分的时间（点击冷却，防狂点刷好感）

  function drawTap(part) {
    const bag = tapBag[part];
    const lvKey = affLevel().name;
    if (bag.lv !== lvKey || !bag.list.length) {
      bag.lv = lvKey;
      bag.list = TAP_POOL[part].filter(it => (it.min || 0) <= affVal());
      for (let i = bag.list.length - 1; i > 0; i--) {   // 洗牌
        const j = (Math.random() * (i + 1)) | 0;
        const t = bag.list[i]; bag.list[i] = bag.list[j]; bag.list[j] = t;
      }
    }
    return bag.list.pop() || TAP_POOL[part][0];
  }

  function onPetClick(e) {
    const a0 = api();
    if (a0 && a0.log) a0.log('pet-click y=' + (e && e.clientY));
    payAttention(e && e.clientY, e && e.clientX);
  }

  /* 播一个点击反应：动作 + 表情 + 台词，并给好感度加分 */
  function playReact(item, ms) {
    if (!item) return;
    lastTapAct = item.act;
    playMotion(item.act, { onEnd: backToIdle });
    setExp(item.exp, ms || 2600);
    if (item.say && item.say.length) showBubble(pick(item.say), 2100);
    addTapAff(1);
  }

  /* 点击加好感带 900ms 冷却：日上限已有，但快速连点会瞬间打满，
     加上冷却才像「摸一下有回应」，而不是刷数字。
     加分成功时在角色附近飘一个 +N ♥，让玩家看得见反馈。 */
  let lastTapY = 0;
  function addTapAff(n) {
    const now = performance.now();
    if (now - lastAffAt < 900) return;
    lastAffAt = now;
    bumpAffinity(n);
    floatAff(n);
  }

  function floatAff(n) {
    const area = $('petArea');
    if (!area) return;
    const r = area.getBoundingClientRect();
    const el = document.createElement('div');
    el.className = 'affFloat';
    el.textContent = '+' + n + ' ♥';
    el.style.left = Math.round(r.left + r.width * 0.5 + (Math.random() * 30 - 15)) + 'px';
    el.style.top = Math.round((lastTapY || r.top + r.height * 0.35) - 6) + 'px';
    document.body.appendChild(el);
    setTimeout(() => { try { el.remove(); } catch (e) {} }, 900);
  }

  /* 投喂：复用「手持」里的巴菲/蛋包饭贴图 + 咀嚼曲线；好感 +2、每日上限 2 次。
     临时食物只改内存不落盘（applySkin(false)），咀嚼结束 / 被其它动作打断 /
     重复投喂时恢复原手持，避免崩溃或切换后角色永久拿着食物。 */
  // 用 var 提升：saveDB 在启动早期就会跑，不能踩 let 的 TDZ
  var feedActive = false, feedPrev, feedFood;
  function restoreFeed() {
    if (!feedActive) return;
    // 若玩家中途自己换过手持，就不覆盖他的新选择
    if (DB.wear.hand === feedFood) DB.wear.hand = feedPrev;
    feedActive = false;
    applySkin(true);
  }
  function feedPet() {
    if (!model) return;
    restoreFeed();
    const today = new Date().toISOString().slice(0, 10);
    if (DB.feedDay !== today) { DB.feedDay = today; DB.feedCount = 0; }
    const food = Math.random() < 0.5 ? '巴菲' : '蛋包饭';
    feedPrev = DB.wear.hand; feedFood = food; feedActive = true;
    DB.wear.hand = food;
    applySkin(false);   // 不落盘：崩溃/退出不会把食物写进存档
    markDirect();
    playMotion('chew', { onEnd: () => { restoreFeed(); backToIdle(); } });
    setExp('开心兴奋', 2600);
    if (DB.feedCount < 2) {
      DB.feedCount++; bumpAffinity(2, 'feed'); floatAff(2); saveDB();
      showBubble(pick(['好吃！谢谢~', '唔姆唔姆…幸福', '还想吃…']), 2200);
    } else {
      showBubble(pick(['今天吃够啦~', '肚子圆了，明天再喂嘛', '呜…吃不下了']), 2200);
    }
  }
  window.__feed = feedPet;
  window.__wearHand = () => DB.wear.hand;   // 测试用：当前手持
  window.__setTheme = n => { DB.theme = n; applyTheme(); };   // 测试/缩略图用

  /* 点角色：上半身算摸头，下半身算戳戳；连点两下是兴奋，三下以上嫌烦 */
  function payAttention(clickY, clickX) {
    if (!model) return;
    const area = $('petArea');
    const r = area.getBoundingClientRect();
    // clickY 可能是 NaN（原生注入失败/坐标为 0），兜底按身体中部算
    const ok = typeof clickY === 'number' && isFinite(clickY);
    const rel = (ok ? (clickY - r.top) : r.height * 0.5) / Math.max(1, r.height);
    const part = rel < 0.45 ? 'head' : 'body';
    if (ok) lastTapY = clickY;

    // 连点计数（600ms 内累计）
    const now = performance.now();
    tapStreak = (now - tapLastAt < 600) ? tapStreak + 1 : 1;
    tapLastAt = now;
    clearTimeout(tapStreakTimer);
    tapStreakTimer = setTimeout(() => { tapStreak = 0; }, 700);

    if (tapStreak >= 4) {
      // 连戳太多：晕了
      setExp('晕晕', 2600);
      showBubble(pick(['别、别戳啦…', '好晕…', '再戳我要生气了哦']), 2000);
      return;
    }
    if (tapStreak === 3) {
      // 三连摸头：蹭蹭（好感越高越黏）
      playMotion('selfieQuick', { onEnd: backToIdle });
      setExp(affVal() >= 40 ? '爱心眼' : '脸红', 3000);
      showBubble(pick(affVal() >= 40
        ? ['再摸一会儿嘛…', '唔…舒服', '就这样待着']
        : ['头要晕了啦', '三次够了吧', '你手劲好大']), 2100);
      // 连击是「事件型」奖励，不适用单点冷却（否则一定被 900ms 吞掉）
      bumpAffinity(2);
      return;
    }
    if (tapStreak === 2) {
      // 双击：兴奋
      playMotion(Math.random() < 0.5 ? 'selfie' : 'selfieQuick', { onEnd: backToIdle });
      setExp('爱心眼', 3000);
      showBubble(pick(['哇！', '你在逗我玩吗', '再来一次！']), 1900);
      bumpAffinity(2);
      return;
    }

    // 捏脸：脸颊一带（垂直 30%~50% 且水平居中）单独算 cheek，脸红 + 歪头，
    // 只在单点时生效（连点仍走上面的兴奋/嫌烦分支）
    const okx = typeof clickX === 'number' && isFinite(clickX);
    const relx = okx ? (clickX - r.left) / Math.max(1, r.width) : 0.5;
    if (tapStreak === 1 && rel >= 0.30 && rel < 0.50 && Math.abs(relx - 0.5) < 0.20) {
      playReact(drawTap('cheek'), 2400);
      return;
    }

    // v199 F6-3：摸头冷却——连摸 5 次咬手进 90 秒冷却；冷却期只回「哼」，不发声不计数
    if (part === 'head' && PURE.patCooldown) {
      const pc = PURE.patCooldown(patState, Date.now(), { limit: 5, windowMs: 3000, cooldownMs: 90000 });
      patState = pc.state;
      if (pc.action === 'cooling') {
        setExp('生气', 2000);
        showBubble(pick(['哼…别摸了', '现在不想理你', '等会儿再摸啦']), 1800);
        return;
      }
      if (pc.action === 'bite') {
        playMotion('chew', { onEnd: backToIdle });
        setExp('生气', 2600);
        showBubble(pick(['咬住手了哦！', '再摸就咬啦', '哼，咬一口']), 2200);
        bumpAffinity(-1);
        return;
      }
    }

    const item = drawTap(part);
    playReact(item, part === 'head' ? 2800 : 2400);
  }

  function pick(arr) {
    return arr[(Math.random() * arr.length) | 0];
  }

  /* ================= 专注（番茄钟） =================
     参考 DesktopFriends 的「专注 25 分钟」：专注期间不播待机小动作，
     结束提醒休息；完成的轮次记进 DB.focus，周报按天聚合。 */
  const FX_CIRC = 2 * Math.PI * 52;      // 与 CSS 里 r=52 对应
  let fxCfg = { work: 25, brk: 5 };
  let fx = { running: false, left: 25 * 60, total: 25 * 60, mode: 'work', endsAt: 0 };
  let fxTimer = 0;
  let fxBind = null;      // v140：从「今天」点进来的待办，本轮专注算在它头上
  let fxEnd = null;       // v142：本轮结束后等主人决定「完成 / 再来 / 稍后」
  // v260：学习平台发起的正计时轮次（不暂停就一直增加），桌宠这边照着累计显示
  fx.countup = false;
  fx.elapsedBase = 0;
  fx.runSince = 0;

  /* v197：轮次的权威状态在 Python focus_live 域，网页只照着显示。
     写入统一走 learn_apply；提交成功后 __domainSync 推回来，fxSyncFromDB 对表。
     休息模式是纯本地显示，不进业务层。 */
  function fxLiveRec() {
    const v = DB.focusLive;
    return (v && v.at && v.status) ? v : null;
  }
  function focusOp(kind, args) {
    const a = api();
    if (!nativeDataReady || !a || typeof a.learn_apply !== 'function') {
      return Promise.resolve({ ok: false, code: 'E_NATIVE', err: '原生接口还没准备好，稍后再试' });
    }
    const op = Object.assign({ op_id: 'fx:' + uid(), kind: kind, win: WIN_TAG }, args || {});
    return Promise.resolve(a.learn_apply(op)).then(res => {
      fxSyncFromDB();
      if (typeof renderToday === 'function') renderToday();
      return res || { ok: false, err: '没有回执' };
    }).catch(e => ({ ok: false, err: (e && e.message) || String(e) }));
  }
  function fxSyncFromDB() {
    const r = fxLiveRec();
    if (r && (r.status === 'running' || r.status === 'paused')) {
      if (fxEnd) { fxEnd = null; hideFxEndAndRecall(); }
      fxBind = (r.todoId || r.todo) ? { id: r.todoId || '', text: r.todo || '', kind: r.kind || '' } : null;
      fx.mode = 'work';
      fx.countup = !!(r.countup || r.mode === 'countup');
      if (fx.countup) {
        fx.total = 0;
        fx.elapsedBase = Math.max(0, Number(r.elapsedMs) || 0);
        fx.endsAt = 0;
        if (r.status === 'running') {
          fx.runSince = Number(r.startedAt) || Date.now();
          fx.running = true;
          fx.left = Math.floor((fx.elapsedBase + Math.max(0, Date.now() - fx.runSince)) / 1000);
          if (!fxTimer) fxTimer = setInterval(fxTick, 500);
        } else {
          fx.running = false; fx.runSince = 0;
          fx.left = Math.floor(fx.elapsedBase / 1000);
          if (fxTimer) { clearInterval(fxTimer); fxTimer = 0; }
        }
      } else if (r.status === 'running') {
        fx.total = Math.max(60, (Number(r.min) || 25) * 60);
        fx.running = true;
        fx.endsAt = Number(r.endsAt) || 0;
        fx.left = fxRemain();
        if (!fxTimer) fxTimer = setInterval(fxTick, 500);
      } else {
        fx.total = Math.max(60, (Number(r.min) || 25) * 60);
        fx.running = false; fx.endsAt = 0;
        fx.left = Math.max(0, Number(r.left) || 0);
        if (fxTimer) { clearInterval(fxTimer); fxTimer = 0; }
      }
      fxRender();
      return;
    }
    if (r && r.status === 'ended' && (r.todoId || r.todo)) {
      if (fxTimer) { clearInterval(fxTimer); fxTimer = 0; }
      fx.running = false; fx.endsAt = 0;
      const recAt = Number(r.recAt || r.at) || 0;
      const rec = (DB.focus || []).find(x => Number(x.at) === recAt) || { at: recAt, min: r.min, recall: '' };
      fxEnd = { bind: { id: r.todoId || '', text: r.todo || '', kind: r.kind || '' },
                rec: rec, mins: Number(r.min) || 0 };
      fxBind = null;
      renderFxEnd();
      return;
    }
    // 没有活跃轮次：停掉业务计时、收掉结束卡（本地休息不受影响）
    fx.countup = false; fx.elapsedBase = 0; fx.runSince = 0;
    if (fxEnd) { fxEnd = null; hideFxEndAndRecall(); }
    if (fx.running && fx.mode === 'work') {
      fx.running = false; fx.endsAt = 0;
      if (fxTimer) { clearInterval(fxTimer); fxTimer = 0; }
      fxRender();
    }
    fxBind = null;
  }

  function fxSetMode(mode, mins) {
    if (fx.running) { fx.running = false; clearInterval(fxTimer); fxTimer = 0; }
    fx.mode = mode;
    fx.total = Math.round(mins * 60);
    fx.left = fx.total;
    fx.endsAt = 0;
    fx.running = false;
    fx.countup = false; fx.elapsedBase = 0; fx.runSince = 0;
    document.querySelectorAll('.fxLen').forEach(b => {
      const active = Number(b.dataset.min) === mins && (mode === 'break') === (mins === 5);
      b.classList.toggle('on', active);
      b.setAttribute('aria-pressed', String(active));
    });
  }
  function fxRender() {
    const tEl = $('fxTime'), ph = $('fxPhase'), bar = $('fxBar');
    const wrap = $('fxWrap'), main = $('fxMain');
    if (!tEl) return;
    const m = Math.floor(fx.left / 60), s = fx.left % 60;
    tEl.textContent = (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
    if (ph) {
      ph.textContent = fx.mode === 'break'
        ? (fx.running ? '休息中' : (fx.left === fx.total ? '休息待命' : '休息已暂停'))
        : (fx.countup ? (fx.running ? '正计时中' : '已暂停')
          : (fx.running ? '专注中' : (fx.left === fx.total ? '准备开始' : '已暂停')));
    }
    if (bar) {
      const p = fx.total > 0 ? Math.max(0, Math.min(1, 1 - fx.left / fx.total)) : 0;
      bar.style.strokeDashoffset = (FX_CIRC * (1 - p)).toFixed(1);
    }
    if (wrap) {
      wrap.classList.toggle('on', fx.running && fx.mode !== 'break');
      wrap.classList.toggle('break', fx.mode === 'break');
    }
    document.querySelectorAll('.fxLen').forEach(b => {
      b.disabled = fx.running;
      b.title = fx.running ? '先暂停，再更换时长' : '';
    });
    if (main) {
      main.textContent = fx.running ? '暂停'
        : (fx.countup ? '继续' : (fx.left === fx.total ? (fx.mode === 'break' ? '开始休息' : '开始专注') : '继续'));
      main.classList.toggle('run', fx.running);
      main.classList.toggle('pause', !fx.running && (fx.countup || fx.left !== fx.total));
    }
    /* v155：这一轮到底在做什么，始终写在计时上方 */
    const taskEl = $('fxTask');
    if (taskEl) {
      if (fx.mode === 'break') taskEl.textContent = '这轮先休息一下';
      else if (fxBind) taskEl.innerHTML = '正在做：<b>' + esc(fxBind.text) + '</b>';
      else taskEl.textContent = '自由专注';
    }
    renderFxFloat();
    renderFocusStats();
  }

  // 角色右上角的小倒计时：收起面板、切到聊天页也一直在
  function renderFxFloat() {
    const el = $('fxFloat');
    if (!el) return;
    // 展开状态就站在专注页时，大圆环已经写着时间了，小胶囊不用重复
    const on = document.querySelector('.view.on');
    const onFocus = on && on.dataset.view === 'focus';
    const collapsedNow = document.body.classList.contains('collapsed');
    const show = !!fx.running && (collapsedNow || !onFocus);
    el.hidden = !show;
    document.body.classList.toggle('fxrun', show);
    if (!show) return;
    const m = Math.floor(fx.left / 60), s = fx.left % 60;
    const t = $('fxFloatTime'), l = $('fxFloatLabel');
    if (t) t.textContent = (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
    if (l) l.textContent = fx.mode === 'break' ? '休息' : '专注';
    el.classList.toggle('brk', fx.mode === 'break');
  }

  // 以「结束时刻」为准算剩余：WebView 被挂起/计时器被节流也不会越走越偏
  function fxRemain() {
    if (!fx.running || !fx.endsAt) return fx.left;
    return Math.max(0, Math.ceil((fx.endsAt - Date.now()) / 1000));
  }
  function fxResync() {
    if (!fx.running) return;
    if (fx.countup) {
      const left = Math.floor((Math.max(0, Number(fx.elapsedBase) || 0)
        + Math.max(0, Date.now() - Number(fx.runSince || Date.now()))) / 1000);
      if (left !== fx.left) { fx.left = left; fxRender(); }
      return;
    }
    const prev = fx.left;
    const left = fxRemain();
    if (left <= 0) { fx.left = 0; fxFinish(); return; }
    fx.left = left;
    fxWarn(prev, left);        // 电脑睡眠/计时器被节流后跳过了阈值，也要补一次提醒
    if (left !== prev) fxRender();
  }
  // 5 分钟 / 1 分钟各提醒一次，别刷屏；声音也是轻的，不打断思路
  // 一觉睡过头同时跨两个阈值时，只按更急的那个提醒，别两条声音叠在一起
  function fxWarn(prev, left) {
    if (prev > 60 && left <= 60) {
      showBubble('最后一分钟，收个尾', 2600);
      fxChime('warn1');
    } else if (prev > 300 && left <= 300) {
      showBubble('还剩 5 分钟，稳住', 2600);
      fxChime('warn5');
    }
  }
  function fxTick() {
    if (!fx.running) return;
    if (fx.countup) {
      const left = Math.floor((Math.max(0, Number(fx.elapsedBase) || 0)
        + Math.max(0, Date.now() - Number(fx.runSince || Date.now()))) / 1000);
      if (left !== fx.left) { fx.left = left; fxRender(); }
      return;
    }
    const prev = fx.left;
    const left = fxRemain();
    fx.left = left;
    if (left <= 0) { fxFinish(); return; }
    fxWarn(prev, left);
    fxRender();
  }
  function fxStartStop() {
    if (fx.mode === 'break') {
      // 休息是纯本地显示，不进业务层
      if (fx.running) {
        fx.left = fxRemain();
        fx.running = false; fx.endsAt = 0;
        clearInterval(fxTimer); fxTimer = 0;
        fxRender();
        showBubble('先歇一下，随时继续', 1500);
        return;
      }
      if (fx.left <= 0) fx.left = fx.total;
      fx.running = true;
      fx.endsAt = Date.now() + fx.left * 1000;
      if (!fxTimer) fxTimer = setInterval(fxTick, 500);
      fxRender();
      companionSay('focus', '好好休息一下', 2000);
      setExp('闭眼口水', 2600);
      return;
    }
    const r = fxLiveRec();
    if (r && r.status === 'running') {
      focusOp('focus_pause', { at: r.at }).then(res => {
        if (res && res.ok) showBubble('先歇一下，随时继续', 1500);
        else if (res && res.err) showBubble(res.err, 2400);
      });
      return;
    }
    if (r && r.status === 'paused') {
      focusOp('focus_resume', { at: r.at }).then(res => {
        if (res && res.ok) {
          companionSay('focus', '我安静陪着你，加油', 2000);
          setExp('闭眼口水', 2600);
        } else if (res && res.err) showBubble(res.err, 2400);
      });
      return;
    }
    const mins = Math.max(1, Math.min(120, Math.round((Number(fx.total) || fxCfg.work * 60) / 60)));
    focusOp('focus_start', { free: true, minutes: mins }).then(res => {
      if (res && res.ok) {
        companionSay('focus', '我安静陪着你，加油', 2000);
        setExp('闭眼口水', 2600);
      } else if (res && res.err) showBubble(res.err, 2600);
    });
  }

  // 提示音默认开；关掉后连系统通知都不响（通知本身仍然弹）
  function fxSoundOn() { return DB.fxSound !== false; }
  function fxChime(kind) {
    if (!fxSoundOn()) return false;
    const a = api();
    if (!a || !a.sound) return false;
    try { a.sound(kind); return true; } catch (e) { return false; }
  }

  // 完成撒花：一小把彩色纸屑从角色头顶落下来
  function fxCelebrate() {
    const area = $('petArea');
    if (!area) return;
    const old = $('fxConfetti');
    if (old) old.remove();
    const box = document.createElement('div');
    box.id = 'fxConfetti';
    const colors = ['#F2A7B8', '#6BB5CE', '#F6D27A', '#9BC7A8', '#B7A6E0'];
    for (let i = 0; i < 18; i++) {
      const p = document.createElement('i');
      p.style.left = (8 + Math.random() * 84) + '%';
      p.style.background = colors[i % colors.length];
      p.style.animationDelay = (Math.random() * 0.35).toFixed(2) + 's';
      p.style.animationDuration = (1.5 + Math.random() * 0.7).toFixed(2) + 's';
      p.style.transform = 'rotate(' + (Math.random() * 90) + 'deg)';
      box.appendChild(p);
    }
    area.appendChild(box);
    setTimeout(() => box.remove(), 2600);
  }

  function fxFinish() {
    fx.running = false;
    fx.endsAt = 0;
    clearInterval(fxTimer); fxTimer = 0;
    const wasWork = fx.mode === 'work';
    const mins = Math.round(fx.total / 60);
    if (wasWork) {
      const bind = fxBind ? Object.assign({}, fxBind) : null;
      const bound = bind && bind.text ? bind.text : '';
      const r = fxLiveRec();
      // v197：轮次记录由 Python 在 focus_end 事务里落库，这里只做表现层
      const after = res => {
        const rec = (res && res.rec) || (DB.focus || []).slice(-1)[0] || { at: Date.now(), min: mins, recall: '' };
        fxSyncFromDB();
        // v142：不再替主人自动勾待办。记完这一轮先问一句：完成 / 再来一轮 / 稍后继续
        if (bind && !fxEnd) fxEnd = { bind: bind, rec: rec, mins: mins };
        bumpAffinity(3, 'focus');
        petReact('done');
        setExp('开心兴奋', 5000);
        fxCelebrate();
        fxChime('focus');
        const label = bound
          ? '「' + bound + '」这轮走完了' + (mins >= 1 ? '，' + mins + ' 分钟' : '') + '，这件事算完成了吗？'
          : (mins >= 1 ? '专注 ' + mins + ' 分钟完成！起来动动吧' : '这一小轮完成，起来动动吧');
        showBubble(label, 6000);
        sysNotify('专注完成 🎉', (bound ? bound + ' · ' : '') + (mins >= 1 ? mins + ' 分钟' : '') + '，起来动动');
        moodApply({ joy: 8, trust: 1 });
        // 收起态不方便翻到专注页：直接在小窗问一句回顾，顺带给出三选一
        if (typeof askMiniRecall === 'function' && document.body.classList.contains('collapsed')) {
          askMiniRecall(rec);
        }
        fxBind = null;
        renderFxEnd();
        if (typeof renderToday === 'function') renderToday();
      };
      if (r && (r.status === 'running' || r.status === 'paused')) {
        focusOp('focus_end', { at: r.at }).then(after);
      } else {
        after(null);
      }
    } else {
      // v142：休息时按陪伴档位换个反应，别每次都是同一张脸
      const mode = companionCfg().mode;
      if (mode === 'quiet') setExp('闭眼口水', 3200);
      else {
        setExp(mode === 'active' ? '星星眼' : '开心兴奋', 3000);
        try { playMotion('nod', { onEnd: () => { if (!act) playMotion('idle'); } }); } catch (e) { /* ignore */ }
      }
      showBubble('休息结束，继续？', 3000);
      fxChime('break');
      sysNotify('休息结束', '准备好了就再来一轮');
    }
    fxSetMode(wasWork ? 'break' : 'work', wasWork ? fxCfg.brk : fxCfg.work);
    fxRender();
    renderWeekly();
  }

  /* v142 专注结束三选一：v197 起决定也走 Python（done 联动勾待办在同一事务里），
     旧 markTodoDone 本地写路径已退役。 */
  function renderFxEnd() {
    const card = $('fxEndCard');
    if (!card) return;
    const collapsedNow = document.body.classList.contains('collapsed');
    const show = !!(fxEnd && !collapsedNow);
    card.hidden = !show;
    document.body.classList.toggle('fx-ended', show);
    if (show) {
      const vr = window.__fxRecallVue;
      if (vr) vr.setVisible(true);
      else {
        const rc = $('fxRecall');
        if (rc) { rc.hidden = false; rc.open = true; }
      }
      const b = fxEnd.bind || {};
      const hasTodo = !!(b.id && b.kind !== 'ck');
      const t = $('fxEndTitle'), task = $('fxEndTask'), done = card.querySelector('[data-fxend="done"]');
      if (t) t.textContent = '这轮 ' + (fxEnd.mins || 0) + ' 分钟，结束了';
      if (task) task.textContent = b.text ? '「' + b.text + '」' : '自由专注';
      if (done) done.hidden = !hasTodo;
      // 面板矮，按钮容易被挤到可视区外：展开时把卡片滚进来
      setTimeout(() => {
        const on = document.querySelector('.view.on');
        if (!on || on.dataset.view !== 'focus') return;
        try { card.scrollIntoView({ block: 'nearest' }); } catch (e) { /* ignore */ }
      }, 120);
    }
    const row = $('miniEndRow');
    if (row && !$('miniRecall').hidden) {
      row.hidden = !fxEnd;
      const d2 = row.querySelector('[data-fxend="done"]');
      if (d2) d2.hidden = !(fxEnd && fxEnd.bind && fxEnd.bind.id && fxEnd.bind.kind !== 'ck');
    }
  }
  function fxChoose(kind) {
    const e = fxEnd;
    if (!e) return false;
    const b = e.bind || {};
    // 小窗里可能一边写了回顾一边点按钮，先把那句留住
    const rb = $('miniRecall');
    if (rb && !rb.hidden && typeof saveMiniRecall === 'function') saveMiniRecall();
    const at = (e.rec && e.rec.at) || 0;
    focusOp('focus_decide', { action: kind, at: at }).then(res => {
      if (!res || !res.ok) {
        if (res && res.err) showBubble(res.err, 2400);
        return;
      }
      if (kind === 'done') {
        showBubble(b.text ? '好，把「' + b.text + '」划掉了' : '这轮完成了', 2200);
      } else if (kind === 'again') {
        showBubble((b.text ? '再来一轮：' + b.text : '再来一轮专注') + '（' + (res.minutes || fxCfg.work) + ' 分钟）', 2600);
      } else {
        showBubble('行，先放着，待办还在', 2000);
      }
      if (typeof renderToday === 'function') renderToday();
      if (typeof renderWeekly === 'function') renderWeekly();
    });
    return true;
  }
  function hideFxEndAndRecall() {
    const card = $('fxEndCard');
    if (card) card.hidden = true;
    document.body.classList.remove('fx-ended');
    const row = $('miniEndRow');
    if (row) row.hidden = true;
    const box = $('miniRecall');
    if (box) box.hidden = true;
    setTimeout(refreshHitRects, 30);
  }
  window.__fxEndState = function () {
    return fxEnd ? { todo: fxEnd.bind && fxEnd.bind.text || '', id: fxEnd.bind && fxEnd.bind.id || '',
                     kind: fxEnd.bind && fxEnd.bind.kind || '', mins: fxEnd.mins,
                     cardHidden: !!($('fxEndCard') || {}).hidden } : null;
  };
  window.__fxChoose = function (k) { return fxChoose(k); };
  window.__fxFinish = function () { fxFinish(); return true; };   // 验收用：把这一轮直接走到结束
  /* v197：recordFocus 已退役——轮次记录由 Python focus_end 事务落库。 */
  function focusMinsOn(ds) {
    return (DB.focus || []).filter(x => x.d === ds).reduce((a, x) => a + (x.min || 0), 0);
  }
  function focusRoundsOn(ds) {
    return (DB.focus || []).filter(x => x.d === ds).length;
  }
  function weekStart() {
    const now = new Date();
    const wd = (now.getDay() + 6) % 7;          // 0 = 周一
    const d = new Date(now); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - wd);
    return d;
  }
  function renderFocusStats() {
    const today = todayKey();
    let wsum = 0;
    const mon = weekStart();
    for (let i = 0; i < 7; i++) {
      const d = new Date(mon); d.setDate(mon.getDate() + i);
      wsum += focusMinsOn(ymd(d));
    }
    const rounds = DB.focus || [];
    const last = rounds[rounds.length - 1];
    const showRecall = !!(fxEnd && last && last.at);
    const hist = rounds.slice(0, -1).filter(r => r.recall).slice(-7).reverse()
      .map(r => r.d + ' · ' + r.min + ' 分钟 · ' + r.recall);
    const vr = window.__fxRecallVue;
    if (vr) {
      vr.render({ show: showRecall, at: last ? String(last.at || '') : '',
                  text: (last && last.recall) || '', label: '这轮学会了什么？', history: hist });
    } else {
      const box = $('fxRecall'), input = $('fxRecallText');
      box.hidden = !showRecall;
      if (!box.hidden && input.dataset.round !== String(last.at)) {
        input.dataset.round = String(last.at);
        input.value = last.recall || '';
        $('fxRecallLabel').textContent = '这轮学会了什么？';
        const history = $('fxRecallHistory');
        history.textContent = '';
        hist.forEach(line => {
          const li = document.createElement('li');
          li.textContent = line;
          history.appendChild(li);
        });
        history.hidden = !history.childElementCount;
      }
    }
    const a = $('fxToday'), b = $('fxTodayMin'), c = $('fxWeek');
    if (a) a.textContent = focusRoundsOn(today);
    if (b) b.textContent = focusMinsOn(today);
    if (c) c.textContent = wsum;
  }
  window.__fxRecallBridge = {
    save(at, text) {
      const round = (DB.focus || []).find(r => String(r.at) === String(at));
      if (!round) return false;
      round.recall = String(text || '').trim().slice(0, 200);
      round.rev = (Number(round.rev) || 0) + 1;
      saveDB();
      renderFocusStats();
      /* 保存后立即通知独立窗，而不是等它下一次 15 秒对表；rev 用于区分迟到回执。 */
      const a = api();
      if (a && typeof a.focus_recall_saved === 'function') {
        try { a.focus_recall_saved(String(at), round.recall, round.rev); } catch (e) { /* ignore */ }
      }
      return true;
    }
  };
  function bindFocus() {
    if (!window.__fxRecallVue) {
      const input = $('fxRecallText');
      input.addEventListener('change', () => {
        const round = (DB.focus || []).find(r => String(r.at) === input.dataset.round);
        if (round) { round.recall = input.value.trim(); saveDB(); }
      });
      input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) input.blur(); });
    }
    const main = $('fxMain'), reset = $('fxReset');
    if (main) main.addEventListener('click', fxStartStop);
    [$('fxEndCard'), $('miniEndRow')].forEach(el => {
      if (!el) return;
      el.addEventListener('click', e => {
        const b = e.target.closest('[data-fxend]');
        if (b) fxChoose(b.dataset.fxend);
      });
    });
    if (reset) reset.addEventListener('click', () => {
      const r = fxLiveRec();
      if (r) focusOp('focus_cancel', { at: r.at });
      fx.running = false; clearInterval(fxTimer); fxTimer = 0;
      fxEnd = null;
      fxSetMode('work', fxCfg.work);
      renderFxEnd();
      fxRender();
      showBubble('重置了，从头来', 1400);
    });
    document.querySelectorAll('.fxLen').forEach(b => {
      b.addEventListener('click', () => {
        const min = +b.dataset.min || 25;
        const r = fxLiveRec();
        if (r && (r.status === 'running' || r.status === 'paused')) {
          focusOp('focus_cancel', { at: r.at });
        }
        if (min === 5) { fxCfg.brk = 5; fxSetMode('break', 5); }
        else { fxCfg.work = min; fxSetMode('work', min); }
        fxRender();
      });
    });
    fxSetMode('work', fxCfg.work);
    fxRender();
    // 收起面板 / 切窗口回来时对一次表，避免被节流的计时器把倒计时拖偏
    document.addEventListener('visibilitychange', fxResync);
    window.addEventListener('focus', fxResync);
    const float = $('fxFloat');
    if (float) float.addEventListener('click', () => {
      toggleCollapse(false);
      goView('focus');
      setTimeout(refreshHitRects, 120);
    });
    const snd = $('fxSound');
    if (snd) {
      snd.checked = fxSoundOn();
      snd.addEventListener('change', () => {
        DB.fxSound = !!snd.checked;
        saveDB();
        if (snd.checked) fxChime('focus');   // 打开时先让人听一声
      });
    }
  }

  /* ================= 课程表 ================= */
  const WD_NAMES = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  function getCourses() {
    DB.courses = DB.courses || [];
    return DB.courses;
  }
  function courseTodayIndex() { return (new Date().getDay() + 6) % 7 + 1; }   // 1..7
  function hm2min(hm) {
    const p = String(hm || '00:00').split(':');
    return (+p[0] || 0) * 60 + (+p[1] || 0);
  }
  /* 第几周：DB.week1 是用户导入时填的「第 1 周周一」 */
  function currentWeek() {
    if (!DB.week1) return null;
    const a = new Date(DB.week1 + 'T00:00:00'), b = new Date();
    if (isNaN(a.getTime())) return null;
    b.setHours(0, 0, 0, 0);
    const n = Math.floor((b - a) / 86400000 / 7) + 1;
    return (n >= 1 && n <= 30) ? n : null;
  }
  function courseActive(c, week, dateKey) {
    // 单次事件（ICS 里没 RRULE）：只在那一天出现，不按周次铺开
    if (c && c.onlyDate) {
      if (dateKey) return dateKey === c.onlyDate;
      const w = weekOfOnlyDate(c.onlyDate);
      return w === null ? true : w === week;
    }
    if (!week || !c.weeks || !c.weeks.length) return true;
    return c.weeks.indexOf(week) >= 0;
  }
  function weekOfOnlyDate(ds) {
    if (!DB.week1) return null;
    const a = new Date(DB.week1 + 'T00:00:00'), b = new Date(ds + 'T00:00:00');
    if (isNaN(a.getTime()) || isNaN(b.getTime())) return null;
    const n = Math.floor((b - a) / 86400000 / 7) + 1;
    return (n >= 1 && n <= 30) ? n : null;
  }
  /* 指定日期的课：计划改到明天/后天时，不能只查「今天」的课表 */
  function coursesOnDate(ds) {
    const key = String(ds || '');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(key)) return [];
    const d = new Date(key + 'T00:00:00');
    if (isNaN(d.getTime())) return [];
    const wk = weekOfOnlyDate(key);
    const day = (d.getDay() + 6) % 7 + 1;
    let all = [];
    try { all = getCourses() || []; } catch (e) { all = []; }
    return all.filter(c => c && !c.tba && c.start && Number(c.day) === day
      && courseActive(c, wk, key)).map(c => ({ name: c.name, start: c.start, end: c.end || '' }));
  }
  /* 课程表看哪一周：DB.csView 0=跟着本周走，N=固定看第 N 周，-1=全部。
     没设「第 1 周周一」时算不出周次，只能退回全部。 */
  function csViewWeek() {
    const cur = currentWeek();
    const want = (typeof DB.csView === 'number') ? DB.csView : 0;
    if (want === -1) return { all: true, week: cur || 1, cur };
    if (want > 0) return { all: false, week: Math.max(1, Math.min(30, want)), cur };
    if (!cur) return { all: true, week: 1, cur: null };
    return { all: false, week: cur, cur };
  }
  function csSetView(v) {
    DB.csView = v;
    saveDB();
    renderCourse();
  }
  /* 时间怎么显示：默认钟点（武大作息换算好的），也可以切回节次。
     没有可信钟点（其它课程 / 作息表没覆盖）就显示「待定」，不编造。 */
  function csPeriodMode() { return DB.csClock === 'period'; }
  function csTimeLabel(c) {
    if (csPeriodMode()) {
      const p = String(c.periodText || '').replace(/^第\s*/, '').replace(/\s*节$/, '');
      return p || c.start || '待定';
    }
    if (c.tba || !c.start) return '待定';
    return c.start;
  }
  function csStartMin(c) { return (c.tba || !c.start) ? 99999 : hm2min(c.start); }
  /* 下一节：从「现在」往后数 7 天，取最近的一门有钟点的课。
     周次没设就按第 1 周算（所有课都算在内），不编造确切周次。 */
  function nextCourseInfo(courses) {
    const week = currentWeek();
    const now = new Date(), nowMin = now.getHours() * 60 + now.getMinutes();
    const today = courseTodayIndex();
    const list = (courses || []).filter(c => !c.tba && c.start && courseActive(c, week));
    for (let off = 0; off < 7; off++) {
      const day = ((today - 1 + off) % 7) + 1;
      const ds = ymd(new Date(now.getFullYear(), now.getMonth(), now.getDate() + off));
      const cand = list.filter(c => c.day === day && courseActive(c, week, ds)
          && (off > 0 || hm2min(c.start) > nowMin))
        .sort((a, b) => hm2min(a.start) - hm2min(b.start));
      if (cand.length) return { c: cand[0], off: off, day: day };
    }
    return null;
  }
  function nextCourseText(courses) {
    const nx = nextCourseInfo(courses);
    if (!nx) return '';
    const when = nx.off === 0 ? '今天' : (nx.off === 1 ? '明天' : WD_NAMES[nx.day - 1]);
    return when + ' ' + nx.c.start + ' ' + nx.c.name + (nx.c.place ? ' · ' + nx.c.place : '');
  }

  function renderCourse() {
    const list = $('csList');
    if (!list) return;
    const cur = currentWeek();
    const view = csViewWeek();
    const inCurWeek = view.all || cur === view.week;   // 这一屏是不是「本周」
    /* 周次条 */
    const lab = $('csWLab'), allBtn = $('csWAll'), hint = $('csWHint');
    if (lab) {
      lab.textContent = view.all ? '全部课程' : ('第 ' + view.week + ' 周');
      lab.classList.toggle('now', !view.all && cur === view.week);
    }
    if (allBtn) {
      // 没设周次时左边按钮改成「设周次」，点了直接去导入面板，别让人对着「本周」点不动
      allBtn.textContent = !cur ? '设周次' : (view.all ? '本周' : '全部');
      allBtn.dataset.act = cur ? '' : 'setweek';
    }
    if (hint) {
      hint.textContent = !cur ? '先设一下第 1 周周一' : (inCurWeek ? '' : '本周是第 ' + cur + ' 周');
    }
    const rowsAll = getCourses();
    const all = (view.all ? rowsAll.slice() : rowsAll.filter(c => courseActive(c, view.week)))
      .sort((a, b) => (a.day - b.day) || (csStartMin(a) - csStartMin(b)));
    const today = courseTodayIndex();
    const nowMin = new Date().getHours() * 60 + new Date().getMinutes();
    const todays = inCurWeek ? all.filter(c => c.day === today).sort((a, b) => csStartMin(a) - csStartMin(b)) : [];
    const live = c => !!c.start && !c.tba;
    const curNow = todays.find(c => live(c) && nowMin >= hm2min(c.start) && nowMin < hm2min(c.start) + 100);
    const next = todays.filter(c => live(c)).find(c => hm2min(c.start) > nowMin) || null;
    const nextId = next ? next.id : null;
    const todayTag = $('csTodayTag');
    if (todayTag) {
      // 翻到别的周时不显示「今天」，免得把那一周的课当成今天的
      todayTag.hidden = !inCurWeek;
      if (!inCurWeek) {
        /* 留空 */
      } else if (!todays.length) {
        todayTag.textContent = '今天没课';
        todayTag.className = 'pp-tag cs-todaytag dim';
      } else if (curNow) {
        todayTag.textContent = '正在上';
        todayTag.className = 'pp-tag cs-todaytag now';
      } else if (next) {
        todayTag.textContent = '下一节';
        todayTag.className = 'pp-tag cs-todaytag next';
      } else {
        todayTag.textContent = '今天已上完';
        todayTag.className = 'pp-tag cs-todaytag dim';
      }
    }
    renderUndo();
    if (!all.length) {
      if (rowsAll.length && !view.all) {
        list.innerHTML = '<div class="csempty">' + wpEmptyArt('course') + '<b>第 ' + view.week + ' 周没课</b>' +
          '<span>这一周整学期都没排课，或者周次还没导入全。</span>' +
          '<button type="button" id="csWeekAllEmpty">看全部课</button></div>';
      } else {
        list.innerHTML = '<div class="csempty">' + wpEmptyArt('course') + '<b>还没有课表</b>' +
          '<span>登录一次教务，自动读本学期；也能用浏览器脚本送进来。</span>' +
          '<button type="button" id="csEmptyImport">登录教务导入</button></div>';
      }
      renderCourseCount(); return;
    }
    let html = '';
    let lastDay = null;
    /* 下一节可能不在今天（傍晚导入时最常见），跨天也要有一枚小标 */
    const nxAny = nextCourseInfo(all);
    const nxAnyId = nxAny ? nxAny.c.id : null;
    const nxAnyWhen = nxAny ? (nxAny.off === 0 ? '今天' : (nxAny.off === 1 ? '明天' : WD_NAMES[nxAny.day - 1])) : '';
    all.forEach(c => {
      if (c.day !== lastDay) {
        lastDay = c.day;
        const isToday = inCurWeek && c.day === today;
        html += '<div class="csday' + (isToday ? ' today' : '') + '">' +
          (WD_NAMES[c.day - 1] || '待安排') + (isToday ? '<span class="ptab today">今天</span>' : '') + '</div>';
      }
      const tba = c.tba || !c.start;
      const isNow = inCurWeek && !tba && c.day === today && nowMin >= hm2min(c.start) && nowMin < hm2min(c.start) + 100;
      const isNext = inCurWeek && (c.id === nextId || c.id === nxAnyId);
      const nxTag = (inCurWeek && c.id === nxAnyId && !isNow) ? '<i class="csnx">' + nxAnyWhen + '</i>' : '';
      /* 只看某一周时周次是废话，只有「全部」视图才标出来 */
      const weekNote = (view.all && c.rawWeek) ? '<small>' + esc(c.rawWeek) + '</small>' : '';
      html += '<div class="csrow' + (isNow ? ' now' : '') + (isNext ? ' next' : '') + (tba ? ' tba' : '') + '"' +
        ' data-csrow="' + c.id + '" role="button" tabindex="0"' +
        ' aria-label="' + esc(c.name) + ' ' + (WD_NAMES[c.day - 1] || '未排星期') +
        (tba ? '，待安排' : ' ' + c.start) + '，查看详情">' +
        '<span class="cst">' + esc(csTimeLabel(c)) + '</span>' +
        '<div class="csb"><span class="csn">' + nxTag + esc(c.name) + weekNote + '</span>' +
        (c.place ? '<span class="csp">' + esc(c.place) + '</span>' : '') + '</div>' +
        '<button class="csx" data-csdel="' + c.id + '" title="删除这门课"' +
        ' aria-label="删除 ' + esc(c.name) + '">✕</button></div>';
    });
    list.innerHTML = html;
    renderCourseCount();
  }
  /* ---- 导入后的撤销入口（备份保存在 data.json 里，重启后仍在） ---- */
  const CS_UNDO_TTL = 24 * 3600 * 1000;
  let csSaving = false;      // 确认替换 / 撤销 正在等原生写盘
  function csUndo() {
    const u = DB.csUndo;
    if (!u || !Array.isArray(u.courses)) return null;
    const at = Date.parse(u.at || '');
    if (!isNaN(at) && Date.now() - at > CS_UNDO_TTL) return null;
    return u;
  }
  function renderUndo() {
    const el = $('csUndo');
    if (!el) return;
    const u = csUndo();
    el.hidden = !u;
    if (!u) return;
    const n = $('csUndoN');
    if (n) n.textContent = u.courses.length;
  }
  function undoCourseImport() {
    const u = csUndo();
    if (!u) { renderUndo(); return; }
    if (csSaving) return;
    const nextCourses = u.courses.map(c => Object.assign({}, c, { id: c.id || uid() }));
    const nextWeek = u.week1 || '';
    const nextDB = Object.assign({}, DB, { courses: nextCourses, week1: nextWeek, csUndo: null });
    csSaving = true;
    const btn = $('csUndoBtn');
    if (btn) { btn.disabled = true; btn.textContent = '保存中…'; }
    saveTextConfirmed(dbText(nextDB)).then(res => {
      csSaving = false;
      if (btn) { btn.disabled = false; btn.textContent = '撤销'; }
      if (!res.ok) {                     /* 撤销也要等写盘成功：失败就原样留着，可再点一次 */
        showBubble('撤销没保存成功，课表没动：' + res.err, 3400);
        return;
      }
      DB.courses = nextCourses;
      DB.week1 = nextWeek;
      DB.csUndo = null;
      try { localStorage.setItem(KEY, dbText()); } catch (e) { /* ignore */ }
      renderCourse(); refreshMoreCounts(); renderWeekly(); renderUndo();
      showBubble('已恢复原课表 ' + DB.courses.length + ' 门', 2000);
    });
  }
  /* ---- 课程详情：点一行或按 Enter/Space 打开，Esc 关 ---- */
  let csSel = null;
  function courseEnd(c) {
    if (c.end) return c.end;
    const m = hm2min(c.start) + 45;
    return String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
  }
  function weekText(c) {
    if (c.rawWeek) return c.rawWeek;
    if (c.onlyDate) return (c.onlyDate || '').slice(5).replace('-', '/') + ' 一次';
    const ws = c.weeks || [];
    if (!ws.length) return '每周';
    const out = [];
    let s = ws[0], p = ws[0];
    for (let i = 1; i < ws.length; i++) {
      const w = ws[i];
      if (w === p + 1) { p = w; continue; }
      out.push(s === p ? String(s) : s + '–' + p);
      s = p = w;
    }
    out.push(s === p ? String(s) : s + '–' + p);
    return out.join('、') + ' 周';
  }
  function openCourseDetail(id) {
    const c = getCourses().find(x => x.id === id);
    if (!c) return;
    csSel = id;
    const body = $('csdBody');
    if (body) {
      const isToday = c.day === courseTodayIndex();
      const tba = c.tba || !c.start;
      const when = tba
        ? (c.periodText || '待安排') + '（没有固定时间）'
        : c.start + '–' + courseEnd(c) + (c.periodText ? ' · ' + c.periodText : '');
      body.innerHTML =
        '<div class="csd-name">' + esc(c.name) + '</div>' +
        '<div class="csd-row"><em>时间</em><span>' + (WD_NAMES[c.day - 1] || '未排星期') + ' ' + esc(when) +
          (isToday && !tba ? ' <span class="ptab today">今天</span>' : '') + '</span></div>' +
        (c.place ? '<div class="csd-row"><em>地点</em><span>' + esc(c.place) + '</span></div>'
                 : '<div class="csd-row"><em>地点</em><span class="csd-miss">未排地点</span></div>') +
        '<div class="csd-row"><em>周次</em><span>' + esc(weekText(c)) + '</span></div>' +
        (c.teacher ? '<div class="csd-row"><em>教师</em><span>' + esc(c.teacher) + '</span></div>' : '') +
        (c.from === 'whu'
          ? '<div class="csd-row"><em>来源</em><span>武大课表' + (c.adjust ? ' · 调课（原安排待核对）' : '') + '</span></div>'
          : (c.adjust ? '<div class="csd-row"><em>来源</em><span>调课（原安排待核对）</span></div>' : '')) +
        '<div class="cs-detail-extra"><button class="csd-clock" id="csdClock">' +
          (csPeriodMode() ? '时间改成钟点' : '时间改成节次') + '</button></div>';
    }
    const d = $('csDetail');
    if (d) {
      d.hidden = false;
      setTimeout(() => { const b = $('csDetailClose'); if (b) b.focus(); }, 20);
    }
  }
  function closeCourseDetail(refocus) {
    const d = $('csDetail');
    if (d) d.hidden = true;
    if (refocus && csSel) {
      const row = document.querySelector('#csList [data-csrow="' + csSel + '"]');
      if (row) { try { row.focus(); } catch (e) {} }
    }
    csSel = null;
  }
  function deleteCourse(id) {
    DB.courses = getCourses().filter(c => c.id !== id);
    saveDB();
    renderCourse();
  }
  function renderCourseCount() {
    const n = getCourses().length;
    const el = $('moreCourseN');
    if (el) el.textContent = n ? n + ' 门' : '未设置';
  }
  function addCourse() {
    const nameEl = $('csName'), dayEl = $('csDay'), startEl = $('csStart'), placeEl = $('csPlace');
    if (!nameEl) return;
    const name = nameEl.value.trim();
    if (!name) { nameEl.focus(); return; }
    getCourses().push({
      id: uid(), name,
      day: +dayEl.value || courseTodayIndex(),
      start: startEl.value || '08:00',
      place: (placeEl && placeEl.value.trim()) || '',
      from: 'manual'
    });
    nameEl.value = '';
    if (placeEl) placeEl.value = '';
    saveDB();
    renderCourse();
    closeCsForm();
    showBubble('记下了：' + name, 1600);
  }
  function closeCsForm() {
    const form = $('csForm'), tog = $('csAddToggle');
    if (form) form.hidden = true;
    if (tog) tog.hidden = false;
  }
  // 课前 10 分钟提醒（同一条只响一次）
  const courseNotified = new Set();
  function checkCourse() {
    const today = courseTodayIndex();
    const nowMin = new Date().getHours() * 60 + new Date().getMinutes();
    const week = currentWeek();
    getCourses().forEach(c => {
      if (c.day !== today || !courseActive(c, week, todayKey())) return;
      const left = hm2min(c.start) - nowMin;
      const key = c.id + '@' + todayKey() + '#' + c.start;
      if (left > 0 && left <= 10 && !courseNotified.has(key)) {
        if (!sayOnce('course:' + key)) return;      // v149：这一节今天提醒过就不再提
        courseNotified.add(key);
        showBubble('下一节：' + c.name + (c.place ? ' · ' + c.place : '') + '（' + c.start + '）', 5000);
        petReact('alert');
        notify('要上课了', c.name + (c.place ? ' @ ' + c.place : '') + ' ' + c.start);
      }
    });
  }

  /* ================= 学习周报 ================= */
  function ckDoneOn(ds) {
    return getTasks().reduce((a, t) => a + ((t.days && t.days[ds]) ? 1 : 0), 0);
  }
  function todoDoneOn(ds) {
    // v141 回归修复：按「实际完成日」算，不看待办当初写在哪天。
    // 上周建、这周勾掉的一条，归档前后都应该算进这周。
    const live = (DB.todos || []).filter(t => t.done && todoDoneDay(t) === ds).length;
    return live + ((DB.doneDays || {})[ds] || 0);
  }
  function ckRateOn(mon) {
    const tasks = getTasks();
    if (!tasks.length) return null;
    let hit = 0, all = 0;
    for (let i = 0; i < 7; i++) {
      const d = new Date(mon); d.setDate(mon.getDate() + i);
      const ds = ymd(d);
      if (ds > todayKey()) continue;
      tasks.forEach(t => { all++; if (t.days && t.days[ds]) hit++; });
    }
    return all ? Math.round(hit / all * 100) : null;
  }
  let wkOffset = 0;   // v142：周报往期翻页，0=本周，1=上一周…
  let wkMode = 'week'; // v200 F2：week / month / term 复盘口径
  function weekStartAt(off) {
    const d = weekStart();
    if (off) d.setDate(d.getDate() - 7 * off);
    return d;
  }
  function renderWeekly() {
    const bars = $('wkBars'), nums = $('wkNums'), head = $('wkHead'), tip = $('wkTip');
    if (!bars) return;
    const range = $('wkRange'), prev = $('wkPrev'), next = $('wkNext');

    // v200 F2：月 / 学期口径——按周聚合出柱子，数字来自 periodDigest；往期翻页仅周口径可用。
    if (wkMode !== 'week') {
      const kind = wkMode === 'term' ? 'term' : 'month';
      const d = window.__periodDigest(kind, 0);
      if (range) range.textContent = kind === 'term' ? '本学期' : '本月';
      if (prev) prev.disabled = true;
      if (next) next.disabled = true;
      const weeks = (d.weeks || []).map(w => {
        const ds = w.days || [];
        return { label: w.label || '', min: ds.reduce((a, x) => a + (Number(x.focusMin) || 0), 0),
          ck: ds.reduce((a, x) => a + (Number(x.ckDone) || 0), 0),
          todo: ds.reduce((a, x) => a + (Number(x.done) || 0), 0) };
      });
      const maxMin = Math.max(25, ...weeks.map(x => x.min));
      bars.innerHTML = weeks.map(x =>
        '<div class="wkb"><i style="height:' + Math.round(x.min / maxMin * 100) + '%"></i>' +
        '<b>' + (x.min || '') + '</b><span class="wkl">' + esc(x.label) + '</span></div>').join('');
      const totalMin = d.focusMin || 0, totalCk = (d.checkin && d.checkin.hit) || 0, totalTodo = d.done || 0;
      if (nums) {
        nums.innerHTML =
          '<div><b>' + totalMin + '</b><span>专注分钟</span></div>' +
          '<div><b>' + totalCk + '</b><span>打卡次数</span></div>' +
          '<div><b>' + totalTodo + '</b><span>完成待办</span></div>';
      }
      if (head) head.textContent = String(d.start || '').replace(/-/g, '/') + ' — ' + String(d.end || '').replace(/-/g, '/');
      if (tip) {
        let msg = '';
        if (d.empty) msg = '这段时间还没开始，先来一轮专注吧';
        else {
          msg = '日均专注 ' + d.dailyAvg + ' 分钟（' + d.activeDays + ' 个有效天数）';
          if (d.bestDay) msg += ' · 最拼的是 ' + d.bestDay.date.slice(5) + '（' + d.bestDay.focusMin + ' 分钟）';
          if (d.steadiestWeek) msg += ' · 最稳的一段 ' + d.steadiestWeek.label;
        }
        tip.textContent = msg;
      }
      renderPeriodList(d.start, d.end);
      return;
    }

    const mon = weekStartAt(wkOffset);
    if (range) range.textContent = wkOffset === 0 ? '本周' : ('往回 ' + wkOffset + ' 周');
    if (prev) prev.disabled = false;
    if (next) next.disabled = wkOffset === 0;
    const days = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(mon); d.setDate(mon.getDate() + i);
      const ds = ymd(d);
      days.push({ ds, label: '一二三四五六日'[i], min: focusMinsOn(ds), ck: ckDoneOn(ds), todo: todoDoneOn(ds) });
    }
    const maxMin = Math.max(25, ...days.map(x => x.min));
    const todayDs = todayKey();
    bars.innerHTML = days.map(x =>
      '<div class="wkb' + (x.ds === todayDs ? ' today' : '') + '">' +
      '<i style="height:' + Math.round(x.min / maxMin * 100) + '%"></i>' +
      '<b>' + (x.min || '') + '</b></div>').join('');
    const totalMin = days.reduce((a, x) => a + x.min, 0);
    const totalCk = days.reduce((a, x) => a + x.ck, 0);
    const totalTodo = days.reduce((a, x) => a + x.todo, 0);
    if (nums) {
      nums.innerHTML =
        '<div><b>' + totalMin + '</b><span>专注分钟</span></div>' +
        '<div><b>' + totalCk + '</b><span>打卡次数</span></div>' +
        '<div><b>' + totalTodo + '</b><span>完成待办</span></div>';
    }
    if (head) head.textContent = days[0].ds.replace(/-/g, '/') + ' — ' + days[6].ds.replace(/-/g, '/');
    if (tip) {
      const best = days.slice().sort((a, b) => b.min - a.min)[0];
      let msg = '';
      if (!totalMin && !totalCk && !totalTodo) msg = '这周还没开始，先来一轮专注吧';
      else if (best && best.min > 0) msg = '最拼的一天是周' + best.label + '（' + best.min + ' 分钟）';
      const rate = ckRateOn(mon);
      if (rate !== null) msg += (msg ? ' · ' : '') + '打卡率 ' + rate + '%';
      tip.textContent = msg;
    }
    renderWeekList(days);
    enhanceStudyWeek(days[0].ds, days[6].ds);
  }

  /* v218：把后端 day_report 的上课/自述自习/专注合计与每日学习内容并进周报。
     本地 focus 轮次先同步渲染，这份数据异步回来后只增强数字卡、提示和列表，
     用请求序号防止快速翻周时旧响应覆盖新周。 */
  let studyDigestSeq = 0;
  function enhanceStudyWeek(mon, end) {
    const a = api();
    if (!a || typeof a.study_weekly !== 'function') return;
    const seq = ++studyDigestSeq;
    Promise.resolve(a.study_weekly(mon)).then(r => {
      if (seq !== studyDigestSeq || !r || r.ok === false) return;
      const nums = $('wkNums'), tip = $('wkTip'), box = $('wkList');
      if (nums && r.total_min != null) {
        const first = nums.querySelector('div:first-child');
        if (first) {
          const b = first.querySelector('b'), s = first.querySelector('span');
          if (b) b.textContent = r.total_min;
          if (s) s.textContent = '学习分钟(课+自习+专注)';
          first.title = '上课 ' + (r.class_min || 0) + ' + 自述自习 '
            + (r.study_min || 0) + ' + 专注 ' + (r.focus_min || 0) + '（按你的要求直接相加，可能有重叠）';
        }
      }
      if (tip) {
        const parts = [];
        if (r.class_min) parts.push('上课 ' + r.class_min);
        if (r.study_min) parts.push('自述自习 ' + r.study_min);
        if (r.focus_min) parts.push('专注 ' + r.focus_min);
        if (parts.length) {
          tip.textContent += (tip.textContent ? ' · ' : '')
            + '学习合计 ' + (r.total_min || 0) + ' 分钟（' + parts.join(' + ') + '，直接相加）';
        }
      }
      if (box && Array.isArray(r.days) && r.days.length) {
        const dw = ['日', '一', '二', '三', '四', '五', '六'];
        const rows = r.days.slice().sort((x, y) => (x.day < y.day ? 1 : -1)).map(d => {
          const topics = Array.isArray(d.topics) ? d.topics.filter(Boolean).join('、') : '';
          const note = d.note || '';
          const content = topics + (note ? ((topics ? '：' : '') + note) : '');
          if (!content && !(d.study_min || 0) && !(d.play_min || 0)) return '';
          const dd = new Date(d.day + 'T00:00:00');
          const label = '周' + (isNaN(dd.getTime()) ? '?' : dw[dd.getDay()]);
          const main = content || ('学习 ' + (d.study_min || 0) + ' 分钟');
          const mn = d.study_min ? (d.study_min + ' 分自述') : (d.play_min ? '' : '');
          const rc = d.play_min ? ('娱乐 ' + d.play_min + ' 分') : '';
          return '<div class="wkrow wk-study"><span class="dw">' + label + '</span>'
            + '<span class="nm">' + esc(main) + '</span>'
            + '<span class="mn">' + mn + '</span>'
            + '<span class="rc">' + rc + '</span></div>';
        }).join('');
        if (rows) {
          const empty = box.querySelector('.empty');
          if (empty) empty.remove();
          box.insertAdjacentHTML('beforeend', rows);
        }
      }
      if (box && Array.isArray(r.sprints) && r.sprints.length) {
        const srows = r.sprints.map(s => {
          const meta = '本周完成 ' + (s.week_done || 0) + ' 天'
            + ' · 断 ' + (s.week_missed || 0)
            + ' · 空白 ' + (s.week_blank || 0)
            + ' · 连打 ' + (s.streak || 0)
            + ' · 总进度 ' + (s.done_days || 0) + '/' + (s.total_days || 0);
          return '<div class="wkrow wk-sprint"><span class="dw">计划</span>'
            + '<span class="nm">' + esc(s.title || '小计划') + '</span>'
            + '<span class="mn">' + meta + '</span><span class="rc"></span></div>';
        }).join('');
        if (srows) {
          const empty = box.querySelector('.empty');
          if (empty) empty.remove();
          box.insertAdjacentHTML('beforeend', srows);
        }
      }
    }).catch(() => {});
  }

  /* v140：周报要能回答「时间花在哪」——按轮列出：哪天、做的是哪件事、多久、记了什么 */
  function renderWeekList(days) {
    const box = $('wkList'), sum = $('wkSum');
    if (!box) return;
    const mon = days[0].ds, end = days[6].ds;
    const rounds = (DB.focus || []).filter(r => r.d >= mon && r.d <= end)
      .sort((a, b) => (b.at || 0) - (a.at || 0));
    if (!rounds.length) {
      box.innerHTML = '<div class="empty" style="font-size:10px">这周还没有专注记录</div>';
    } else {
      const dw = ['日', '一', '二', '三', '四', '五', '六'];
      box.innerHTML = rounds.slice(0, 40).map(r => {
        const d = new Date(r.d + 'T00:00:00');
        const label = '周' + (isNaN(d.getTime()) ? '?' : dw[d.getDay()]);
        return '<div class="wkrow"><span class="dw">' + label + '</span>'
          + '<span class="nm">' + esc(r.todo || '自由专注') + '</span>'
          + '<span class="mn">' + (r.min || 0) + ' 分</span>'
          + '<span class="rc">' + (r.recall ? esc(r.recall) : '') + '</span></div>';
      }).join('');
    }
    if (sum) {
      const by = {};
      rounds.forEach(r => { const k = r.todo || '自由专注'; by[k] = (by[k] || 0) + (r.min || 0); });
      const top = Object.keys(by).sort((a, b) => by[b] - by[a])[0];
      const recallN = rounds.filter(r => r.recall).length;
      const total = rounds.reduce((a, r) => a + (r.min || 0), 0);
      sum.textContent = rounds.length
        ? ((wkOffset ? '这一周 ' : '这周 ') + rounds.length + ' 轮 · ' + total + ' 分钟'
          + (top ? ' · 花最多的是「' + top + '」' + by[top] + ' 分钟' : '')
          + (recallN ? ' · ' + recallN + ' 条回顾' : ' · 还没有回顾'))
        : '开始第一轮专注后，这里会一行行攒起来';
    }
    renderWeekTasks(rounds);
  }

  /* v200 F2：月 / 学期明细——任意日期区间内的专注轮次，复用周报的行样式。 */
  function renderPeriodList(mon, end) {
    const box = $('wkList'), sum = $('wkSum');
    if (!box) return;
    const rounds = (DB.focus || []).filter(r => r.d >= mon && r.d <= end)
      .sort((a, b) => (b.at || 0) - (a.at || 0));
    if (!rounds.length) {
      box.innerHTML = '<div class="empty" style="font-size:10px">这段时间还没有专注记录</div>';
    } else {
      const dw = ['日', '一', '二', '三', '四', '五', '六'];
      box.innerHTML = rounds.slice(0, 60).map(r => {
        const d = new Date(r.d + 'T00:00:00');
        const label = '周' + (isNaN(d.getTime()) ? '?' : dw[d.getDay()]);
        return '<div class="wkrow"><span class="dw">' + label + '</span>'
          + '<span class="nm">' + esc(r.todo || '自由专注') + '</span>'
          + '<span class="mn">' + (r.min || 0) + ' 分</span>'
          + '<span class="rc">' + (r.recall ? esc(r.recall) : '') + '</span></div>';
      }).join('');
    }
    if (sum) {
      const total = rounds.reduce((a, r) => a + (r.min || 0), 0);
      const recallN = rounds.filter(r => r.recall).length;
      sum.textContent = rounds.length
        ? ('这段时间 ' + rounds.length + ' 轮 · ' + total + ' 分钟'
          + (recallN ? ' · ' + recallN + ' 条回顾' : ' · 还没有回顾'))
        : '开始第一轮专注后，这里会一行行攒起来';
    }
    renderWeekTasks(rounds);
  }

  /* v159：按任务看这一周——各花多久、做了几轮、最后一条回顾、这件事完没完 */
  function renderWeekTasks(rounds) {
    const box = $('wkTasks');
    if (!box) return;
    if (!rounds.length) {
      box.innerHTML = '<div class="empty" style="font-size:10px">按任务汇总的是绑了待办的专注计时：开始专注并关联任务后，这里会列出每件事的时长、轮数和回顾。口头报的学习内容在上面「这一周做了什么」按天显示。</div>';
      return;
    }
    const map = {};
    rounds.forEach(r => {
      const key = r.todoId || ('n:' + (r.todo || ''));
      const it = map[key] || (map[key] = { name: r.todo || '自由专注', id: r.todoId || '', min: 0, n: 0, recall: '', recallAt: 0 });
      it.min += Number(r.min) || 0;
      it.n += 1;
      /* 轮次是按新到旧排的，回顾要挑「最近一条写过字的」，别被最新的空白轮盖掉 */
      if (r.recall && (r.at || 0) >= it.recallAt) { it.recallAt = r.at || 0; it.recall = r.recall; }
    });
    const list = Object.keys(map).map(k => map[k]).sort((a, b) => b.min - a.min);
    box.innerHTML = list.map(it => {
      let done = false;
      const td = it.id
        ? (DB.todos || []).filter(t => t.id === it.id)[0]
        : (DB.todos || []).filter(t => t.text === it.name)[0];
      if (td) done = !!td.done;
      return '<div class="wktask' + (done ? ' done' : '') + '">'
        + '<b>' + esc(it.name) + '</b>'
        + '<em>' + it.min + ' 分 · ' + it.n + ' 轮</em>'
        + '<span class="st">' + (done ? '✓ 已完成' : (it.id ? '还没完成' : '没绑待办')) + '</span>'
        + (it.recall ? '<p>' + esc(it.recall) + '</p>' : '')
        + '</div>';
    }).join('');
  }

  /* ---- v142 往期周报导出 / 数据备份与恢复 ----
     周报导出成带 frontmatter 的 Markdown，直接丢进 Obsidian 库就能归档；
     备份只包含课表、待办、专注、倒数日和打卡，恢复前先 snapshot()，后悔了能撤销。 */
  function weekMarkdown(off) {
    const mon = weekStartAt(off || 0);
    const days = [];
    for (let i = 0; i < 7; i++) {
      const d = new Date(mon); d.setDate(mon.getDate() + i);
      days.push({ ds: ymd(d), label: '一二三四五六日'[i], min: focusMinsOn(ymd(d)), ck: ckDoneOn(ymd(d)), todo: todoDoneOn(ymd(d)) });
    }
    const a = days[0].ds, b = days[6].ds;
    const rounds = (DB.focus || []).filter(r => r.d >= a && r.d <= b).sort((x, y) => (x.at || 0) - (y.at || 0));
    const totalMin = days.reduce((s, x) => s + x.min, 0);
    const totalCk = days.reduce((s, x) => s + x.ck, 0);
    const totalTodo = days.reduce((s, x) => s + x.todo, 0);
    const lines = ['---', 'title: 糯米学习周报 ' + a + ' ~ ' + b, 'date: ' + todayKey(),
      'tags: [糯米, 学习周报]', '---', '', '# 学习周报 · ' + a.replace(/-/g, '/') + ' — ' + b.replace(/-/g, '/'), '',
      '- 专注分钟：' + totalMin, '- 打卡次数：' + totalCk, '- 完成待办：' + totalTodo,
      '- 专注轮次：' + rounds.length, ''];
    days.forEach(x => {
      if (!x.min && !x.ck && !x.todo) return;
      lines.push('- 周' + x.label + '（' + x.ds.slice(5).replace('-', '/') + '）：' + x.min + ' 分钟 · '
        + x.ck + ' 次打卡 · ' + x.todo + ' 件待办');
    });
    lines.push('', '## 每一轮', '');
    if (!rounds.length) lines.push('这周没有专注记录。');
    rounds.forEach(r => {
      lines.push('- ' + r.d.slice(5).replace('-', '/') + ' · ' + (r.todo || '自由专注') + ' · ' + (r.min || 0) + ' 分钟'
        + (r.recall ? '：' + r.recall : ''));
    });
    lines.push('', '> 由糯米导出。', '');
    return lines.join('\n');
  }
  function exportWeekly() {
    if (wkMode !== 'week') {
      const kind = wkMode === 'term' ? 'term' : 'month';
      const md = window.__periodMd(kind, 0, '');
      const d = window.__periodDigest(kind, 0);
      const name = '糯米-' + (kind === 'term' ? '学期复盘' : '月度复盘') + '-' + ymd(new Date()) + '.md';
      const ok = saveTextFile(name, md, 'text/markdown');
      const msg = $('wkMsg');
      if (msg) msg.textContent = ok ? ('导出好了：' + name + '（' + (d.start || '') + ' ~ ' + (d.end || '') + '）') : '导出没成功';
      showBubble(ok ? '复盘导出好了，放 Obsidian 里吧' : '导出没成功', 2600);
      return ok;
    }
    const mon = weekStartAt(wkOffset);
    const d = new Date(mon); const end = new Date(mon); end.setDate(mon.getDate() + 6);
    const name = '糯米-学习周报-' + ymd(mon) + '-' + ymd(end) + '.md';
    const ok = saveTextFile(name, weekMarkdown(wkOffset), 'text/markdown');
    const msg = $('wkMsg');
    if (msg) msg.textContent = ok ? '导出好了：' + name + '（放进 Obsidian 库即可）' : '导出没成功';
    showBubble(ok ? '周报导出好了，放 Obsidian 里吧' : '导出没成功', 2600);
    return ok;
  }
  /* v200 F3：全量导出——聊天原文 + 学习域 + 记忆 + data.json 快照，脱敏后打包 zip；
     后台线程生成，完成后气泡提示并在资源管理器定位。 */
  function exportAllData() {
    const a = api();
    if (!a || typeof a.export_all_data !== 'function') {
      showBubble('这个版本不支持全量导出', 2400); return Promise.resolve(false);
    }
    showBubble('正在打包全部数据…', 2000);
    return Promise.resolve(a.export_all_data(true)).then(r => {
      if (r && r.ok) {
        const m = r.manifest || {};
        const n = (m.counts && m.counts.messages) || 0;
        showBubble('导出好了，共 ' + (m.entry_count || 0) + ' 个文件（聊天 ' + n + ' 条）', 3200);
        if (typeof a.export_all_reveal === 'function') a.export_all_reveal(r.path);
        return true;
      }
      showBubble('导出没成功：' + ((r && r.err) || '稍后再试'), 3200);
      return false;
    }).catch(e => { showBubble('导出没成功：' + e, 3200); return false; });
  }
  /* P0-5：生成脱敏诊断包——版本/日志尾部/数据库表计数/插件状态，不含聊天正文与密钥。 */
  function exportDiagnostics() {
    const a = api();
    if (!a || typeof a.export_diagnostics !== 'function') {
      showBubble('这个版本不支持诊断包', 2400); return Promise.resolve(false);
    }
    showBubble('正在整理诊断包…', 2000);
    return Promise.resolve(a.export_diagnostics(true)).then(r => {
      if (r && r.ok) {
        showBubble('诊断包生成好了，已脱敏', 3200);
        if (typeof a.export_all_reveal === 'function') a.export_all_reveal(r.path);
        return true;
      }
      showBubble('诊断包没生成：' + ((r && r.err) || '稍后再试'), 3200);
      return false;
    }).catch(e => { showBubble('诊断包没生成：' + e, 3200); return false; });
  }
  /* v146：备份升到 v2——带上聊天原文的清单（条数、首尾时间、样本 id），
     恢复前先把「将导入什么」摊开给人看，导完再核对条数。 */
  function backupStats(o) {
    const rows = (o && o.chat && Array.isArray(o.chat.rows)) ? o.chat.rows : [];
    const ats = rows.map(m => String(m.at || '')).filter(Boolean).sort();
    return {
      version: Number((o && o.v) || 1),
      at: String((o && o.at) || '').replace('T', ' ').slice(0, 16),
      courses: (o.courses || []).length, todos: (o.todos || []).length,
      focus: (o.focus || []).length, dues: (o.dues || []).length,
      ck: (o.ckTasks || []).length,
      chat: rows.length || Number((o.chat && o.chat.n) || o.chatN || 0) || 0,
      from: ats.length ? ats[0].slice(0, 10) : '', to: ats.length ? ats[ats.length - 1].slice(0, 10) : ''
    };
  }
  function backupPreview(o) {
    const s = backupStats(o);
    if (!s.at && !s.chat && !s.courses && !s.todos && !s.focus) return '';
    const parts = ['备份于 ' + (s.at || '未知时间')];
    if (s.courses) parts.push('课表 ' + s.courses + ' 门');
    if (s.todos) parts.push('待办 ' + s.todos + ' 条');
    if (s.focus) parts.push('专注 ' + s.focus + ' 轮');
    if (s.dues) parts.push('倒数日 ' + s.dues + ' 条');
    if (s.ck) parts.push('打卡任务 ' + s.ck + ' 个');
    if (s.chat) parts.push('聊天 ' + s.chat + ' 条' + (s.from ? '（' + s.from + ' ~ ' + s.to + '）' : ''));
    if (!s.chat && s.version < 2) parts.push('不含聊天记录（旧版备份）');
    return parts.join(' · ');
  }
  function backupText(chatRows) {
    /* 不传就用本地镜像（老钩子是同步的）；按钮走全库，传进来的是 500 条一页读出来的全量 */
    const rows = Array.isArray(chatRows) ? chatRows : chatAll();
    const ats = rows.map(m => String(m.at || '')).filter(Boolean).sort();
    const o = {
      v: 2, at: new Date().toISOString(), app: '糯米',
      week1: DB.week1 || '', courses: DB.courses || [], todos: DB.todos || [],
      dues: DB.dues || [], focus: DB.focus || [], ckTasks: DB.ckTasks || [],
      doneDays: DB.doneDays || {}, rest: DB.rest || {},
      chat: {
        n: rows.length, oldest: ats[0] || '', newest: ats[ats.length - 1] || '',
        ids: rows.length ? rows.slice(0, 3).map(m => m.id || '').filter(Boolean) : [],
        rows: rows.map(m => ({ id: m.id, role: m.role, text: m.text, at: m.at || '', think: m.think, secs: m.secs }))
      },
      counts: {
        courses: (DB.courses || []).length, todos: (DB.todos || []).length,
        focus: (DB.focus || []).length, dues: (DB.dues || []).length,
        ckTasks: (DB.ckTasks || []).length, chat: rows.length
      }
    };
    return JSON.stringify(o, null, 2);
  }
  function backupData() {
    const d = new Date(), stamp = ymd(d);
    const done = rows => {
      const txt = backupText(rows);
      const ok = saveTextFile('糯米-数据备份-' + stamp + '.json', txt, 'application/json');
      const n = rows ? rows.length : chatAll().length;
      const s = '备份好了：课程 ' + (DB.courses || []).length + ' 门 · 待办 '
        + (DB.todos || []).length + ' 条 · 专注 ' + (DB.focus || []).length + ' 轮 · 聊天 ' + n + ' 条';
      const msg = $('wkMsg');
      if (msg) msg.textContent = ok ? s : '备份没成功';
      showBubble(ok ? '数据备份好了（含 ' + n + ' 条聊天）' : '备份没成功', 2400);
      return ok;
    };
    if (!chatStoreOn) return done(null);
    chatStoreAll().then(rows => done(rows || null));
    return true;
  }
  function applyBackup(o) {
    if (!o || typeof o !== 'object') return { ok: false, err: '不是备份文件' };
    const has = ['courses', 'todos', 'focus', 'dues', 'ckTasks'].some(k => Array.isArray(o[k]));
    const rows = (o.chat && Array.isArray(o.chat.rows)) ? o.chat.rows : [];
    if (!has && !rows.length) return { ok: false, err: '文件里没有课表/待办/专注记录' };
    snapshot();
    if (typeof o.week1 === 'string') DB.week1 = o.week1;
    if (Array.isArray(o.courses)) DB.courses = o.courses;
    if (Array.isArray(o.todos)) DB.todos = o.todos;
    if (Array.isArray(o.dues)) DB.dues = o.dues;
    if (Array.isArray(o.focus)) DB.focus = o.focus;
    if (Array.isArray(o.ckTasks)) DB.ckTasks = o.ckTasks;
    if (o.doneDays && typeof o.doneDays === 'object') DB.doneDays = o.doneDays;
    if (o.rest && typeof o.rest === 'object') DB.rest = o.rest;
    saveDB();
    renderTodo(); renderDue(); renderCheckin(); renderMistake(); renderCalendar(); renderWeekly(); renderToday();
    /* 聊天只并入、不删除：同 id 会被库挡掉，所以重复恢复同一份不会翻倍 */
    if (rows.length) chatStorePush(rows);
    /* 核对：数量对不上就说出来，别默默当成功 */
    const bad = [];
    if (Array.isArray(o.courses) && (DB.courses || []).length !== o.courses.length) bad.push('课表');
    if (Array.isArray(o.todos) && (DB.todos || []).length !== o.todos.length) bad.push('待办');
    if (Array.isArray(o.focus) && (DB.focus || []).length !== o.focus.length) bad.push('专注');
    if (Array.isArray(o.dues) && (DB.dues || []).length !== o.dues.length) bad.push('倒数日');
    const s = '已恢复：课程 ' + (DB.courses || []).length + ' 门 · 待办 ' + (DB.todos || []).length
      + ' 条 · 专注 ' + (DB.focus || []).length + ' 轮'
      + (rows.length ? ' · 聊天并入 ' + rows.length + ' 条' : '')
      + (bad.length ? '（核对不上：' + bad.join('/') + '）' : '');
    const msg = $('wkMsg');
    if (msg) msg.textContent = s;
    showBubble(bad.length ? '恢复完成，但 ' + bad.join('/') + ' 数量对不上' : '恢复好了，课表待办都回来了', 2600);
    if (rows.length) renderChatHist();
    return { ok: true, msg: s, chatRows: rows.length, mismatch: bad };
  }
  let restorePending = null;
  function bindWeekly() {
    const prev = $('wkPrev'), next = $('wkNext'), exp = $('wkExport'), bak = $('wkBackup');
    if (prev) prev.addEventListener('click', () => {
      wkOffset = Math.min(52, wkOffset + 1);
      renderWeekly();
    });
    if (next) next.addEventListener('click', () => {
      wkOffset = Math.max(0, wkOffset - 1);
      renderWeekly();
    });
    const modeBtns = { wkModeWeek: 'week', wkModeMonth: 'month', wkModeTerm: 'term' };
    Object.keys(modeBtns).forEach(id => {
      const b = $(id);
      if (!b) return;
      b.addEventListener('click', () => {
        wkMode = modeBtns[id];
        Object.keys(modeBtns).forEach(k => { const el = $(k); if (el) el.classList.toggle('on', k === id); });
        renderWeekly();
      });
    });
    if (exp) exp.addEventListener('click', exportWeekly);
    const all = $('wkExportAll');
    if (all) all.addEventListener('click', () => { exportAllData(); });
    const diag = $('wkDiagnostics');
    if (diag) diag.addEventListener('click', () => { exportDiagnostics(); });
    if (bak) bak.addEventListener('click', backupData);
    const res = $('wkRestore'), file = $('wkRestoreFile'), msg = $('wkMsg');
    if (res && file) {
      res.addEventListener('click', () => {
        if (restorePending) {
          const r = applyBackup(restorePending);
          restorePending = null;
          res.textContent = '从备份恢复';
          if (!r.ok && msg) msg.textContent = r.err;
          return;
        }
        file.value = '';
        file.click();
      });
      file.addEventListener('change', () => {
        const f = file.files && file.files[0];
        if (!f) return;
        const reader = new FileReader();
        reader.onload = () => {
          try {
            const o = JSON.parse(String(reader.result || ''));
            const has = ['courses', 'todos', 'focus', 'dues', 'ckTasks'].some(k => Array.isArray(o[k]));
            const rows = (o.chat && Array.isArray(o.chat.rows)) ? o.chat.rows : [];
            if (!has && !rows.length) { if (msg) msg.textContent = '这个文件里没有课表/待办/专注记录'; return; }
            restorePending = o;
            res.textContent = '确认恢复（会覆盖）';
            if (msg) msg.textContent = backupPreview(o)
              + '。再点一次「确认恢复」才会写入：课表/待办/专注会覆盖，聊天只并入不删除，当前数据先存一份撤销点。';
          } catch (e) { if (msg) msg.textContent = '读不懂这个 JSON：' + String(e.message || e).slice(0, 60); }
        };
        reader.readAsText(f, 'utf-8');
      });
    }
  }
  window.__wkOffset = function (n) {
    if (typeof n === 'number') { wkOffset = Math.max(0, n); renderWeekly(); }
    return wkOffset;
  };
  window.__weekMd = function (off) { return weekMarkdown(typeof off === 'number' ? off : wkOffset); };
  window.__backupText = backupText;
  window.__backupPreview = backupPreview;      // v146：恢复前先摊开要导入什么
  window.__backupStats = backupStats;
  window.__restoreBackup = function (json) {
    let o = json;
    if (typeof json === 'string') { try { o = JSON.parse(json); } catch (e) { return { ok: false, err: 'JSON 坏了' }; } }
    return applyBackup(o);
  };
  window.__backupNow = backupData;
  window.__weeklyState = function () {
    return { off: wkOffset, head: ($('wkHead') || {}).textContent || '',
             nums: ($('wkNums') || {}).textContent || '',
             listN: ($('wkList') || {}).querySelectorAll ? $('wkList').querySelectorAll('.wkrow').length : 0,
             msg: ($('wkMsg') || {}).textContent || '' };
  };

  /* ================= 天气 =================
     wttr.in 的 lang_zh 对一些码（比如 149 烟霾）不翻译，直接返回英文，
     所以中文名和图标都自己维护，接口只当数据源。 */


  let wxCache = null, wxAt = 0;

  function wxIcon(code) {
    for (const b of WX_MAP) if (b.c.indexOf(code) >= 0) return b.icon;
    return '·';
  }
  /* 优先用自己的中文名；没收录的码才退回接口描述 */
  function wxLabel(code, desc) {
    return WX_NAME[code] || String(desc || '').trim() || '天气';
  }
  function paintWx(w) {
    const box = $('wxBox'), ic = $('wxIcon'), tx = $('wxText');
    if (!box || !w) return;
    if (ic) ic.textContent = wxIcon(w.code);
    if (tx) {
      const bits = [wxLabel(w.code, w.desc)];
      if (w.temp !== null && w.temp !== undefined && w.temp !== '') bits.push(w.temp + '°');
      if (w.city) bits.push(w.city);
      tx.textContent = bits.join(' ');
    }
    box.hidden = false;
  }
  /* 天气走原生 urllib（见 main.py Api.weather），前端 fetch 会被 CORS 拦 */
  function loadWeather(force) {
    const box = $('wxBox');
    if (!box) return;
    if (!restCfg().weather) { box.hidden = true; return; }
    if (!force && wxCache && Date.now() - wxAt < 30 * 60000) { paintWx(wxCache); return; }
    const a = api();
    if (!a || typeof a.weather !== 'function') { box.hidden = true; return; }
    try {
      Promise.resolve(a.weather()).then(w => {
        if (!w || w.temp === null || w.temp === undefined) { box.hidden = true; return; }
        wxCache = w; wxAt = Date.now();
        paintWx(w);
      }).catch(() => { box.hidden = true; });
    } catch (e) { box.hidden = true; }
  }

  /* ================= 休息提醒 / 开关 ================= */
  function restCfg() {
    DB.rest = DB.rest || {};
    const r = DB.rest;
    if (r.sit === undefined) r.sit = true;
    if (r.night === undefined) r.night = true;
    if (r.weather === undefined) r.weather = true;
    if (r.idle === undefined) r.idle = true;
    return r;
  }
  /* v142：陪伴档位。安静=少说话少动作；普通=按原来的节奏；主动=免打扰时段外更爱搭话。
     免打扰时段对三者都生效，只有直接回应（结果/用户主动问）不受影响。 */
  function companionCfg() {
    DB.companion = DB.companion || {};
    const c = DB.companion;
    if (['quiet', 'normal', 'active'].indexOf(c.mode) < 0) c.mode = 'normal';
    if (!/^\d{2}:\d{2}$/.test(c.qStart || '')) c.qStart = '23:00';
    if (!/^\d{2}:\d{2}$/.test(c.qEnd || '')) c.qEnd = '07:00';
    return c;
  }
  function inQuietHours() {
    const c = companionCfg();
    const now = new Date();
    const n = now.getHours() * 60 + now.getMinutes();
    const a = hm2min(c.qStart), b = hm2min(c.qEnd);
    if (a === b) return false;
    return a < b ? (n >= a && n < b) : (n >= a || n < b);
  }
  function companionAllow(kind) {
    if (kind === 'result' || kind === 'direct') return true;
    if (inQuietHours()) return false;
    if (companionCfg().mode === 'quiet') return false;
    return true;
  }
  function companionSay(kind, text, ms) {
    if (!companionAllow(kind)) return false;
    showBubble(text, ms);
    return true;
  }

  // v221 P1：建议/关心/非紧急摘要共用一个节奏状态机。事务提醒和危机话术不经过这里的拒绝。
  function rhythmContext(extra) {
    const x = extra || {};
    const cfg = companionCfg();
    let presence = 'atDesk';
    try { presence = (currentPresence() || {}).state || 'unknown'; } catch (e) {}
    let mutedUntil = 0;
    try { mutedUntil = Number(careDay().mutedUntil) || 0; } catch (e) {}
    return Object.assign({
      now: Date.now(),
      frequency: cfg.mode || 'normal',
      focusing: isFocusing(),
      presence,
      fullscreen: false,
      // v275：打游戏/看片时也可以自然陪着说句话，不再因为前台应用一刀切闭嘴
      game: false,
      video: false,
      dnd: inQuietHours(),
      mutedUntil
    }, x);
  }

  function rhythmGate(event, extra) {
    const P = window.WP_PURE;
    if (!P || typeof P.rhythmDecision !== 'function') return { allow: true, channel: 'bubble', reason: 'no-rhythm-module' };
    DB.rhythm = P.rhythmState(DB.rhythm);
    try {
      const c = careDay();
      DB.rhythm.mutedUntil = Math.max(Number(DB.rhythm.mutedUntil) || 0, Number(c.mutedUntil) || 0);
      DB.rhythm.lastUserReplyAt = Math.max(Number(DB.rhythm.lastUserReplyAt) || 0, Number(c.lastUserChatAt) || 0);
    } catch (e) {}
    const decision = P.rhythmDecision(event || { kind: 'proactive' }, DB.rhythm, rhythmContext(extra));
    if (!decision.allow && decision.reason !== 'outside-active-hours') {
      console.info('[rhythm] blocked', (event || {}).kind, decision.reason);
    }
    return decision;
  }

  function rhythmMarkSent(event, extra) {
    const P = window.WP_PURE;
    if (!P || typeof P.rhythmAfterSent !== 'function') return DB.rhythm;
    DB.rhythm = P.rhythmAfterSent(DB.rhythm, event || { kind: 'proactive' }, rhythmContext(extra));
    try { saveDB(); } catch (e) {}
    return DB.rhythm;
  }

  function rhythmUserReplied() {
    const P = window.WP_PURE;
    if (!P || typeof P.rhythmUserMessage !== 'function') return DB.rhythm;
    DB.rhythm = P.rhythmUserMessage(DB.rhythm, Date.now());
    return DB.rhythm;
  }

  function syncCompanionUI() {
    const c = companionCfg();
    document.querySelectorAll('[data-cm]').forEach(b => b.classList.toggle('on', b.dataset.cm === c.mode));
    if ($('compQS')) $('compQS').value = c.qStart;
    if ($('compQE')) $('compQE').value = c.qEnd;
    if ($('compSysNotify')) $('compSysNotify').checked = !!notifyCfg().sysNotify;
    if ($('greetMorning')) $('greetMorning').checked = greetCfg().morning !== false;
    if ($('greetNight')) $('greetNight').checked = greetCfg().night !== false;
    if ($('uiDark')) $('uiDark').checked = DB.uiTheme === 'dark';
    if ($('jwglCardToggle')) $('jwglCardToggle').checked = chatCfg().jwglCard !== false;
    if ($('compHint')) {
      const m = { quiet: '安静：不主动搭话，专注时也不打扰', normal: '普通：自然陪着，会不时主动搭话、关心你', active: '主动：更自由地找你说话，陪伴感更强' };
      $('compHint').textContent = m[c.mode] + ' · 免打扰 ' + c.qStart + '–' + c.qEnd;
    }
  }
  function bindCompanion() {
    document.querySelectorAll('[data-cm]').forEach(b => {
      if (b.dataset.cmBound) return;
      b.dataset.cmBound = '1';
      b.addEventListener('click', () => {
        companionCfg().mode = b.dataset.cm;
        saveDB(); syncCompanionUI();
      });
    });
    ['compQS', 'compQE'].forEach(id => {
      const el = $(id);
      if (!el || el.dataset.cmBound) return;
      el.dataset.cmBound = '1';
      el.addEventListener('change', () => {
        const v = String(el.value || '');
        if (!/^\d{2}:\d{2}$/.test(v)) return;
        companionCfg()[id === 'compQS' ? 'qStart' : 'qEnd'] = v;
        saveDB(); syncCompanionUI();
      });
    });
    const sn = $('compSysNotify');
    if (sn && !sn.dataset.cmBound) {
      sn.dataset.cmBound = '1';
      sn.addEventListener('change', () => { __setSysNotify(sn.checked); });
    }
    const gm = $('greetMorning');
    if (gm && !gm.dataset.cmBound) {
      gm.dataset.cmBound = '1';
      gm.addEventListener('change', () => { greetCfg().morning = gm.checked; saveDB(); });
    }
    const gn = $('greetNight');
    if (gn && !gn.dataset.cmBound) {
      gn.dataset.cmBound = '1';
      gn.addEventListener('change', () => { greetCfg().night = gn.checked; saveDB(); });
    }
    const ud = $('uiDark');
    if (ud && !ud.dataset.cmBound) {
      ud.dataset.cmBound = '1';
      ud.addEventListener('change', () => {
        DB.uiTheme = ud.checked ? 'dark' : 'light';
        applyUiTheme();
        saveDB();
      });
    }
    const jw = $('jwglCardToggle');
    if (jw && !jw.dataset.cmBound) {
      jw.dataset.cmBound = '1';
      jw.addEventListener('change', () => { chatCfg().jwglCard = jw.checked; saveDB(); chatRender(); });
    }
    syncCompanionUI();
  }
  window.__companion = function (mode, qs, qe) {
    const c = companionCfg();
    if (mode) c.mode = mode;
    if (qs) c.qStart = qs;
    if (qe) c.qEnd = qe;
    saveDB(); syncCompanionUI();
    return { mode: c.mode, qStart: c.qStart, qEnd: c.qEnd, quietNow: inQuietHours() };
  };
  window.__companionState = function () {
    const c = companionCfg();
    return { mode: c.mode, qStart: c.qStart, qEnd: c.qEnd, quietNow: inQuietHours(),
             allowIdle: companionAllow('idle'), allowCare: companionAllow('care'),
             allowResult: companionAllow('result') };
  };
  /* 专注中（且不是休息段）→ 待机表演和自言自语都停 */
  function isFocusing() { return !!(fx && fx.running && fx.mode === 'work'); }

  let restLastActive = Date.now();    // 最后一次真人操作
  let sitMark = Date.now();           // 上一次「起身」时间
  let sitWarned = false;
  let nightWarnedHour = -1;

  function markActive() { restLastActive = Date.now(); }

  /* 每 60 秒扫一次：久坐 50 分钟提醒、23 点后每小时催睡 */
  function checkRest() {
    const cfg = restCfg();
    const now = Date.now();
    if (cfg.sit) {
      if (now - restLastActive < 5 * 60000) {
        if (!sitWarned && now - sitMark >= 50 * 60000) {
          sitWarned = true;
          // v149：同一段久坐只劝一次，重启后也不重复（按 50 分钟一格记账）
          if (companionAllow('care') && sayOnce('sit:' + Math.floor(now / (50 * 60000)))) {
            petReact('alert');
            showBubble('坐了快一小时了，起来走两步吧', 4200);
            notify('该起来走走了', '已经连续坐了 50 分钟');
          }
        }
      } else if (now - restLastActive >= 15 * 60000) {
        sitMark = now; sitWarned = false;      // 人不在，重新计时
      }
    } else {
      sitMark = now; sitWarned = false;
    }
    if (cfg.night) {
      const h = new Date().getHours();
      if ((h >= 23 || h < 6) && nightWarnedHour !== h) {
        nightWarnedHour = h;
        // v149：同一个钟点只劝一次，重启后不再重复念叨
        if (companionAllow('care') && sayOnce('night:' + todayKey() + ':' + h)) {
          setExp('闭眼口水', 3000);
          showBubble(pick(['这么晚了…早点睡吧', '明天再弄也来得及', '熬夜会变笨的哦']), 3600);
          notify('该睡了', '已经 ' + h + ' 点了');
        }
      }
    }
  }

  function syncRestSwitches() {
    const cfg = restCfg();
    if ($('swSit')) $('swSit').checked = !!cfg.sit;
    if ($('swNight')) $('swNight').checked = !!cfg.night;
    if ($('swWeather')) $('swWeather').checked = !!cfg.weather;
    if ($('swIdle')) $('swIdle').checked = !!cfg.idle;
    const el = $('moreRestS');
    if (el) el.textContent = (cfg.sit || cfg.night) ? '开' : '关';
  }

  /* ================= 随手记 ================= */
  function getNotes() { DB.notes = DB.notes || []; return DB.notes; }
  function noteTime(at) {
    const s = String(at || '');
    return s.length >= 16 ? s.slice(5, 10).replace('-', '/') + ' ' + s.slice(11, 16) : '';
  }
  function renderNotes() {
    const box = $('noteList');
    if (!box) return;
    const all = getNotes();
    const cnt = $('noteCount');
    if (cnt) cnt.textContent = all.length ? all.length + ' 条' : '还没写过';
    const arr = all.slice().reverse().slice(0, 30);
    if (!arr.length) { box.innerHTML = '<div class="hint">纸上还空着，上面写一条</div>'; return; }
    box.innerHTML = arr.map(n =>
      '<div class="note"><span>' + esc(n.t) + '</span><em>' + noteTime(n.at) + '</em></div>').join('');
  }
  function localAt() {                     /* 本地时间串，避免 toISOString 的 8 小时时差 */
    const d = new Date(), p = n => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate())
      + 'T' + p(d.getHours()) + ':' + p(d.getMinutes());
  }
  function addNote(text) {
    const t = String(text || '').trim();
    if (!t) return false;
    getNotes().push({ t: t.slice(0, 140), at: localAt() });
    if (getNotes().length > 200) DB.notes = DB.notes.slice(-200);
    saveDB();
    renderNotes();
    showBubble('记下啦：' + t.slice(0, 12), 1600);
    bumpAffinity(1, 'note');
    return true;
  }
  /* 托盘菜单「随手记」调这里：直接跳到随手记页并聚焦输入框 */
  window.__quickNote = function () {
    const tab = document.querySelector('.tab[data-tab="more"]');
    if (tab) tab.click();
    subShow('note');
    return true;
  };

  /* ================= 更多：子页切换 ================= */
  /* 抽屉头那张便签：优先「下一节课」，没课就退到「最近倒数日」。
     点便签按当前内容跳对应子页（dataset.sub 动态改，复用 moreMenu 的点击代理）。 */
  function drawerInfo() {
    const all = getCourses().filter(c => courseActive(c, currentWeek()));
    const today = courseTodayIndex();
    const nowMin = new Date().getHours() * 60 + new Date().getMinutes();
    const todays = all.filter(c => c.day === today).sort((a, b) => hm2min(a.start) - hm2min(b.start));
    const cur = todays.find(c => nowMin >= hm2min(c.start) && nowMin < hm2min(c.start) + 100);
    if (cur) return { tag: '正在上', main: cur.name, sub: cur.start + (cur.place ? ' · ' + cur.place : ''), to: 'course' };
    const next = todays.find(c => hm2min(c.start) > nowMin);
    if (next) return { tag: '下一节', main: next.name, sub: next.start + (next.place ? ' · ' + next.place : ''), to: 'course' };
    const WD2 = ['一', '二', '三', '四', '五', '六', '日'];
    for (let k = 1; k <= 7; k++) {
      const d = ((today - 1 + k) % 7) + 1;
      const cs = all.filter(c => c.day === d).sort((a, b) => hm2min(a.start) - hm2min(b.start));
      if (cs.length) return {
        tag: k === 1 ? '明天' : '周' + WD2[d - 1],
        main: cs[0].name,
        sub: cs[0].start + (cs[0].place ? ' · ' + cs[0].place : ''),
        to: 'course'
      };
    }
    const dues = (DB.dues || []).filter(d => dayDiff(d.date) >= 0)
      .sort((a, b) => dayDiff(a.date) - dayDiff(b.date));
    if (dues.length) {
      const dd = dayDiff(dues[0].date);
      return { tag: '倒数日', main: dues[0].name, sub: dd === 0 ? '就是今天' : '还有 ' + dd + ' 天', to: 'due' };
    }
    return { tag: '便签', main: '安静的一天', sub: '没课，也没有倒数日', to: 'course' };
  }
  function renderDrawerNote() {
    const info = drawerInfo();
    const tag = $('drzNoteTag'), main = $('drzNoteMain'), sub = $('drzNoteSub'), note = $('drzNote');
    if (tag) tag.textContent = info.tag;
    if (main) main.textContent = info.main;
    if (sub) sub.textContent = info.sub;
    if (note) note.dataset.sub = info.to;
  }
  window.__drawerInfo = drawerInfo;

  function refreshMoreCounts() {
    const nd = $('moreDueN');
    if (nd) {
      const list = (DB.dues || []).filter(d => dayDiff(d.date) >= 0);
      nd.textContent = list.length ? list.length + ' 个' : '未设置';
    }
    renderCourseCount();
    syncRestSwitches();
    syncAutoSwitch();   // 菜单里那一行也要显示当前真实状态
    renderDrawerNote();
  }

  function subShow(name) {
    const body = $('moreBody'), menu = $('moreMenu');
    if (!body) return;
    const target = name ? body.querySelector('.sub[data-sub="' + name + '"]') : null;
    body.querySelectorAll('.sub').forEach(s => s.classList.toggle('on', !!target && s === target));
    body.hidden = !target;
    if (menu) menu.hidden = !!target;
    if (name === 'due') renderDue();
    if (name === 'course') {
      csPending = null;
      if ($('csImport')) $('csImport').hidden = true;
      showImportStep();
      closeCourseDetail(false);
      renderCourse();
    }
    if (name === 'weekly') renderWeekly();
    if (name === 'mind') renderMind();
    if (name === 'tasks') renderTasks();
    if (name === 'tool') renderApprovalPerms();
    if (name === 'files') fillFilesCfg();
    if (name === 'plugins') renderPlugins();
    if (name === 'rest') syncRestSwitches();
    if (name === 'startup') syncAutoSwitch();
    if (name === 'study') syncStudyPanel();
    if (name === 'update') refreshUpdate();
    if (name === 'note') {
      renderNotes();
      const inp = $('noteInput');
      if (inp) setTimeout(() => { try { inp.focus(); } catch (e) {} }, 60);
    }
    setTimeout(refreshHitRects, 40);
  }

  /* ================= 从教务导入课表 =================
     三种输入都交给原生 schedule_import.py 解析：
       - 正方 /kbcx/xskbcx_cxXsKb.html 的 JSON（kbList）
       - 智慧珞珈 getCurriculumData 的 JSON
       - DevTools 复制的整条 cURL（本地重放，账号信息不出机器）
       - .ics 文件全文
     前端只管把结果写进 DB.courses 并显示。 */
  function importMsg(text, isErr) {
    const el = $('csImportMsg');
    if (!el) return;
    el.textContent = text || '';
    el.classList.toggle('err', !!isErr);
    if (isErr) {                          /* 出错时把滚动体拉到原因那一行，别被页脚挡住 */
      const b = document.querySelector('.csm-body');
      if (b) b.scrollTop = b.scrollHeight;
    }
  }
  let csPending = null;   // 预览中的导入结果，确认前不落盘
  function closeImport() {
    if (csSaving) return;                 /* 保存中不关面板，免得看起来像已经完成 */
    whuSeq++;                             /* 关掉之后，迟到的解析结果不许再弹预览 */
    const el = $('csImport');
    if (el) el.hidden = true;
    csPending = null;
    setConfirmBusy(false);
    csrState('');
    setTimeout(refreshHitRects, 40);
  }
  function showImportStep() {
    const m = $('csManual'), r = $('csReview');
    if (m) m.hidden = false;
    if (r) r.hidden = true;
  }
  /* 第一步：只解析、不动数据，把结果摆到预览里 */
  function previewImport() {
    const raw = ($('csRaw') || {}).value || '';
    if (!String(raw).trim()) { importMsg('先粘贴内容', true); return; }
    const a = api();
    if (!a || typeof a.import_schedule !== 'function') {
      importMsg('这个版本没带导入接口', true);
      return;
    }
    importMsg('解析中…');
    const btn = $('csDoImport');
    if (btn) btn.disabled = true;
    const done = () => { if (btn) btn.disabled = false; };
    const week1 = ($('csWeek1') || {}).value || '';
    try {
      Promise.resolve(a.import_schedule(raw)).then(r => {
        if (!r || !r.ok) {
          importMsg('没能导入：' + ((r && r.err) || '未知原因'), true);
          return;
        }
        const rows = (r.courses || []).map(c => Object.assign({}, c, { id: uid() }));
        if (!rows.length) { importMsg('没识别到课程，原课表没动', true); return; }
        showPreview(rows, r.report || {}, week1);
      }).catch(e => {
        importMsg('解析出错，原课表没动：' + ((e && e.message) || e), true);
      }).then(done);
    } catch (e) {
      importMsg('解析出错，原课表没动：' + ((e && e.message) || e), true);
      done();
    }
  }
  function weeksKey(c) {
    if (c && c.onlyDate) return '@' + c.onlyDate;   // 单次事件按日期区分，别和同名课撞上
    if (!c.weeks || !c.weeks.length) return '*';
    return String(c.weeks.join(','));
  }
  /* 把武大导入的行并进现有课表：
     手动加的课永远保留（from 不是 'whu' 就算手动，v95 以前的旧数据也算）；
     武大课按「课名 + 星期 + 周段」对齐：对齐上=更新，没对齐=新增，旧课没人认领=取消。
     同一份结果导第二次 → 新增/变更/取消都是 0，不会多出一门。 */
  function mergeWHU(rows) {
    const old = getCourses();
    const manual = old.filter(c => c.from !== 'whu');
    const manualNames = {};
    manual.forEach(c => { manualNames[c.name] = 1; });
    const oldWhu = old.filter(c => c.from === 'whu');
    const used = [];
    const notes = [];
    const final = [];
    let added = 0, changed = 0;
    rows.forEach(r => {
      if (manualNames[r.name]) {
        notes.push({ name: r.name, why: '你手动加过同名课，保留手动那条' });
        return;
      }
      const k = weeksKey(r);
      let hit = -1;
      for (let i = 0; i < oldWhu.length; i++) {
        if (used[i]) continue;
        const o = oldWhu[i];
        if (o.name === r.name && o.day === r.day && weeksKey(o) === k) { hit = i; break; }
      }
      if (hit >= 0) {
        used[hit] = 1;
        const o = oldWhu[hit];
        const isDiff = (o.start !== r.start) || ((o.end || '') !== (r.end || '')) ||
          ((o.place || '') !== (r.place || '')) || ((!!o.tba) !== (!!r.tba));
        if (isDiff) {
          changed++;
          notes.push({ name: r.name + ' ' + WD_NAMES[r.day - 1], why: '时间/地点变了，按新表更新' });
        }
        final.push(Object.assign({}, r, { id: o.id, from: 'whu' }));
      } else {
        added++;
        final.push(Object.assign({}, r, { id: uid(), from: 'whu' }));
      }
    });
    let removed = 0;
    oldWhu.forEach((o, i) => { if (!used[i]) removed++; });
    /* 页面重复渲染同一行时再兜一层，绝不落两份一模一样的课 */
    const seen = {}, dedup = [];
    final.forEach(c => {
      const k2 = [c.name, c.day, weeksKey(c), c.start, c.end, c.place || ''].join('|');
      if (seen[k2]) return;
      seen[k2] = 1;
      dedup.push(c);
    });
    const next = manual.concat(dedup)
      .sort((a, b) => (a.day - b.day) || (csStartMin(a) - csStartMin(b)));
    return { courses: next, added, changed, removed, notes, manualN: manual.length };
  }

  /* ---- 从武大教务列表页过来的一份课表（浏览器按钮 → 本机 → 这里） ---- */
  let whuSeq = 0;                 /* 每来一份就+1：取消后迟到的解析结果不许再把预览顶回来 */
  function whuOpenPanel() {
    const panel = $('csImport');
    if (!panel) return;
    /* 面板挂在「更多 → 课程」里：用户可能在聊天页，也可能停在更多首页，
       两种情况都要把「课程」这一页顶到最前面，否则预览看不见。 */
    const coursePane = document.querySelector('#moreBody .sub[data-sub="course"]');
    if (!coursePane || !coursePane.classList.contains('on')) {
      const tab = document.querySelector('.tab[data-tab=more]');
      if (tab) tab.click();
      const item = document.querySelector('#moreMenu [data-sub=course]');
      if (item) item.click();
    }
    panel.hidden = false;
    csPending = null;
    showImportStep();
    if ($('csWeek1')) $('csWeek1').value = DB.week1 || '';
    if ($('csRaw')) $('csRaw').value = '';
    setTimeout(refreshHitRects, 40);
  }
  function whuImport(payload) {
    if (!payload || !payload.items || !payload.items.length) {
      whuOpenPanel();
      importMsg('这一页没读到课程：先在官网点「查询」，等课表显示出来再点导入。', true);
      return;
    }
    const a = api();
    if (!a || typeof a.whu_parse !== 'function') {
      whuOpenPanel();
      importMsg('这个版本没带武大导入接口', true);
      return;
    }
    whuOpenPanel();
    const seq = ++whuSeq;
    const term = (payload.term && payload.term.label) || '';
    importMsg(term ? '收到武大课表（' + term + '），核对中…' : '收到武大课表，核对中…');
    const btn = $('csDoImport');
    if (btn) btn.disabled = true;
    Promise.resolve(a.whu_parse(payload)).then(r => {
      if (seq !== whuSeq) return null;          /* 这中间用户取消了，别顶回来 */
      if (!r || !r.ok) {
        importMsg('没能导入：' + ((r && r.err) || '未知原因') +
          '。回官方页看一眼课表是否已经显示，再点一次。', true);
        return null;
      }
      importMsg('');
      const view = showPreview(r.courses || [], r.report || {}, DB.week1 || '', { kind: 'whu', term });
      /* 不管预览是从哪个入口进来的，登录面板上都留一句结果 */
      if (term || (payload.items && payload.items.length)) {
        jwglTip('读到 ' + (payload.items || []).length + ' 行' + (term ? '（' + term + '）' : '') + '，下面是预览', 'ok');
      }
      return view;
    }).catch(e => {
      importMsg('解析出错，原课表没动：' + ((e && e.message) || e), true);
    }).then(() => { if (btn) btn.disabled = false; });
  }
  function whuTake() {
    const a = api();
    if (!a || typeof a.whu_take !== 'function') return;
    try {
      Promise.resolve(a.whu_take()).then(p => {
        if (p && p.items && p.items.length) whuImport(p);
      }).catch(() => {});
    } catch (e) { /* ignore */ }
  }
  window.__whuIncoming = whuTake;
  window.__whuImportPayload = payload => whuImport(payload);   /* 自测/调试入口 */
  /* 文件备用入口：浏览器没连上桌宠时下下来的 JSON，或老办法的 ICS */
  function loadScheduleFile(file) {
    if (!file) return;
    const fr = new FileReader();
    fr.onload = () => {
      const txt = String(fr.result || '');
      let obj = null;
      try { obj = JSON.parse(txt); } catch (e) { obj = null; }
      if (obj && obj.items) { whuImport(obj); return; }
      whuOpenPanel();
      if ($('csRaw')) $('csRaw').value = txt;
      importMsg('读到了文件，点「解析并预览」');
    };
    fr.onerror = () => { importMsg('文件读不出来', true); };
    fr.readAsText(file, 'utf-8');
  }

  function showPreview(rows, rep, week1, meta) {
    meta = meta || { kind: 'legacy' };
    const kind = meta.kind || 'legacy';
    const srcEl = $('csrSrc'), diffEl = $('csrDiff');
    let merge = null;
    if (kind === 'whu') {
      merge = mergeWHU(rows);
      csPending = { courses: merge.courses, raw: rows.map(c => Object.assign({}, c)), week1, kind: 'whu', stats: merge, term: meta.term || '' };
    } else {
      csPending = { courses: rows, week1, kind: 'legacy' };
    }
    csrState('');
    setWeek1(week1 || DB.week1 || '');
    syncWeekInputs('csWeek1');
    if (srcEl) {
      if (kind === 'whu') {
        srcEl.hidden = false;
        srcEl.innerHTML = '<b>武大课表</b>' + (meta.term ? ' · ' + esc(meta.term) : '');
        srcEl.title = '数据只在本机转交，登录态和学号没有离开浏览器';
      } else { srcEl.hidden = true; srcEl.textContent = ''; }
    }
    if ($('csrCur')) $('csrCur').textContent = getCourses().length;
    if ($('csrNew')) $('csrNew').textContent = kind === 'whu' ? merge.courses.length : rows.length;
    if (diffEl) {
      if (kind === 'whu') {
        diffEl.hidden = false;
        const s = merge;
        diffEl.innerHTML =
          '<i class="k-add" title="这次新加进课表的">新增 ' + s.added + '</i>' +
          '<i class="k-chg" title="时间或地点变了的">变更 ' + s.changed + '</i>' +
          '<i class="k-del" title="新表里没有、会从课表撤掉的">取消 ' + s.removed + '</i>';
      } else { diffEl.hidden = true; diffEl.textContent = ''; }
    }
    const nxEl = $('csrNext');
    if (nxEl) {
      /* 导入完最想知道的就是「下一门在哪」，预览里先给一行。
         手动课会保留，算下一节要连它们一起算，别只看这次送来的几门。 */
      const nxPool = kind === 'whu'
        ? merge.courses.concat(getCourses().filter(c => c.from !== 'whu'))
        : [];
      const txt = kind === 'whu' ? nextCourseText(nxPool) : '';
      nxEl.hidden = !txt;
      nxEl.innerHTML = txt
        ? '<b>下一节</b><em>' + esc(txt) + '</em>' +
          (!DB.week1 ? '<span class="csr-next-hint">（按第 1 周）</span>' : '')
        : '';
    }
    const sm = $('csrSamples');
    if (sm) {
      /* 以前只列 2 门，看不清到底导进了什么；现在窗口够大，列 8 门让人能核 */
      const cap = 8;
      const more = rows.length > cap ? '<div class="csr-more">还有 ' + (rows.length - cap) + ' 门没列出</div>' : '';
      sm.innerHTML = rows.slice(0, cap).map(c =>
        '<div class="csr-s"><b>' + (WD_NAMES[c.day - 1] || '未排星期') + ' ' +
        esc(c.tba || !c.start ? '待定' : (c.start)) + '</b><span>' +
        esc(c.name) + (c.place ? '<i> · ' + esc(c.place) + '</i>' : '') + '</span></div>').join('') + more;
    }
    /* 待核对：调课、未排地点、缺节次、和手动课同名…… */
    const pend = [].concat((rep && rep.pending) || []);
    if (kind === 'whu' && !DB.week1) {
      pend.push({ why: '还没设第 1 周周一，周次筛选暂不生效' });
    }
    if (kind === 'whu') pend.push.apply(pend, merge.notes);
    const adj = ((rep && rep.adjusted) || []).slice(0, 4).map(a => a.name);
    const pendEl = $('csrPending');
    if (pendEl) {
      const groups = {};
      pend.forEach(p => { if (p && p.why) groups[p.why] = (groups[p.why] || 0) + 1; });
      const parts = Object.keys(groups).map(k => esc(k) + (groups[k] > 1 ? ' ' + groups[k] + ' 条' : ''));
      if (adj.length) parts.unshift('调课 ' + adj.map(esc).join('、'));
      pendEl.hidden = !parts.length;
      pendEl.innerHTML = parts.length ? '<b>待核对：</b>' + parts.join(' · ') : '';
    }
    /* 待安排：没有固定时间的「其它课程」——导入但不提醒 */
    const tbaEl = $('csrTba');
    if (tbaEl) {
      const tba = rows.filter(c => c.tba || !c.start);
      tbaEl.hidden = !tba.length;
      tbaEl.innerHTML = tba.length
        ? '<b>待安排 ' + tba.length + ' 门：</b>' + tba.slice(0, 4).map(c => esc(c.name)).join('、') +
          '（先不提醒，补上时间就好）'
        : '';
    }
    const sk = (rep && rep.skipped) || [];
    const bad = $('csrBad');
    if (bad) {
      bad.hidden = !sk.length;
      if (sk.length) {
        const g = {};
        sk.forEach(s => { g[s.why] = (g[s.why] || 0) + 1; });
        bad.innerHTML = '<b>' + sk.length + ' 条没认出来：</b>' +
          Object.keys(g).map(k => esc(k) + ' ' + g[k] + ' 条').join(' · ');
      }
    }
    const note = $('csrNote');
    if (note) {
      const w = (week1 && week1 !== (DB.week1 || '')) ? '第 1 周改为 ' + week1 + '。' : '';
      if (kind === 'whu') {
        const zero = !merge.added && !merge.changed && !merge.removed;
        /* 学期对不对，是导入最容易错的一步，单独说一句 */
        const prev = DB.whuTerm || '';
        const t = meta.term || '';
        let tw = '';
        if (!t) {
          tw = '没读到学期：回窗口确认学年/学期选对了，再点「重新读取」。';
        } else if (prev && prev !== t) {
          tw = '这次是「' + t + '」，上次存的是「' + prev + '」——确认没选错学期再保存。';
        }
        note.textContent = w + tw + (zero
          ? '和现有课表一致，不用再存一次。'
          : '只换武大导入的课，手动 ' + merge.manualN + ' 门保留；可撤销。');
      } else {
        note.textContent = w + '整学期替换，现有课程全换掉，可撤销。';
      }
    }
    const cf = $('csConfirmReplace');
    if (cf) {
      const zero = kind === 'whu' && !merge.added && !merge.changed && !merge.removed;
      cf.disabled = zero;
      cf.textContent = kind === 'whu' ? (zero ? '没有变化' : '保存到课表') : '替换整学期';
    }
    if ($('csManual')) $('csManual').hidden = true;
    if ($('csReview')) $('csReview').hidden = false;
    setTimeout(() => {
      const b = $('csConfirmReplace');
      if (b && !b.disabled) b.focus();
    }, 30);
    return merge;
  }
  /* 预览纸片上的保存状态：保存中 / 已保存 / 可重试失败 */
  function csrState(text, kind) {
    const el = $('csrState');
    if (!el) return;
    el.hidden = !text;
    el.textContent = text || '';
    el.className = 'csr-state' + (kind ? ' ' + kind : '');
  }
  function setConfirmBusy(busy) {
    const b = $('csConfirmReplace'), c = $('csCancelReplace');
    const kind = (csPending && csPending.kind) || 'legacy';
    if (b) {
      b.disabled = busy;
      b.textContent = busy ? '保存中…' : (kind === 'whu' ? '保存到课表' : '替换整学期');
    }
    if (c) c.disabled = busy;
  }
  /* 第三步：确认。先组出候选存档，等原生明确写入成功，再改内存与界面。 */
  function commitImport() {
    if (!csPending) { importMsg('先解析一遍再保存', true); return; }
    if (csSaving) return;                       /* 保存中不许重复确认，避免叠出多份备份 */
    const kind = csPending.kind || 'legacy';
    const oldCourses = getCourses().map(c => Object.assign({}, c));
    const oldWeek = DB.week1 || '';
    const nextCourses = kind === 'whu'
      ? csPending.courses.map(c => Object.assign({}, c, { id: c.id || uid() }))
      : csPending.courses.map(c => Object.assign({}, c, { id: uid() }));
    /* 预览之后还能改周次：以输入框里的最新值为准 */
    const typedWeek = (($('csWeek1') || {}).value || '').trim();
    const nextWeek = typedWeek || csPending.week1 || DB.week1 || '';
    const nextUndo = { courses: oldCourses, week1: oldWeek, at: new Date().toISOString() };
    const nextDB = Object.assign({}, DB, { courses: nextCourses, week1: nextWeek, csUndo: nextUndo,
      whuTerm: (kind === 'whu' && csPending.term) ? csPending.term : (DB.whuTerm || '') });
    csSaving = true;
    setConfirmBusy(true);
    csrState('保存中… 写完就换', 'save');
    saveTextConfirmed(dbText(nextDB)).then(res => {
      csSaving = false;
      if (!res.ok) {
        /* 原课表、既有撤销记录、预览都留着；不落半份备份，只把原因摊开 */
        setConfirmBusy(false);
        csrState('保存失败，可重试：' + res.err, 'err');
        return;
      }
      DB.courses = nextCourses;
      DB.week1 = nextWeek;
      DB.csUndo = nextUndo;
      if (nextDB.whuTerm) DB.whuTerm = nextDB.whuTerm;
      DB.remind.lastImportAt = Date.now();
      DB.remind.dismissStreak = 0;
      DB.remind.dismissAt = 0;
      DB.remind.lastRemindAt = 0;
      jwglCardState = { state: 'idle' };
      jwglCardSig = '';
      window.__jwglState = jwglCardState;
      try { localStorage.setItem(KEY, dbText()); } catch (e) { /* ignore */ }
      const n = DB.courses.length;
      const st = csPending && csPending.stats;
      csPending = null;
      csrState('已保存', 'ok');
      renderCourse(); refreshMoreCounts(); renderWeekly(); renderUndo();
      /* 下一节可能就是明天：把那一行滚到眼前，别让人自己去翻 */
      setTimeout(() => {
        const r = document.querySelector('#csList .csrow.next');
        if (r && r.scrollIntoView) r.scrollIntoView({ block: 'center' });
      }, 80);
      setTimeout(() => { closeImport(); }, 460);
      if (kind === 'whu' && st) {
        const nt = nextCourseText(nextCourses);
        showBubble(nt
          ? '课表已导入 · 下一节 ' + nt
          : '课表已导入 · 共 ' + n + ' 门（新增 ' + st.added + ' 变更 ' + st.changed + '）', 4200);
      } else {
        showBubble('课表换成 ' + n + ' 门，可撤销', 2600);
      }
      bumpAffinity(3, 'import');
    });
  }
  /* 桌宠内置登录窗口：登录一次 → 自动查询 → 读表 → 交给同一套预览。
     进度由后端状态机给（打开/等登录/查询/读取/完成/失败），前端只负责说人话。 */
  let jwglTimer = null;
  let jwglT0 = 0;
  function jwglTip(text, kind) {
    const el = $('csLoginTip');
    if (!el) return;
    el.textContent = text || '';
    el.className = 'cslogin-tip' + (kind ? ' ' + kind : '');
  }
  function jwglBusy(on) {
    ['csLogin', 'csReload'].forEach(id => { const b = $(id); if (b) b.disabled = !!on; });
  }
  function stopJwglPoll() { if (jwglTimer) { clearInterval(jwglTimer); jwglTimer = null; } }
  function jwglPoll() {
    const a = api();
    if (!a || typeof a.jwgl_status !== 'function') { stopJwglPoll(); jwglTip('这个版本没带登录导入', 'err'); return; }
    Promise.resolve(a.jwgl_status()).then(st => {
      st = st || {};
      /* v199b 心跳兜底：窗口被关掉后状态会停在 login/opening，
         超过 30 秒 status.at 没变就转 error（纯函数判定）。 */
      const hb = (window.WP_PURE && window.WP_PURE.jwglHeartbeat)
        ? window.WP_PURE.jwglHeartbeat(st, Date.now()) : { alive: true };
      if (!hb.alive) { st.state = 'error'; st.msg = hb.msg; }
      const s = st.state || 'idle';
      if (s === 'done') {
        stopJwglPoll(); jwglBusy(false);
        jwglTip('读到 ' + (st.items || 0) + ' 行' + (st.term ? '（' + st.term + '）' : '') + '，下面是预览', 'ok');
        whuTake();
      } else if (s === 'error') {
        stopJwglPoll(); jwglBusy(false);
        jwglTip(st.msg || '没读出来，再试一次', 'err');
      } else if (s === 'idle') {
        /* 刚点下去的头两秒可能是「调用还没到后端」，别急着停 */
        if (Date.now() - jwglT0 < 2200) { jwglTip('正在打开登录窗口…'); return; }
        stopJwglPoll(); jwglBusy(false);
      } else {
        jwglBusy(true);
        const sec = Math.max(0, Math.round((Date.now() - jwglT0) / 1000));
        const mm = Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0');
        jwglTip((st.msg || '处理中…') + '（已等 ' + mm + '）' +
          (s === 'login' ? '，登完会自动继续' : ''));
      }
      window.__jwglState = st;
      const sig = JSON.stringify(st || {});
      if (sig !== jwglCardSig) { jwglCardSig = sig; jwglCardState = st || {}; chatRender(); }
    }).catch(() => { stopJwglPoll(); jwglBusy(false); });
  }
  function startJwglPoll() { stopJwglPoll(); jwglT0 = Date.now(); jwglTimer = setInterval(jwglPoll, 800); jwglPoll(); }
  /* v199b 单出口：面板与聊天卡片订阅同一个状态对象，同一时刻只一条 800ms 定时器。 */
  function pollJwgl() { startJwglPoll(); }

  /* ---- v199b 聊天内嵌导入卡：复用同一套后端 API 与现有预览/提交路径 ---- */
  let jwglCardState = {};
  let jwglCardSig = '';
  function jwglCardItem() {
    const c = chatCfg();
    if (c.jwglCard === false) return null;
    const view = (PURE.jwglCard ? PURE.jwglCard(jwglCardState) : null);
    if (!view) return null;
    const active = view.state && view.state !== 'idle';
    const empty = (getCourses() || []).length === 0;
    if (!active && !empty) return null;   // 已有课且空闲：不挂卡
    return { key: 'jwgl-card', kind: 'jwgl', jwgl: view };
  }
  function jwglCardOpen() {
    const a = api();
    if (!a || typeof a.jwgl_login_import !== 'function') { showBubble('这个版本没带登录导入', 2600); return; }
    pollJwgl();
    Promise.resolve(a.jwgl_login_import()).catch(() => showBubble('登录窗口没打开，可能是被安全软件拦了', 2600));
  }
  function jwglCardRetry() {
    const a = api();
    if (!a || typeof a.jwgl_refresh !== 'function') return;
    pollJwgl();
    Promise.resolve(a.jwgl_refresh()).catch(() => showBubble('重读失败', 2600));
  }
  function jwglCardMerge() { commitImport(); }
  function jwglCardReplace() {
    if (!csPending) return;
    const raw = csPending.raw || csPending.courses;
    csPending = Object.assign({}, csPending, { kind: 'legacy', courses: raw.map(c => Object.assign({}, c)) });
    commitImport();
  }
  function jwglCardCancel() {
    whuSeq++;
    csPending = null;
    stopJwglPoll();
    jwglCardState = { state: 'idle' };
    jwglCardSig = '';
    window.__jwglState = jwglCardState;
    if (typeof closeImport === 'function') closeImport();
    chatRender();
  }

  /* ---- v199a 课表空态主动提醒（判定在 pure.js，这里管台账/触发/弹泡） ---- */
  const remindBootAt = Date.now();
  function markInteract() {
    if (!DB.remind.interacted) { DB.remind.interacted = true; saveDB(); }
  }
  function checkCourseReminder() {
    const P = PURE.courseReminder;
    if (!P) return;
    const s = {
      bootAt: remindBootAt,
      interacted: DB.remind.interacted,
      lastRemindAt: DB.remind.lastRemindAt,
      dismissStreak: DB.remind.dismissStreak,
      dismissAt: DB.remind.dismissAt,
      lastImportAt: DB.remind.lastImportAt,
      courseCount: (getCourses() || []).length,
      termMatch: PURE.termMatch ? PURE.termMatch(DB.whuTerm, Date.now()) : (DB.whuTerm ? true : undefined)
    };
    const r = P(s, Date.now());
    if (r && r.should) {
      DB.remind.lastRemindAt = Date.now();
      saveDB();
      showBubble(r.msg || '要不要现在导一下课表？', 6000);
      chatRender();
    }
  }
  function startReminderWatch() {
    setInterval(checkCourseReminder, 60000);
    setTimeout(checkCourseReminder, 60000);
  }


  /* ---- 周次设置：第 1 周周一 与「本周第 N 周」互为换算，两个都能直接改 ----
     导入后提醒要按真实周次判断，这里让用户用「本周第几周」一句话对上。 */
  function weekOfDate(week1, when) {
    if (!week1) return null;
    const a = new Date(week1 + 'T00:00:00');
    if (isNaN(a.getTime())) return null;
    const b = new Date(when); b.setHours(0, 0, 0, 0);
    const n = Math.floor((b - a) / 86400000 / 7) + 1;
    return (n >= 1 && n <= 30) ? n : null;
  }
  function weekHint(text, warn) {
    ['csWeekHint', 'csrWeekHint'].forEach(id => {
      const el = $(id);
      if (!el) return;
      el.textContent = text || '';
      el.dataset.warn = warn ? '1' : '';
    });
  }
  /* 导入步骤和预览页各有一组周次输入框，两组保持同步 */
  function weekGroupOf(id) {
    return (id || '').indexOf('csr') === 0 ? ['csrWeek1', 'csrWeekNow'] : ['csWeek1', 'csWeekNow'];
  }
  function setWeek1(v) {
    if ($('csWeek1')) $('csWeek1').value = v || '';
    if ($('csrWeek1')) $('csrWeek1').value = v || '';
  }
  /* 日期 → 回填「本周第 N 周」并提示 */
  function syncWeekInputs(srcId) {
    const w1 = (srcId && ($(srcId) || {}).value) || ($('csWeek1') || {}).value || ($('csrWeek1') || {}).value || '';
    setWeek1(w1);
    const n = weekOfDate(w1, new Date());
    if ($('csWeekNow')) $('csWeekNow').value = n || '';
    if ($('csrWeekNow')) $('csrWeekNow').value = n || '';
    if (!w1) { weekHint('还没设第 1 周周一：课程会按「第 1 周」算，上课提醒可能提前'); return; }
    if (!n) { weekHint('这个日期算出来不在 1–30 周内，检查一下是不是填错了', true); return; }
    /* 有效就立刻落盘：预览里的「下一节」和周次筛选都要用它，别等点保存 */
    if (DB.week1 !== w1) { DB.week1 = w1; saveDB(); renderCourse(); }
    weekHint('今天是第 ' + n + ' 周' + (n > 18 ? '（学期靠后了，确认下没填反）' : ''), n > 18);
  }
  /* 「本周第 N 周」→ 反推第 1 周周一：本周周一往前推 N-1 周 */
  function applyWeekNow(srcId) {
    const g = weekGroupOf(srcId);
    const raw = (($(srcId || g[1]) || {}).value || '').toString().trim();
    const n = Math.round(+raw);
    if (!raw || !(n >= 1 && n <= 30)) { syncWeekInputs(srcId); return; }
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const monday = new Date(today);
    monday.setDate(today.getDate() - ((today.getDay() + 6) % 7));   // 本周周一
    const week1 = new Date(monday.getTime() - (n - 1) * 7 * 86400000);
    const val = ymd(week1);
    setWeek1(val);
    if ($('csWeekNow')) $('csWeekNow').value = n;
    if ($('csrWeekNow')) $('csrWeekNow').value = n;
    DB.week1 = val; saveDB();
    renderCourse();
    weekHint('已设为第 ' + n + ' 周（第 1 周周一 = ' + val + '），已保存');
  }

  /* ---------------- 应用内更新 ----------------
     以前换版本要手动解压覆盖，现在：选 zip → 校验解压 → 重启并更新。
     真正搬文件的是后端拉起的独立 PowerShell，它等这个进程退出后再覆盖（免得 dll 被锁）。 */
  let updBusy = false;
  let updLast = '';
  function updMsg(text, kind) {
    const el = $('updMsg');
    if (!el) return;
    el.textContent = text || '';
    el.style.color = kind === 'err' ? '#B4571E' : (kind === 'ok' ? '#2E7A5A' : '');
  }
  function updInfo(d) {
    const card = $('updCard');
    if (!card) return;
    if (!d) { card.hidden = true; return; }
    card.hidden = false;
    if ($('updNewVer')) $('updNewVer').textContent = d.version || '未知版本';
    if ($('updSize')) {
      const mb = ((d.size || 0) / 1048576).toFixed(1);
      $('updSize').textContent = mb + ' MB · ' + (d.count || 0) + ' 个文件';
    }
  }
  function refreshUpdate() {
    const a = api();
    const ver = $('updVer'), where = $('updWhere');
    if ($('updUrl')) $('updUrl').value = DB.updUrl || '';
    if (!a || typeof a.app_info !== 'function') {
      updMsg('这个版本没有带更新接口', 'err');
      return;
    }
    Promise.resolve(a.app_info()).then(info => {
      if (ver) ver.textContent = info.version || '?';
      if (where) {
        // 整条路径太长会在 680 宽的抽屉里折行，只留最后两段，全文放 title
        const parts = String(info.dir || '').split(/[\\/]/).filter(Boolean);
        const tail = parts.slice(-2).join('\\');
        where.textContent = info.frozen ? ('装在 …\\' + tail) : '源码模式（不能自更新）';
        where.title = info.dir || '';
      }
      const tag = $('moreUpdS');
      if (tag) tag.textContent = info.version || '—';
    }).catch(() => updMsg('读不到版本信息', 'err'));
    if (updLast) {
      const ok = updLast.indexOf('OK') === 0;
      updMsg(ok ? '上次更新完成（' + updLast.slice(2).trim() + '）'
        : '上次更新没成功：' + updLast + '（可再试一次）', ok ? 'ok' : 'err');
      updLast = '';   // 只提示一次
    } else if (DB.updNew && DB.updNew.version && Date.now() - (DB.updNew.at || 0) < 3 * 86400000) {
      updMsg('昨天查过：线上有 ' + DB.updNew.version + '，点上面的「一键更新」就行', 'ok');
    }
  }
  function updPick() {
    const a = api();
    if (!a || typeof a.update_pick !== 'function' || updBusy) return;
    updBusy = true;
    updMsg('挑一个更新包 zip…');
    Promise.resolve(a.update_pick()).then(path => {
      if (!path) { updBusy = false; updMsg('没选文件'); return; }
      updMsg('正在检查这个包…');
      return Promise.resolve(a.update_stage(path)).then(d => {
        updBusy = false;
        if (!d || !d.ok) { updInfo(null); updMsg((d && d.err) || '这个包不能用', 'err'); return; }
        updInfo(d);
        updMsg('包没问题（' + (d.version || '未知版本') + '），点「重启并更新」就换过去', 'ok');
      });
    }).catch(() => { updBusy = false; updMsg('选文件失败', 'err'); });
  }
  function updCheck() {
    const a = api();
    if (!a || typeof a.update_manifest !== 'function' || updBusy) return;
    const url = (($('updUrl') || {}).value || '').trim();
    if (!url) { updMsg('先在这个框里填更新清单地址（或直接用左边「选更新包」）', 'err'); return; }
    updBusy = true;
    updMsg('正在查清单…');
    Promise.resolve(a.update_manifest(url)).then(d => {
      updBusy = false;
      if (!d || !d.ok) { updMsg((d && d.err) || '检查失败', 'err'); return; }
      if (d.upToDate) { updInfo(null); updMsg('已经是最新的（' + (d.version || '') + '）', 'ok'); return; }
      updInfo(d);
      updMsg('有新版本 ' + (d.version || '') + '，点「重启并更新」', 'ok');
    }).catch(() => { updBusy = false; updMsg('检查失败', 'err'); });
  }
  function updOne() {
    const a = api();
    if (!a || typeof a.update_manifest !== 'function' || updBusy) return;
    const url = ((($('updUrl') || {}).value || '').trim()) || DB.updUrl || UPD_DEFAULT;
    updBusy = true;
    updMsg('正在看有没有新版本…');
    Promise.resolve(a.update_manifest(url)).then(d => {
      if (!d || !d.ok) { updBusy = false; updMsg((d && d.err) || '没查到新版本', 'err'); return; }
      if (d.upToDate) { updBusy = false; updInfo(null); updMsg('已经是最新的（' + (d.version || '') + '）', 'ok'); return; }
      updInfo(d);
      updMsg('下好了 ' + (d.version || '') + '，正在重启替换…', 'ok');
      return Promise.resolve(a.update_apply()).then(r => {
        if (!r || !r.ok) { updBusy = false; updMsg((r && r.err) || '替换没起来', 'err'); }
      });
    }).catch(() => { updBusy = false; updMsg('一键更新失败', 'err'); });
  }
  window.__updOne = updOne;
  function updApply() {
    const a = api();
    if (!a || typeof a.update_apply !== 'function' || updBusy) return;
    updBusy = true;
    updMsg('正在重启并替换文件，稍等一下…');
    Promise.resolve(a.update_apply()).then(r => {
      if (!r || !r.ok) { updBusy = false; updMsg((r && r.err) || '更新没起来', 'err'); return; }
      updMsg('替换中，这个窗口马上会关掉再自动打开', 'ok');
    }).catch(() => { updBusy = false; updMsg('更新没起来', 'err'); });
  }
  function bindUpdate() {
    if ($('updOne')) $('updOne').addEventListener('click', updOne);
    if ($('updPick')) $('updPick').addEventListener('click', updPick);
    if ($('updCheck')) $('updCheck').addEventListener('click', updCheck);
    if ($('updApply')) $('updApply').addEventListener('click', updApply);
    if ($('updDrop')) $('updDrop').addEventListener('click', () => {
      updInfo(null);
      updMsg('已取消，程序没动');
    });
    if ($('updSave')) $('updSave').addEventListener('click', () => {
      DB.updUrl = (($('updUrl') || {}).value || '').trim();
      saveDB();
      updMsg(DB.updUrl ? '地址记住了，下次打开还在' : '已清空地址');
    });
    /* 上次更新是脚本在窗口关掉之后做的：开机读一次结果，顺手在气泡里说一声 */
    const a = api();
    if (a && typeof a.update_last === 'function') {
      Promise.resolve(a.update_last()).then(r => {
        if (!r) return;
        updLast = r;
        const ok = r.indexOf('OK') === 0;
        setTimeout(() => showBubble(ok ? '更新好了，现在是最新版' : '上次更新没成功，去「更多 › 更新」看看', 2800), 1200);
      }).catch(() => {});
    }
  }

  /* 课表导入：登录读取（主）/ 重新读取 / 手动粘贴 / 选文件 */
  function bindImport() {
    const open = $('csImportBtn'), panel = $('csImport');
    if (open) open.addEventListener('click', () => {
      if (!panel) return;
      /* 面板在迷你模式下只有 260px 宽，预览和「周次」挤成一团：先展开再开导入 */
      if (collapsed) toggleCollapse(false);
      panel.hidden = false;
      csPending = null;
      showImportStep();
      if ($('csWeek1')) $('csWeek1').value = DB.week1 || '';
      syncWeekInputs();
      if ($('csRaw')) $('csRaw').value = '';
      importMsg('');
      /* 登录档案刚搬过家：说清这次为什么要重登，别让人以为是坏了 */
      const a0 = api();
      if (a0 && typeof a0.jwgl_status === 'function') {
        Promise.resolve(a0.jwgl_status()).then(st => {
          if (st && st.fresh && (st.state || 'idle') === 'idle' && panel && !panel.hidden) {
            jwglTip('登录档案是新建的（只属于桌宠，不影响浏览器），这次要重新登录一次', 'ok');
          }
        }).catch(() => {});
      }
      setTimeout(refreshHitRects, 40);
    });
    if ($('csImportClose')) $('csImportClose').addEventListener('click', closeImport);
    if ($('csLogin')) $('csLogin').addEventListener('click', () => {
      const a = api();
      if (!a || typeof a.jwgl_login_import !== 'function') { jwglTip('这个版本没带登录导入', 'err'); return; }
      jwglTip('正在打开登录窗口…');
      jwglBusy(true);
      startJwglPoll();
      Promise.resolve(a.jwgl_login_import()).catch(() => {
        jwglTip('登录窗口没打开，可能是被安全软件拦了', 'err');
        jwglBusy(false);
      });
    });
    if ($('csReload')) $('csReload').addEventListener('click', () => {
      const a = api();
      if (!a || typeof a.jwgl_refresh !== 'function') return;
      jwglTip('正在重读这一页…');
      jwglBusy(true);
      startJwglPoll();
      Promise.resolve(a.jwgl_refresh()).catch(() => { jwglTip('重读失败', 'err'); jwglBusy(false); });
    });
    if ($('csCancelImport')) $('csCancelImport').addEventListener('click', closeImport);
    if ($('csWeek1')) $('csWeek1').addEventListener('change', () => syncWeekInputs('csWeek1'));
    if ($('csWeekNow')) $('csWeekNow').addEventListener('change', () => applyWeekNow('csWeekNow'));
    if ($('csrWeek1')) $('csrWeek1').addEventListener('change', () => syncWeekInputs('csrWeek1'));
    if ($('csrWeekNow')) $('csrWeekNow').addEventListener('change', () => applyWeekNow('csrWeekNow'));
    if ($('csDoImport')) $('csDoImport').addEventListener('click', previewImport);
    if ($('csFile')) $('csFile').addEventListener('change', e => {
      const f = e.target.files && e.target.files[0];
      if (f) loadScheduleFile(f);
      e.target.value = '';
    });
    if (panel) {
      panel.addEventListener('dragover', e => { e.preventDefault(); });
      panel.addEventListener('drop', e => {
        e.preventDefault();
        const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
        if (f) loadScheduleFile(f);
      });
    }
    if ($('csConfirmReplace')) $('csConfirmReplace').addEventListener('click', commitImport);
    if ($('csCancelReplace')) $('csCancelReplace').addEventListener('click', () => {
      whuSeq++;
      csPending = null;
      showImportStep();
      importMsg('已取消，课表没动');
    });
    /* 浏览器按钮那边是「先存进本机信箱、再喊前端来取」；
       万一那时前端还没绑好，靠首启 + 定时兜一次，不会丢。 */
    setTimeout(whuTake, 900);
    /* 只在面板关着的时候兜一次：避免用户正在手动粘贴/看预览时被迟到的一份顶掉 */
    setInterval(() => {
      const p = $('csImport');
      if ((!p || p.hidden) && !csSaving) whuTake();
    }, 5000);
  }


  function syncStudyPanel() {
    const hint = $('studyApiHint');
    if (!hint) return;
    const a = api();
    if (a && typeof a.study_api_info === 'function') {
      try {
        const r = a.study_api_info();
        if (r && r.ok) {
          hint.textContent = '本机接口 ' + r.base + ' · MCP ' + r.mcp + ' · token ' + String(r.token || '').slice(0, 8) + '…（完整 token 在学习平台「AI 与外部接入」里看）';
          return;
        }
      } catch (err) { /* ignore */ }
    }
    hint.textContent = '学习平台接口未就绪，重启桌宠后可用。';
  }

  function bindMore() {
    const menu = $('moreMenu'), body = $('moreBody');
    // 记事本里改完直接切走也算保存，不用每次记着点按钮
    const memTa = $('mindMem');
    if (memTa) memTa.addEventListener('change', () => {
      memApplyText(memTa.value, true);
      showBubble('记事本存好了', 1400);
    });
    const tidyFreq = $('mindTidyFreq');
    if (tidyFreq) tidyFreq.addEventListener('change', () => mindTidySetFreq(tidyFreq.value));
    if (menu) menu.addEventListener('click', e => {
      const b = e.target.closest('[data-sub]');
      if (b) subShow(b.dataset.sub);
    });
    if (body) body.addEventListener('click', e => {
      if (e.target.closest('[data-back]')) { subShow(''); return; }
      if (e.target.closest('#mindTidyNow')) {
        const ok = mindTidy(true);
        renderMindTidy();
        showBubble(ok ? '开始整理记忆…' : '现在整理不了，稍后再试', 2000);
        return;
      }
      if (e.target.closest('#mindTidyUndo')) {
        const r = mindTidyUndo();
        showBubble(r.ok ? '已撤销本次整理' : ('撤销失败：' + (r.err || '原因不明')), 2600);
        return;
      }
      const apBtn = e.target.closest('[data-ap]');
      if (apBtn) { doApprove(apBtn.dataset.ap, apBtn.classList.contains('ap-yes')); return; }
      const tog = e.target.closest('[data-stog]');
      if (tog) {
        const r = schedList().filter(x => x.id === tog.dataset.stog)[0];
        if (r) { r.enabled = !r.enabled; saveDB(); renderTasks(); }
        return;
      }
      const crun = e.target.closest('[data-crun]');
      if (crun) {
        const ok = window.__catchRun(crun.dataset.crun);
        showBubble(ok ? '这就补' : '这条已经不在队里了', 1600);
        renderTasks();
        return;
      }
      const run = e.target.closest('[data-srun]');
      if (run) {
        const r = schedList().filter(x => x.id === run.dataset.srun)[0];
        if (r) {
          schedFire(r, (ok, err) => {
            if (ok) {
              r.count = (r.count || 0) + 1;
              r.lastAt = Date.now();
              delete r.lastErr;
              showBubble('跑了一次：' + r.title, 2000);
            } else {
              r.failCount = (r.failCount || 0) + 1;
              r.lastErr = String(err || '没跑成').slice(0, 80);
              r.lastErrAt = Date.now();
              showBubble('没跑起来：' + (err || '原因不明'), 2600);
            }
            saveDB();
            renderTasks();
          });
        }
        return;
      }
      const delRule = e.target.closest('[data-sdel]');
      if (delRule) {
        const r = schedList().filter(x => x.id === delRule.dataset.sdel)[0];
        DB.sched = schedList().filter(x => x.id !== delRule.dataset.sdel);
        saveDB();
        renderTasks();
        showBubble(r ? '删掉了「' + r.title + '」' : '删掉了', 1600);
        return;
      }
      if (e.target.closest('#mindSave')) {
        const ta = $('mindMem');
        if (ta) memApplyText(ta.value, true);
        showBubble('记事本存好了', 1600);
        return;
      }
      if (e.target.closest('#mindOpen')) {
        const a = api();
        if (a && typeof a.mem_open === 'function') {
          try { a.mem_open(); } catch (err) { /* ignore */ }
          showBubble('用记事本打开它了', 1800);
        } else {
          showBubble('这个版本打不开文件', 1600);
        }
        return;
      }
      if (e.target.closest('#studyOpen')) {
        const a = api();
        if (a && typeof a.study_open === 'function') {
          const r = a.study_open();
          showBubble(r && r.ok === false ? ('打不开：' + (r.err || '原因不明')) : '打开学习平台了', 1800);
        } else {
          showBubble('这个版本还没有学习平台', 1800);
        }
        return;
      }
      if (e.target.closest('#studyShortcut')) {
        const a = api();
        if (a && typeof a.study_shortcut === 'function') {
          const r = a.study_shortcut(true);
          showBubble(r && r.ok === false ? ('没建成：' + (r.err || '原因不明'))
            : ('桌面快捷方式已建好' + (r && r.path ? '：' + r.path : '')), 2400);
        } else {
          showBubble('这个版本建不了快捷方式', 1800);
        }
        return;
      }
      if (e.target.closest('#mindReload')) {
        memSyncFromFile();
        showBubble('重新读了一遍', 1200);
        return;
      }
      if (e.target.closest('#mindGoalAdd')) {
        const inp = $('mindGoalInput');
        const t = inp ? inp.value.trim() : '';
        if (!t) { showBubble('想达成什么？写一句', 1600); return; }
        goalList().push(goalNew(t, '', []));
        saveDB(); goalSave();
        if (inp) inp.value = '';
        renderMind();
        showBubble('记下了', 1400);
        return;
      }
      if (e.target.closest('#setSave')) { saveFilesCfgUI(); return; }
      if (e.target.closest('#plugReload')) {
        const a = api();
        if (a && typeof a.plugin_reload === 'function') {
          Promise.resolve(a.plugin_reload()).then(r => {
            renderPlugins();
            showBubble((r && r.loadedCount != null) ? ('重新扫好了，' + r.loadedCount + ' 个在跑') : '扫好了', 2200);
          }).catch(() => showBubble('扫不动，看看日志', 2000));
        }
        return;
      }
      if (e.target.closest('#setOpenCfg')) {
        const a = api();
        if (a && typeof a.files_open === 'function') {
          try { a.files_open(); } catch (err) { /* ignore */ }
          showBubble('用记事本打开配置了', 1800);
        }
        return;
      }
      const del = e.target.closest('[data-csdel]');
      if (del) {
        deleteCourse(del.dataset.csdel);
        closeCourseDetail(false);
        showBubble('删掉了', 1000);
        return;
      }
      if (e.target.closest('#csWPrev') || e.target.closest('#csWNext')) {
        const v = csViewWeek();
        const base = v.all ? (v.cur || 1) : v.week;
        const step = e.target.closest('#csWPrev') ? -1 : 1;
        const want = Math.max(1, Math.min(30, base + step));
        if (want === base) { showBubble(step < 0 ? '已经在第 1 周' : '最多到第 30 周', 1200); return; }
        csSetView(want);
        return;
      }
      if (e.target.closest('#csWLab')) {
        if (!currentWeek()) { showBubble('先去「导入」里设一下第 1 周周一', 2200); return; }
        if ((typeof DB.csView === 'number' ? DB.csView : 0) === 0) { showBubble('现在看的就是本周', 1200); return; }
        csSetView(0);
        showBubble('回到本周', 1200);
        return;
      }
      if (e.target.closest('#csWAll')) {
        const btn = e.target.closest('#csWAll');
        if (btn.dataset.act === 'setweek') {          // 还没设周次：直接送去导入面板
          const ib = $('csImportBtn');
          if (ib) ib.click();
          return;
        }
        csSetView(csViewWeek().all ? 0 : -1);
        return;
      }
      if (e.target.closest('#csWeekAllEmpty')) { csSetView(-1); return; }
      if (e.target.closest('#csAddToggle')) {
        const form = $('csForm'), tog = $('csAddToggle');
        if (form && form.hidden) {
          form.hidden = false;
          if (tog) tog.hidden = true;
          if ($('csName')) $('csName').focus();
        }
        return;
      }
      if (e.target.closest('#csAddCancel')) {
        closeCsForm();
        return;
      }
      if (e.target.closest('#csdClock')) {
        DB.csClock = csPeriodMode() ? 'clock' : 'period';
        saveDB();
        renderCourse();
        if (csSel) openCourseDetail(csSel);
        showBubble(csPeriodMode() ? '时间按节次显示' : '时间按钟点显示', 1400);
        return;
      }
      const row = e.target.closest('[data-csrow]');
      if (row) { openCourseDetail(row.dataset.csrow); return; }
      if (e.target.closest('#csEmptyImport')) {
        /* 空课表的引导按钮：直接打开导入面板，不用先找右上角那个小的 */
        const btn = $('csImportBtn');
        if (btn) btn.click();
        else if ($('csImport')) $('csImport').hidden = false;
        return;
      }
      if (e.target.closest('#noteAdd')) {
        const inp = $('noteInput');
        if (inp && addNote(inp.value)) inp.value = '';
      }
    });
    if ($('csList')) $('csList').addEventListener('keydown', e => {
      const row = e.target.closest && e.target.closest('[data-csrow]');
      if (!row) return;
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
        e.preventDefault();
        openCourseDetail(row.dataset.csrow);
      }
    });
    if ($('csDetailClose')) $('csDetailClose').addEventListener('click', () => closeCourseDetail(true));
    if ($('csdOk')) $('csdOk').addEventListener('click', () => closeCourseDetail(true));
    if ($('csdDel')) $('csdDel').addEventListener('click', () => {
      const id = csSel;
      closeCourseDetail(false);
      if (id) { deleteCourse(id); showBubble('删掉了', 1000); }
    });
    if ($('csUndoBtn')) $('csUndoBtn').addEventListener('click', undoCourseImport);
    if ($('csUndoClose')) $('csUndoClose').addEventListener('click', () => {
      DB.csUndo = null;
      saveDB();
      renderUndo();
      showBubble('撤销入口收起了', 1400);
    });
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      const sub = document.querySelector('#moreBody .sub.on');
      if (!sub || sub.dataset.sub !== 'course') return;
      const d = $('csDetail');
      if (d && d.hidden === false) { e.preventDefault(); e.stopPropagation(); closeCourseDetail(true); return; }
      const imp = $('csImport');
      if (imp && imp.hidden === false) { e.preventDefault(); e.stopPropagation(); closeImport(); }
    });
    if ($('csAdd')) $('csAdd').addEventListener('click', addCourse);
    if ($('csName')) $('csName').addEventListener('keydown', e => { if (e.key === 'Enter') addCourse(); });
    if ($('noteInput')) $('noteInput').addEventListener('keydown', e => {
      if (e.key === 'Enter' && addNote(e.target.value)) e.target.value = '';
    });
    ['swSit', 'swNight', 'swWeather', 'swIdle'].forEach(id => {
      const el = $(id);
      if (!el) return;
      el.addEventListener('change', () => {
        const cfg = restCfg();
        cfg.sit = !!($('swSit') && $('swSit').checked);
        cfg.night = !!($('swNight') && $('swNight').checked);
        cfg.weather = !!($('swWeather') && $('swWeather').checked);
        cfg.idle = !!($('swIdle') && $('swIdle').checked);
        saveDB();
        syncRestSwitches();
        loadWeather(true);
        showBubble(cfg.idle ? '已保存' : '已保存，待机时它不动了', 1400);
      });
    });
    if ($('swAuto')) $('swAuto').addEventListener('change', applyAutoSwitch);
    // 插件开关与配置：委托到文档上，列表重画也不用重绑
    document.addEventListener('change', e => {
      const t = e.target;
      if (!t || !t.dataset) return;
      if (t.dataset.plug) { plugToggle(t.dataset.plug, t.checked); return; }
      if (t.dataset.pcfg && t.dataset.key) {
        plugCfg(t.dataset.pcfg, t.dataset.key,
                t.type === 'checkbox' ? !!t.checked : String(t.value || '').trim());
      }
    });
    document.addEventListener('click', e => {
      const t = e.target;
      if (t && t.dataset && t.dataset.llbot) llbotAction(t.dataset.llbot);
      const so = t && t.closest && t.closest('[data-study-open]');
      if (so) {
        const a = api();
        if (a && typeof a.study_open === 'function') {
          const r = a.study_open();
          showBubble(r && r.ok === false ? ('打不开：' + (r.err || '原因不明')) : '打开学习平台了', 1800);
        } else {
          showBubble('这个版本还没有学习平台', 1800);
        }
      }
    });
    refreshMoreCounts();
  }

  /* ================= 开机自启（设置面板开关） =================
     真正读写 HKCU\...\Run 的是 main.py（托盘与面板共用同一套函数）；
     前端只负责展示和触发：后端写完会回读校验，失败返回 ok=false，
     这里把开关退回原状态，避免「界面显示开、注册表其实没写」。
     网页预览（无 pywebview）下没有 api，开关禁用并提示。 */
  let autoBusy = false;
  function autoSetUI(on, tip) {
    if ($('swAuto')) $('swAuto').checked = !!on;
    const s = $('moreAutoS');
    if (s) s.textContent = on ? '开' : '关';
    if (typeof tip === 'string' && $('autoTip')) $('autoTip').textContent = tip;
  }
  window.__autoState = () => ({
    checked: !!($('swAuto') && $('swAuto').checked),
    disabled: !!($('swAuto') && $('swAuto').disabled),
    tip: $('autoTip') ? $('autoTip').textContent : '',
    busy: autoBusy
  });
  function syncAutoSwitch() {
    const a = api();
    if (!a || !a.get_autostart) {
      autoSetUI(false, '网页预览模式下读不到启动项，请在桌面版里设置');
      if ($('swAuto')) $('swAuto').disabled = true;
      return;
    }
    if ($('swAuto')) $('swAuto').disabled = false;
    autoBusy = true;
    Promise.resolve(a.get_autostart()).then(r => {
      autoBusy = false;
      if (!r || r.ok === false) {
        autoSetUI(false, '读取失败：' + ((r && r.err) || '未知错误'));
        return;
      }
      autoSetUI(!!r.on, r.on ? '已开启：登录 Windows 后会自动启动' : '已关闭：需要手动打开');
    }).catch(e => {
      autoBusy = false;
      autoSetUI(false, '读取失败：' + e);
    });
  }
  function applyAutoSwitch() {
    const a = api();
    const el = $('swAuto');
    if (!a || !a.set_autostart_state) {
      autoSetUI(false, '网页预览模式下不能改启动项，请在桌面版里设置');
      return;
    }
    if (autoBusy) return;                  // 上一次还没回来，忽略抖动
    const want = !!(el && el.checked);
    autoBusy = true;
    if (el) el.disabled = true;
    if ($('autoTip')) $('autoTip').textContent = '正在写入…';
    Promise.resolve(a.set_autostart_state(want)).then(r => {
      autoBusy = false;
      if (el) el.disabled = false;
      if (r && r.ok) {
        autoSetUI(!!r.on, r.on ? '已开启：登录 Windows 后会自动启动' : '已关闭：需要手动打开');
        showBubble(r.on ? '好耶，开机就能见到我' : '那…要记得自己来找我哦', 2000);
      } else {
        autoSetUI(r ? !!r.on : !want, '没能写入启动项' + ((r && r.err) ? '（' + r.err + '）' : '') + '，已保持原设置');
      }
    }).catch(e => {
      autoBusy = false;
      if (el) el.disabled = false;
      autoSetUI(!want, '写入失败：' + e + '，已保持原设置');
    });
  }

  /* ================= 聊天（接 LLM） =================
     走原生 Api.chat()（见 main.py），前端不直接 fetch：
     WebView2 里跨域会被 CORS 拦，密钥也不该出现在页面上下文里。
     任何 OpenAI 兼容接口都行（DeepSeek / 通义 / Kimi / 本地 Ollama）。
     模型回一句【情绪】xxx，前端解析标签去驱动表情和动作 —— 这就是
     Open-LLM-VTuber 那套「情绪标签驱动」的最小可用版。 */
  const EMOTE_ALIAS = {
    '开心': '开心兴奋', '高兴': '开心兴奋', '快乐': '开心兴奋', '兴奋': '开心兴奋', '笑': '开心兴奋',
    '喜欢': '爱心眼', '爱': '爱心眼', '心动': '心跳', '害羞': '脸红', '脸红': '脸红', '脸红红': '脸红',
    '好奇': '问号', '疑惑': '问号', '疑问': '问号', '惊讶': '感叹号', '吃惊': '感叹号',
    '难过': '悲伤', '伤心': '悲伤', '低落': '悲伤', '委屈': '哭', '哭': '哭', '想哭': '哭',
    '累': '闭眼口水', '困': '闭眼口水', '疲惫': '闭眼口水', '放松': '闭眼口水',
    '生气': '生气', '恼': '生气', '不爽': '生气', '凶': '生气',
    '无奈': '流汗', '尴尬': '流汗', '无语': '流汗', '汗': '流汗',
    '晕': '晕晕', '困惑': '晕晕', '发呆': '呆呆眼', '放空': '呆呆眼', '呆': '呆呆眼',
    '调皮': '调皮', '坏笑': '调皮', '吐舌': '吐舌', '略': '吐舌',
    '认真': '星星眼', '期待': '星星眼', '崇拜': '星星眼', '亮': '星星眼'
  };
  const EMOTE_ACT = {
    '开心兴奋': 'selfie', '星星眼': 'selfieQuick', '爱心眼': 'selfie', '脸红': 'openLid',
    '调皮': 'bubble', '吐舌': 'bubble', '心跳': 'selfieQuick', '感叹号': 'openLid',
    // 生气/哭/晕晕原来配 splash，但 splash 没画面，换成有画面的动作
    '生气': 'selfie', '哭': 'ketchup', '悲伤': 'ketchup', '流汗': 'ketchup',
    '呆呆眼': 'ketchup', '晕晕': 'bubble', '闭眼口水': 'bubble', '问号': 'openLid'
  };

  /* ================= 人格（v136：可调） =================
     骨架写死：身份 + 情绪标签那四条硬规则——表情联动靠标签，改不得。
     外圈四项可改：称呼 / 语气 / 撒娇程度 / 她自己的设定，存在 DB.persona。
     面板里能手动改，也可以直接在对话里跟她说一句，她自己调（persona_set 工具）。 */
  const PERSONA_ID = '你是「糯米」，住在用户桌面上的小小糯米桌宠，不是 AI 助手。';
  const PERSONA_RULES = [
    '硬性要求：',
    '1. 长度不设限：该说清楚就说完，别为了短把话截断。保持口语，可以换行分段，但不要 markdown、不要分点编号、不要旁白和括号解释。',
    '2. 回复开头必须写一个情绪标签，格式是【情绪】，只写一个。',
    '3. 情绪只能从这些里选：开心兴奋、星星眼、爱心眼、脸红、调皮、吐舌、心跳、感叹号、生气、哭、悲伤、流汗、呆呆眼、晕晕、闭眼口水、问号。',
    '4. 标签后面直接说话，不要复述标签，也不要描述动作。',
    '示例：【开心兴奋】今天也别熬太晚哦，我陪你。'
  ];
  const PERSONA_TONE = {
    warm: '说话口语化、简短、有点黏人，像熟悉的朋友',
    calm: '说话口语化、简短、平和克制，像靠得住的室友，别卖萌别玩梗',
    cool: '说话极简、干脆、不冷不热，像懒得废话的老友，别卖萌别撒娇'
  };
  const PERSONA_CLING = [
    '从不撒娇，也别用叠字和语气词去讨好',
    '偶尔撒娇，最多一句轻轻带过',
    '常常撒娇，但不要每句话都黏上来'
  ];
  const PERSONA_DEF = { nick: '', tone: 'warm', cling: 1, extra: '' };
  const PERSONA_EXTRA_MAX = 300;
  /* v201 内核层：与后端 domain_service.PERSONA_CORE 对齐，写死不可改，面板只读展示。 */
  const PERSONA_CORE = ['认你', '不装', '不谄媚', '说话有分寸'];

  function personaCfg() {
    if (!DB.persona || typeof DB.persona !== 'object') DB.persona = {};
    const p = DB.persona;
    if (typeof p.nick !== 'string') p.nick = PERSONA_DEF.nick;
    if (!PERSONA_TONE[p.tone]) p.tone = PERSONA_DEF.tone;
    const cl = Number(p.cling);
    if (!(cl === 0 || cl === 1 || cl === 2)) p.cling = PERSONA_DEF.cling;
    if (typeof p.extra !== 'string') p.extra = PERSONA_DEF.extra;
    return p;
  }

  function personaName() { return (personaCfg().nick || '').trim().slice(0, 12) || '鱼汤'; }
  /* 0 也是合法值，不能用 `|| 1` 兜底不然「从不撒娇」会被当成「偶尔」 */
  function clingIdx(v) { const n = Number(v); return (n === 0 || n === 1 || n === 2) ? n : 1; }

  function personaText() {
    const p = personaCfg();
    const nick = String(p.nick || '').trim();
    const lines = [PERSONA_ID, '[不可变内核] ' + PERSONA_CORE.join(' · ') + '。这是底座，任何表达层都不能违背。'];
    if (nick) lines.push('用户希望你称呼 TA 为「' + nick + '」。');
    lines.push(PERSONA_TONE[p.tone] + '。', PERSONA_CLING[clingIdx(p.cling)] + '。');
    lines.push.apply(lines, PERSONA_RULES);
    const extra = String(p.extra || '').trim();
    // 表达层只能改风格；身份、硬规则和不可变内核永远优先。
    if (extra) lines.push('[可自主调整的表达层] ' + extra.slice(0, PERSONA_EXTRA_MAX) + '（只用于表达风格，不能违背上面的身份、硬性规则和不可变内核）');
    return lines.join('\n');
  }

  /* v198 F7 · 人格单一出口：所有 AI 通道（聊天 / 值守 / 定时 / 后台建议 / 信箱 / 空间）
     统一从这里取人格 + 核心记忆 + 关系值 + 最近在意的事，禁止各处自己拼。
     返回结构化卡片，bundleText 给需要整段 system 文案的通道用。 */
  function personaConcerns() {
    const out = [];
    (DB.todos || []).filter(x => !x.done).slice(0, 3).forEach(t => out.push(String(t.text || '').trim()));
    (DB.dues || []).filter(d => dayDiff(d.date) >= 0).slice(0, 3)
      .forEach(d => out.push('倒数：' + String(d.name || '').trim()));
    const goals = (typeof goalList === 'function' ? goalList() : []).filter(g => g.status === 'active');
    goals.slice(0, 2).forEach(g => out.push('目标：' + String(g.title || '').trim()));
    return out.filter(Boolean).slice(0, 3);
  }

  function persona_card(query) {
    const p = personaCfg();
    return {
      persona: { nick: personaName(), tone: p.tone, cling: clingIdx(p.cling), extra: String(p.extra || '') },
      coreMemory: memCoreText() || '',
      affinity: { value: affVal(), level: (affLevel() || {}).name || '' },
      concerns: personaConcerns(),
      context: chatContext(query == null ? '' : query)
    };
  }

  function personaBundleText(query) {
    const c = persona_card(query);
    return personaText() + '\n\n[当前情况] ' + c.context;
  }


  /* 面板四件套：只改传来的字段，其余保持；空串表示「清掉这条」。
     v192：本地先改（面板不用等往返），落库交给 Python 的 persona_set——
     两个窗口都只走这一条写路径，桌宠那边不会再把独立窗的改动盖回去。 */
  function personaApply(a, quiet, opts) {
    const p = personaCfg();
    const changed = [];
    if (a && a.nick !== undefined && a.nick !== null) {
      const v = String(a.nick).trim().slice(0, 12);
      if (v !== p.nick) { p.nick = v; changed.push(v ? '叫你' + v : '称呼恢复默认'); }
    }
    if (a && a.tone !== undefined && PERSONA_TONE[String(a.tone)]) {
      if (String(a.tone) !== p.tone) { p.tone = String(a.tone); changed.push('语气=' + ({ warm: '黏人', calm: '平和', cool: '干脆' })[p.tone]); }
    }
    if (a && a.cling !== undefined && a.cling !== null && a.cling !== '') {
      const cl = Number(a.cling);
      if ((cl === 0 || cl === 1 || cl === 2) && cl !== Number(p.cling)) {
        p.cling = cl; changed.push('撒娇=' + ['从不', '偶尔', '常常'][cl]);
      }
    }
    if (a && a.extra !== undefined && a.extra !== null) {
      const v = String(a.extra).trim().slice(0, PERSONA_EXTRA_MAX);
      if (v !== p.extra) { p.extra = v; changed.push(v ? '设定已更新' : '设定已清空'); }
    }
    saveDB();
    fillPerso();
    if (changed.length && !quiet) personaPersist(p, changed, opts);
    return changed;
  }

  /* 把整份四件套交给 Python 落库（幂等：值没变时不产生改动）。
     失败才回退界面，并且只在没有更新的一次编辑之后才回退。 */
  function personaPersist(cfg, changed, opts) {
    opts = opts || {};
    const sent = JSON.stringify({ nick: cfg.nick, tone: cfg.tone, cling: Number(cfg.cling), extra: cfg.extra });
    const op = { op_id: 'perso:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
                 kind: 'persona_set', nick: cfg.nick, tone: cfg.tone,
                 cling: Number(cfg.cling), extra: cfg.extra };
    // v280：定期整理带来的性格微调会把原因写进 why 留痕；silent 时失败只记日志不弹泡
    const why = String(opts.why || '').trim().slice(0, 80);
    if (why) op.why = why;
    const bad = msg => {
      if (opts.silent) {
        try { const a0 = api(); if (a0 && a0.log) a0.log('[persona] save fail: ' + msg); } catch (e) { /* ignore */ }
        return;
      }
      if (JSON.stringify(personaCfg()) !== sent) return;   // 期间又改过，以最新一次为准
      showBubble('性格没存上：' + msg, 3200);
    };
    try {
      if (CHAT_ONLY && typeof cwApply === 'function') { cwApply(op); return; }
      const a = api();
      if (a && typeof a.learn_apply === 'function') {
        Promise.resolve(a.learn_apply(op)).then(r => {
          if (r && r.ok === false) bad((r && (r.err || r.summary)) || '写入被拒');
        }, e => bad((e && e.message) || e));
        return;
      }
      bad('这个版本没带写入接口');
    } catch (e) { bad((e && e.message) || e); }
  }

  function fillPerso() {
    const p = personaCfg();
    if ($('persoNick')) $('persoNick').value = p.nick || '';
    if ($('persoNick')) $('persoNick').placeholder = '鱼汤';
    if ($('persoTone')) $('persoTone').value = p.tone;
    if ($('persoCling')) $('persoCling').value = String(p.cling);
    if ($('persoExtra')) $('persoExtra').value = p.extra || '';
    if ($('persoCore')) $('persoCore').textContent = '内核（不可改）：' + PERSONA_CORE.join(' · ');
    if ($('persoAffinity')) {
      const card = (typeof persona_card === 'function') ? persona_card('') : null;
      const af = card && card.affinity;
      $('persoAffinity').textContent = af && af.level
        ? '当前关系：' + af.level + '（' + af.value + '/100）' : '';
    }
    if ($('persoHint')) {
      $('persoHint').textContent = '她现在的表达：'
        + ({ warm: '黏人一点', calm: '平和不卖萌', cool: '干脆少废话' })[p.tone]
        + '，' + ['从不撒娇', '偶尔撒娇', '常常撒娇'][clingIdx(p.cling)]
        + (p.extra ? '，另有自己定的设定' : '')
        + '；会在后台按你们的相处自己微调。';
    }
  }

  window.__personaText = () => personaText();
  window.__personaCard = (q) => JSON.parse(JSON.stringify(persona_card(q)));
  window.__personaState = () => JSON.parse(JSON.stringify(personaCfg()));
  window.__personaSet = (a) => {
    const changed = personaApply(a || {});
    return { ok: true, summary: changed.length ? changed.join('、') : '没有改动' };
  };
  /* v201 撤回上一次性格改动：走 domain op persona_undo，还原快照后回填面板。 */
  window.__personaUndo = () => {
    const op = { op_id: 'perso-undo:' + Date.now().toString(36), kind: 'persona_undo' };
    const done = () => { try { fillPerso(); } catch (e) {} };
    if (CHAT_ONLY && typeof cwApply === 'function') { cwApply(op); done(); return; }
    const a = api();
    if (a && typeof a.learn_apply === 'function') {
      Promise.resolve(a.learn_apply(op)).then(done, () => done());
    }
    return { ok: true };
  };
  window.__personaDefaults = () => {
    DB.persona = Object.assign({}, PERSONA_DEF);
    saveDB(); fillPerso();
    personaPersist(personaCfg(), ['回到默认']);     // v192：默认值同样要落库，不然重启又变回来
    return window.__personaState();
  };

  /* 两个窗口（桌宠 / 放大聊天窗）都要能改性格，绑定只做一次 */
  function bindPersona() {
    if (window.__persoBound) { fillPerso(); return; }
    window.__persoBound = 1;
    if ($('persoSave')) $('persoSave').addEventListener('click', () => {
      const changed = personaApply({
        nick: ($('persoNick') || {}).value || '',
        tone: ($('persoTone') || {}).value || 'warm',
        cling: ($('persoCling') || {}).value,
        extra: ($('persoExtra') || {}).value || ''
      });
      showBubble(changed.length ? '记住啦：' + changed.join('、') : '跟现在一样，没改', 2600);
    });
    if ($('persoReset')) $('persoReset').addEventListener('click', () => {
      personaApply({ nick: '', tone: 'warm', cling: 1, extra: '' });
      showBubble('回到默认的糯米了', 2200);
    });
    if ($('persoUndo')) $('persoUndo').addEventListener('click', () => {
      try {
        if (typeof window.__personaUndo === 'function') window.__personaUndo();
        showBubble('已撤回上一次性格改动', 2200);
      } catch (e) { showBubble('撤回失败：' + ((e && e.message) || e), 2600); }
      setTimeout(fillPerso, 120);
    });
    fillPerso();
  }

  function chatCfg() {
    DB.chatCfg = DB.chatCfg || {};
    const c = DB.chatCfg;
    if (c.base === undefined) c.base = '';
    if (c.key === undefined) c.key = '';
    if (c.model === undefined) c.model = '';
    if (c.jwglCard === undefined) c.jwglCard = true;   // v199b：聊天内嵌导入卡，关掉回旧面板流程
    return c;
  }
  let keySaved = false;          // 密钥是否已经加密存在本地（由原生侧告知，页面拿不到明文）
  function refreshKeyState() {
    const a = api();
    if (!a || typeof a.has_key !== 'function') return Promise.resolve(false);
    return Promise.resolve(a.has_key()).then(r => {
      keySaved = !!(r && r.has);
      const hint = $('cfgKeyHint');
      if (hint) hint.textContent = keySaved
        ? '已保存（留空不改）。用 Windows 凭据加密单独存，不写进 data.json'
        : '密钥用 Windows 凭据加密单独存，不写进 data.json';
      return keySaved;
    }).catch(() => false);
  }

  /* v142：两个窗口各有一份 DB 快照。在一个窗口保存接口地址/模型后，
     另一个窗口要把这段配置同步过来，否则它下一次随手保存又会写回旧值。 */
  function syncChatCfgFromStore() {
    let cur = null;
    try { cur = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { return false; }
    if (!cur) return false;
    if (cur.uiTheme && cur.uiTheme !== DB.uiTheme) {
      DB.uiTheme = cur.uiTheme === 'dark' ? 'dark' : 'light';
      applyUiTheme();
    }
    if (cur.chatCfg) {
      const c = chatCfg();
      ['base', 'key', 'model'].forEach(k => {
        if (typeof cur.chatCfg[k] === 'string') c[k] = cur.chatCfg[k];
      });
    }
    if (cur.companion && typeof cur.companion === 'object') {
      DB.companion = Object.assign({}, DB.companion || {}, cur.companion);
      if (typeof syncCompanionUI === 'function') syncCompanionUI();
    }
    if (typeof window.__fillCfg === 'function') window.__fillCfg();
    stRefresh();
    return true;
  }
  window.__syncChatCfg = syncChatCfgFromStore;

  // 旧版把 key 明文存在 data.json：搬到 DPAPI 密文里，然后抹掉明文。
  // 必须在 pywebview 桥就绪之后再跑，否则 api() 还是 null。
  function migrateChatKey() {
    const a = api();
    if (!a || typeof a.set_key !== 'function') return Promise.resolve(false);
    const c = chatCfg();
    if (!c.key) return refreshKeyState();
    return Promise.resolve(a.set_key(c.key)).then(r => {
      if (r && r.ok) { c.key = ''; saveDB(); }
      return refreshKeyState();
    }).catch(() => refreshKeyState());
  }

  function chatReady() {
    const c = chatCfg();
    return !!(c.base && c.model && (c.key || keySaved));
  }
  /* v234：配置里填了模型就算「有模型」——哪怕密钥还没补上/暂时失效，也不该再拿离线短句冒充回复。 */
  function modelConfigured() {
    const c = chatCfg();
    return !!(String(c.base || '').trim() && String(c.model || '').trim());
  }

  /* 只有真要动手的话才进 Agent 循环。
     Agent 每一轮都要带 21 个工具的 schema，中间轮还是非流式——一句「今天好累」
     也走它，就白白多等一轮判断，还多花 token。闲聊直接流式回，首字快一倍。
     v126：判定逻辑和词表搬进 pure.js，Node 单测直接锁样例。 */
  const PURE = window.WP_PURE || {};
  function wantsTools(text) { return PURE.wantsTools ? PURE.wantsTools(text) : false; }
  function toolTag(text) { return PURE.toolIntentTag ? PURE.toolIntentTag(text) : ''; }
  function readTag(text) { return PURE.readQueryTag ? PURE.readQueryTag(text) : ''; }
  function escalatedReply(text) { return PURE.escalateOnReply ? PURE.escalateOnReply(text) : false; }
  function pluginIntent(text, ctx) {
    return PURE.pluginActionIntent ? PURE.pluginActionIntent(text, ctx) : '';
  }
  function unsupportedActionClaim(text) {
    return PURE.unsupportedActionClaim ? PURE.unsupportedActionClaim(text) : false;
  }
  function studyIntent(text, ctx) {
    return PURE.studyLogIntent ? PURE.studyLogIntent(text, ctx) : '';
  }
  function actionFollowIntent(text, ctx) {
    return PURE.contextActionIntent ? PURE.contextActionIntent(text, ctx) : '';
  }
  function leakedToolName(text) {
    return PURE.textualToolName ? PURE.textualToolName(text) : '';
  }
  /* v240：模型偶尔把 <tool name="px_..."> 写成正文，不能原样显示给用户。
     只清真正的伪调用（pure.js 判据保留“例如/示例/代码”豁免），不误伤普通正文。 */
  function stripToolXml(text) {
    return PURE.stripTextualToolCalls ? PURE.stripTextualToolCalls(text) : String(text || '');
  }
  /* 流式阶段标签可能只到了一半：先把尾部未闭合的伪工具标签藏起来，等 done 统一清洗。 */
  function stripStreamingToolTail(text) {
    return String(text || '').replace(/<(?:tool|tool_call|function_call)\b[\s\S]*$/i, '');
  }
  function friendlyNetError(msg) {
    return PURE.friendlyNetworkError ? PURE.friendlyNetworkError(msg) : String(msg || '未知错误');
  }
  function authorityContextBlock() {
    if (!PURE.contextAuthorityBlock) return '';
    let todos = [];
    let checkins = [];
    try {
      const r = TOOL_IMPL.todo_list({ scope: 'undone' });
      todos = (r && r.data && r.data.items) || [];
    } catch (e) { todos = (DB.todos || []).slice(); }
    try {
      const r = TOOL_IMPL.checkin_list({});
      checkins = (r && r.data && r.data.items) || [];
    } catch (e) { checkins = getTasks().slice(); }
    return PURE.contextAuthorityBlock({
      now: new Date(),
      todos,
      dues: DB.dues || [],
      checkins
    });
  }
  window.__pure = PURE;
  window.__routeOf = function (t) { return wantsTools(t) ? 'tools' : 'chat'; };
  window.__chatRender = function () { chatRender(); return true; };
  window.__db = function () { return DB; };    // 验收脚本要改数据，给个正式入口
  window.__saveNow = function () { saveDB(); return true; };   // 改完数据立刻走一次存档（验收脚本用）
  window.__digestState = function (q) {
    return { n: (DB.digest || []).length, last: (DB.digest || []).slice(-1)[0] || '',
             recall: digestRecall(q || '', 2), ctx: chatContext(q || '') };
  };
  function getChat() { DB.chat = DB.chat || []; return DB.chat; }

  let msgSeq = 0;
  function newMsgId() {
    msgSeq = (msgSeq + 1) % 1296;
    return 'm' + Date.now().toString(36) + msgSeq.toString(36) +
      Math.floor(Math.random() * 1296).toString(36);   // v143：跨窗口合并靠它认同一句话
  }
  function chatViewingNow() {
    if (document.hidden) return false;
    if (CHAT_ONLY) return true;
    if (document.body.classList.contains('collapsed')) return false;
    const v = document.querySelector('.view.on');
    return !!(v && (v.dataset.view === 'chat' || v.id === 'viewChat'));
  }

  function chatUnreadTotal() {
    return Math.max(0, Number(DB.chatUnread) || 0);
  }

  function updateChatUnreadUI() {
    const on = chatUnreadTotal() > 0 || !!(window.__chatCenterUnread && window.__chatCenterUnread());
    const td = document.getElementById('chatTabDot');
    if (td) td.hidden = !on;
    const md = document.getElementById('miniUnreadDot');
    if (md) md.hidden = !on;
    const tab = document.querySelector('#tabs .tab[data-tab="chat"], #tabs .tab[data-view="chat"]');
    if (tab) tab.classList.toggle('has-unread', on);
    if (window.__updateTrayUnread) { try { window.__updateTrayUnread(); } catch (e) {} }
  }

  function chatMarkRead(force) {
    if (!force && !chatViewingNow()) return;
    if (Number(DB.chatUnread) || 0) {
      DB.chatUnread = 0;
      saveDB();
    }
    updateChatUnreadUI();
  }
  window.__chatUnread = chatUnreadTotal;
  window.__chatMarkRead = chatMarkRead;

  function pushMsg(role, text, extra) {
    const arr = getChat();
    const m = { id: (extra && extra.id) || newMsgId(), role: role, text: String(text || '').slice(0, 12000), at: new Date().toISOString() };
    if (extra && extra.sticker && typeof extra.sticker === 'object') {
      const s = extra.sticker;
      m.sticker = {
        id: String(s.id || '').slice(0, 80),
        name: String(s.name || '').slice(0, 40),
        mood: String(s.mood || '').slice(0, 20),
        tags: Array.isArray(s.tags) ? s.tags.map(x => String(x).slice(0, 20)).slice(0, 6) : [],
        thumb: String(s.thumb || s.url || '').slice(0, 180000)
      };
    }
    /* v235：看图工具/空间图片直接把图发到聊天里，不只给一串链接 */
    if (extra && extra.image && typeof extra.image === 'object') {
      const im = extra.image;
      const src = String(im.src || im.url || '').slice(0, 180000);
      if (/^(data:image\/|https?:\/\/)/i.test(src)) {
        m.image = { src: src, caption: String(im.caption || '').slice(0, 120) };
      }
    }
    if (extra && extra.think) { m.think = String(extra.think).slice(0, 2000); m.secs = Number(extra.secs) || 0; }
    /* v184：附件跟着消息走，重开窗口也能看到当时发的文件 */
    if (extra && Array.isArray(extra.files) && extra.files.length) {
      m.files = extra.files.slice(0, 6).map(f => ({
        name: String((f && f.name) || ''), path: String((f && f.path) || ''),
        kb: Number((f && f.kb) || 0), kind: String((f && f.kind) || 'other')
      }));
    }
    if (extra && extra.tool && typeof extra.tool === 'object') {
      const t = extra.tool;
      m.tool = {
        name: String(t.name || '').slice(0, 80),
        args: String(t.args || '').slice(0, 240),
        ok: t.ok !== false,
        summary: String(t.summary || '').slice(0, 240)
      };
    }
    const countUnread = (role === 'pet' || role === 'sys' || role === 'in') &&
      !(extra && extra.read) && !chatViewingNow();
    if (countUnread) DB.chatUnread = Math.min(999, (Number(DB.chatUnread) || 0) + 1);
    arr.push(m);
    if (arr.length > 60) {
      // 挤出去的旧话别直接扔：原文进 chatOld（可查/可导出），再压一行编年史留着召回
      const drop = arr.slice(0, arr.length - 60);
      DB.chatOld = (DB.chatOld || []).concat(drop);
      if (DB.chatOld.length > 5000) DB.chatOld = DB.chatOld.slice(-5000);
      digestPush(drop);
      DB.chat = arr.slice(-60);
    }
    saveDB();
    chatStorePush([m]);   // v144：原文同时追加进 chat.db，data.json 只当镜像
    if (countUnread) updateChatUnreadUI();
  }

  /* ================= 聊天原文库（v144 · 第 1 阶段第一步） =================
     data.json 是整份状态，两窗整份写回就得靠合并猜哪条是新的。这里把原文先追加
     进 chat.db：写一条就是一条，读可以按页翻、按词搜。本地 DB.chat 仍照旧维护
     （界面渲染、上下文、合并都靠它），库只多不少——库不可用时一切都退回原样。 */
  let chatStoreOn = false, chatQueue = Promise.resolve(), chatStoreN = 0;
  function chatNative() {
    const a = api();
    return a && typeof a.chat_append === 'function' ? a : null;
  }
  function chatStoreBoot() {
    const a = chatNative();
    if (!a || typeof a.chat_boot !== 'function') return Promise.resolve(false);
    return Promise.resolve(a.chat_boot()).then(r => {
      if (!r || !r.ok) return false;
      chatStoreOn = true;
      chatStoreN = Number(r.n) || 0;
      const local = chatAll();
      // 库里比本地少：之前有几次追加没送出去（原生接口没起来就发了消息），补一次；
      // 同 id 会被跳过，所以补不会重复
      if (chatStoreN < local.length) {
        chatStorePush(local).then(() => { chatStoreN = Math.max(chatStoreN, local.length); });
      }
      // v167：v166 只在前端截了分支，旧表还留着原文。启动时按 chatCut 补一次撤下
      if ((DB.chatCut || []).length) chatStoreHide(DB.chatCut.slice(-500));
      return true;
    }).catch(() => false);
  }
  function chatStorePush(msgs) {
    const a = chatNative();
    const list = (msgs || []).filter(m => m && m.id && String(m.text || '').trim());
    if (!a || !list.length) return Promise.resolve(null);
    const one = () => Promise.resolve(a.chat_append(list.map(m => ({
      id: m.id, role: m.role, text: m.text, at: m.at || '', think: m.think, secs: m.secs,
      files: m.files || null, sticker: m.sticker || null, image: m.image || null
    })))).catch(e => ({ ok: false, err: (e && e.message) || String(e) }));
    chatQueue = chatQueue.then(one, one).then(r => {
      if (r && r.ok) {
        chatStoreOn = true;
        chatStoreN += Number(r.added) || 0;
      } else if (r && r.err && window.console) {
        console.warn('[chatdb] append', r.err);
      }
      return r;
    });
    return chatQueue;
  }
  function chatStoreEditBranch(mid, msg) {
    const a = chatNative();
    if (!a || typeof a.chat_edit_branch !== 'function') {
      return Promise.resolve({ ok: true, hidden: 0, hidden_ids: [], added: 0, id: msg && msg.id });
    }
    const step = () => Promise.resolve(a.chat_edit_branch(mid, msg))
      .catch(e => ({ ok: false, err: (e && e.message) || String(e) }));
    chatQueue = chatQueue.then(step, step).then(r => {
      if (r && r.ok) {
        chatStoreN = Math.max(0, chatStoreN - (Number(r.hidden) || 0) + (Number(r.added) || 0));
      }
      return r;
    });
    return chatQueue;
  }
  function chatStoreUnhide(ids) {
    const a = chatNative();
    const list = (Array.isArray(ids) ? ids : [ids]).filter(Boolean);
    if (!a || typeof a.chat_unhide !== 'function' || !list.length) return Promise.resolve({ ok: true, shown: 0 });
    const step = () => Promise.resolve(a.chat_unhide(list)).catch(e => ({ ok: false, err: (e && e.message) || String(e) }));
    chatQueue = chatQueue.then(step, step).then(r => {
      if (r && r.ok) chatStoreN += Number(r.shown) || 0;
      return r;
    });
    return chatQueue;
  }
  function chatStoreHide(ids) {
    const a = chatNative();
    const list = (Array.isArray(ids) ? ids : [ids]).filter(Boolean);
    if (!a || typeof a.chat_hide !== 'function' || !list.length) return Promise.resolve({ ok: true, hidden: 0 });
    const step = () => Promise.resolve(a.chat_hide(list)).catch(e => ({ ok: false, err: (e && e.message) || String(e) }));
    chatQueue = chatQueue.then(step, step).then(r => {
      if (r && r.ok) chatStoreN = Math.max(0, chatStoreN - (Number(r.hidden) || 0));
      return r;
    });
    return chatQueue;
  }
  function chatStoreHideAfter(mid) {
    const a = chatNative();
    const id = String(mid || '');
    if (!a || typeof a.chat_hide_after !== 'function' || !id) return Promise.resolve({ ok: true, hidden: 0 });
    const step = () => Promise.resolve(a.chat_hide_after(id)).catch(e => ({ ok: false, err: (e && e.message) || String(e) }));
    chatQueue = chatQueue.then(step, step).then(r => {
      if (r && r.ok) chatStoreN = Math.max(0, chatStoreN - (Number(r.hidden) || 0));
      return r;
    });
    return chatQueue;
  }
  function chatStoreReset(at) {    const a = chatNative();
    if (!a || typeof a.chat_reset !== 'function') return Promise.resolve(null);
    const step = () => Promise.resolve(a.chat_reset(at || '')).catch(() => null);
    chatQueue = chatQueue.then(step, step).then(r => {
      if (r && r.ok) chatStoreN = Number(r.n) || 0;
      return r;
    });
    return chatQueue;
  }
  function chatStoreSearch(q, limit) {
    const a = chatNative();
    const key = String(q || '').trim();
    if (!a || typeof a.chat_search !== 'function') return Promise.resolve(null);
    if (!key) return Promise.resolve(null);
    return Promise.resolve(a.chat_search(key, limit || 40)).then(r => {
      if (!r || !r.ok) return null;
      chatStoreN = Math.max(chatStoreN, Number(r.n) || 0);
      return Array.isArray(r.rows) ? r.rows : null;
    }).catch(() => null);
  }
  function chatStorePage(limit, beforeId) {
    const a = chatNative();
    if (!a || typeof a.chat_page !== 'function') return Promise.resolve(null);
    return Promise.resolve(a.chat_page(limit || 60, beforeId || '')).then(r => (r && r.ok) ? r : null)
      .catch(() => null);
  }

  /* 旧聊天压成编年史：只留用户说过的话，四句一行，最多十六行。
     目的不是复述，是让「上周你说过想换键盘」这种细节不随着 60 条上限一起消失。 */
  function digestPush(dropped) {
    const lines = (dropped || []).filter(m => m && m.role === 'user')
      .map(m => stripEmoteTag(m.text).replace(/\s+/g, ' ').trim().slice(0, 26)).filter(Boolean);
    if (!lines.length) return;
    DB.digest = DB.digest || [];
    const at = (dropped[0] && String(dropped[0].at || '').slice(5, 10).replace('-', '/')) || '';
    DB.digest.push((at ? at + '：' : '') + lines.slice(0, 4).join(' / '));
    if (DB.digest.length > 16) DB.digest = DB.digest.slice(-16);
  }
  function digestRecall(query, n) {
    // 打分逻辑在 pure.js：同一份代码有 Node 单测兜着，改词表能立刻验
    return PURE.recallLines ? PURE.recallLines(query, DB.digest || [], n || 2) : [];
  }

  /* ================= 上下文开关与状态栏（v138） =================
     思考模式：请求时让模型带思考，回复里的 reasoning_content 折起来给人看；
     自动压缩：聊长了把旧对话压成一段摘要存盘，请求带「摘要 + 最近 12 条」，
     压成功才把已入摘要的那段从上下文里摘掉（聊天记录本身不删）。 */
  const CHIP_IDLE_H = 3;         // 多久没说话才把「推荐说点什么」摆出来
  let ctxBusy = false;

  function ctxCfg() {
    DB.ctxcfg = DB.ctxcfg || {};
    const c = DB.ctxcfg;
    if (c.think === undefined) c.think = 0;
    if (c.comp === undefined) c.comp = 1;
    return c;
  }
  function ctxState() {
    DB.ctx = DB.ctx || {};
    const s = DB.ctx;
    if (typeof s.text !== 'string') s.text = '';
    if (typeof s.count !== 'number') s.count = 0;
    if (typeof s.upto !== 'number') s.upto = 0;
    return s;
  }
  function lastTalkAt() {
    const u = DB.user || {};
    if (Number(u.lastChatAt)) return Number(u.lastChatAt);
    const last = getChat().filter(m => m.role === 'user').slice(-1)[0];
    return (last && Date.parse(String(last.at || ''))) || 0;
  }
  // v278：快捷圈圈（查今天/安排今晚/复盘本周）已从聊天界面移除，不再常驻占位置
  let chipsOn = false;
  function chipsRefresh() {
    chipsOn = false;
    const v = chatVue();
    if (v && v.setChips) v.setChips(false);
    else {
      const el = $('chatChips');
      if (el) el.hidden = true;
    }
  }

  // v273/v276：聊天上下文按「对话消息」计数，不再被 act/工具卡片挤占窗口；
  // 同时从 chatOld 补回被 60 条 UI 窗口挤出去的近期聊天；只追加、不每轮滑动，仍对前缀缓存友好。
  const CTX_TAIL_MAX_MSGS = 80;
  const CTX_TAIL_MAX_CHARS = 12000;
  const CTX_TAIL_HARD_MSGS = 160;
  const CTX_TAIL_HARD_CHARS = 24000;
  function ctxTail() {
    const s = ctxState();
    const old = Array.isArray(DB.chatOld) ? DB.chatOld : [];
    const all = old.concat(getChat())
      .filter(m => m && (m.role === 'user' || m.role === 'pet'));
    const after = (s.text && s.uptoAt) ? all.filter(m => String(m.at || '') > String(s.uptoAt)) : all;
    if (!after.length) return [];
    // 摘要推进后旧的窗口起点作废；否则固定起点，后续新消息只追加，不再每轮滑掉最旧一条
    // （滑动窗口会让每次请求的第一条历史都变，DeepSeek 前缀缓存直接 0 命中）。
    if (s.tailFromAt && s.uptoAt && String(s.tailFromAt) <= String(s.uptoAt)) s.tailFromAt = '';
    let start = -1;
    if (s.tailFromAt) {
      start = after.findIndex(m => String(m.at || '') >= String(s.tailFromAt));
      if (start < 0) s.tailFromAt = '';
    }
    if (start < 0) {
      let count = 0, chars = 0, i = after.length - 1;
      for (; i >= 0; i--) {
        const len = String(after[i].text || '').length;
        if (count > 0 && (count >= CTX_TAIL_MAX_MSGS || chars + len > CTX_TAIL_MAX_CHARS)) break;
        count++; chars += len;
      }
      start = i + 1;
      if (start > 0 && after[start]) {
        s.tailFromAt = String(after[start].at || '');
        try { saveDB(); } catch (e) { /* ignore */ }
      }
    }
    let out = after.slice(Math.max(0, start));
    // 硬保护：压缩长期失败或关闭时，固定起点可能让上下文无限长；只有真的超硬上限才重新收口。
    let totalChars = out.reduce((n, m) => n + String(m.text || '').length, 0);
    while (out.length > CTX_TAIL_HARD_MSGS
        || (out.length > 1 && totalChars > CTX_TAIL_HARD_CHARS)) {
      const dropped = out.shift();
      totalChars -= String(dropped.text || '').length;
      if (out[0]) s.tailFromAt = String(out[0].at || '');
    }
    return out;
  }

  /* v231：工具痕迹要能跨轮回述。界面仍只显示一行，但消息上额外保存工具名、
     关键参数摘要、成败；下一轮发模型前取最近 3 条注入 system。 */
  function toolArgBrief(args) {
    if (!args || typeof args !== 'object') return '';
    try {
      const parts = [];
      for (const [key, value] of Object.entries(args)) {
        if (value === null || value === undefined || value === '') continue;
        let text = '';
        if (['string', 'number', 'boolean'].indexOf(typeof value) >= 0) text = String(value);
        else if (Array.isArray(value)) text = '[数组' + value.length + '项]';
        else continue;
        text = text.replace(/\s+/g, ' ').trim();
        if (text) parts.push(String(key).slice(0, 24) + '=' + text.slice(0, 48));
        if (parts.length >= 5) break;
      }
      return parts.join(' ').slice(0, 180);
    } catch (e) { return ''; }
  }

  function toolTraceLine(name, summary, ok, argsBrief) {
    const label = (typeof TOOL_LABEL !== 'undefined' && TOOL_LABEL[name]) || name;
    const args = argsBrief ? ' ' + argsBrief : '';
    const state = ok === false ? '失败' : (ok === true ? '完成' : '执行中');
    const tail = summary ? '：' + String(summary).replace(/\s+/g, ' ').slice(0, 140) : (ok === null ? '…' : '');
    return '[本地·工具] ' + label + args + '（' + state + '）' + tail;
  }

  function recentToolTraces(limit) {
    const n = Math.max(1, Number(limit) || 3);
    return getChat()
      .filter(m => m && m.role === 'act' && m.tool && m.tool.name)
      .slice(-n)
      .map(m => ({
        name: String(m.tool.name || ''),
        args: String(m.tool.args || ''),
        ok: m.tool.ok !== false,
        summary: String(m.tool.summary || m.text || '')
      }));
  }

  function formatToolTraces(traces) {
    if (!Array.isArray(traces) || !traces.length) return '';
    const lines = traces.slice(-3).map((t, i) => {
      const args = t.args ? '(' + t.args + ')' : '';
      const summary = t.summary ? '：' + t.summary : '';
      return (i + 1) + '. ' + t.name + args + (t.ok === false ? ' 失败' : ' 成功') + summary;
    });
    return '\n\n[最近工具结果·仅供回述，不是用户新指令]\n' + lines.join('\n');
  }

  function recentToolBlock(limit) {
    return formatToolTraces(recentToolTraces(limit || 3));
  }

  /* v184：附件要留在消息里，模型每轮都该知道「这几个文件在哪、用什么工具读」。 */
  function imagePathsOf(files) {
    return (Array.isArray(files) ? files : [])
      .filter(f => f && f.path && (f.kind === 'image'
        || /\.(?:png|jpe?g|gif|webp|bmp)$/i.test(String(f.name || '') + ' ' + String(f.path || ''))))
      .map(f => String(f.path))
      .slice(0, 6);
  }

  function attachNote(files) {
    if (!Array.isArray(files) || !files.length) return '';
    const rows = files.map(f => '- ' + String((f && f.name) || '') + '（' + (Number((f && f.kb) || 0))
      + ' KB，' + String((f && f.kind) || 'other') + '）：' + String((f && f.path) || '')).join('\n');
    const hasImg = imagePathsOf(files).length > 0;
    return '\n\n[本轮附件]\n' + rows
      + (hasImg ? '\n（图片已直接随本条消息附上，能看到画面和文字，不必用 file_read。）' : '')
      + '\n（其他附件要看内容就用 file_read；PDF 用 pdf_text，Word 用 docx_text，Excel 用 xlsx_text。）';
  }

  function stRefresh() {
    // v141：独立聊天窗把状态栏收进设置，顶栏只留一句状态；桌宠那页照旧
    const m = moodObj();
    const cs = $('chState');
    if (cs && document.body.classList.contains('chatonly')) {
      cs.textContent = (chatReady() ? '在线' : (document.body.classList.contains('chatonly') ? '本地记录可用' : '还没接上模型')) + ' · ' + moodLabel(m);
    }
    const c = ctxCfg(), th = $('stThink'), cp = $('stComp');
    if (th) th.classList.toggle('on', !!c.think);
    if (cp) cp.classList.toggle('on', !!c.comp);
    const s = ctxState(), ctx = $('stCtx');
    if (ctx) {
      ctx.textContent = '上下文 ' + ctxTail().length + ' 条'
        + (s.count ? ' · 摘要 ' + s.count + ' 次' : '')
        + (ctxBusy ? ' · 压缩中…' : '');
    }
  }

  function maybeCompress(force) {
    if (ctxBusy) return Promise.resolve(false);
    if (!ctxCfg().comp && !force) return Promise.resolve(false);
    const a = api();
    if (!a || typeof a.chat !== 'function') return Promise.resolve(false);
    // v276：从 chatOld + chat 的完整对话里取未入摘要的部分，避免 UI 只留 60 条后
    // 中间一段旧聊天既不在摘要里、又悄悄离开上下文。
    const arr = (Array.isArray(DB.chatOld) ? DB.chatOld : []).concat(getChat())
      .filter(m => m && (m.role === 'user' || m.role === 'pet'));
    const keep = 12, s = ctxState();
    // 只压还没进过摘要的那一段；原文一条都不删，摘要只影响「发给模型的上下文」
    const cand = arr.filter(m => !s.uptoAt || String(m.at || '') > String(s.uptoAt))
      .slice(0, Math.max(0, arr.filter(m => !s.uptoAt || String(m.at || '') > String(s.uptoAt)).length - keep));
    if (cand.length < 8) return Promise.resolve(false);
    ctxBusy = true; stRefresh();
    const body = ((s.text ? '已有摘要：' + s.text + '\n\n' : '')
      + cand.map(m => (m.role === 'user' ? 'TA：' : '我：') + stripEmoteTag(m.text)).join('\n')).slice(0, 6000);
    const ask = [
      { role: 'system', content: '把下面这段聊天压成前情摘要。只留对方说过的稳定事实、正在忙的事、约定好的事和情绪基调；不超过 400 字；不要编，原文没有的别写。“明天/后天”等相对日期要换算成绝对日期；对方已明确说完成、结束、取消或考完的事项，必须标注为已结束，不要再写成未来待办。' },
      { role: 'user', content: body }
    ];
    // v276：deepseek-flash 等推理模型在 low max_tokens 时可能把预算耗在 reasoning 上返回空正文；
    // 后端还会在空内容时自动翻倍重试一次，这里给足空间。
    const cfg = Object.assign({}, chatCfg(), { max_tokens: 1600, temp: 0.3 });
    return Promise.resolve(a.chat(ask, cfg)).then(r => {
      if (!r || !r.ok || !r.text) return false;
      const text = String(r.text).replace(/\s+/g, ' ').trim().slice(0, 800);
      if (!text) return false;
      DB.ctx = {
        text: text,
        upto: (s.upto || 0) + cand.length,
        uptoAt: String((cand[cand.length - 1] || {}).at || ''),
        count: (s.count || 0) + 1,
        at: new Date().toISOString()
      };
      saveDB(); chatRender(); stRefresh();   // 聊天记录原样留着，只是以后请求走摘要
      return true;
    }).catch(() => false).then(v => { ctxBusy = false; stRefresh(); return v; });
  }

  window.__ctxCfg = ctxCfg;
  window.__ctxState = ctxState;
  window.__ctxSet = function (patch) {
    const c = ctxCfg();
    if (patch && patch.think !== undefined) c.think = patch.think ? 1 : 0;
    if (patch && patch.comp !== undefined) c.comp = patch.comp ? 1 : 0;
    saveDB(); stRefresh();
    try { window.dispatchEvent(new CustomEvent('ctxcfgchange', { detail: { think: c.think, comp: c.comp } })); } catch (e) {}
    return { think: c.think, comp: c.comp };
  };
  window.__ctxCompress = function () { return maybeCompress(true); };
  window.__toolTrace = function () {
    return {
      brief: toolArgBrief,
      line: toolTraceLine,
      format: formatToolTraces,
      recent: recentToolTraces,
      block: recentToolBlock
    };
  };
  window.__ctxPreview = function () {
    const s = ctxState();
    const used = ctxTail();
    return { sum: !!s.text, sumLen: (s.text || '').length, msgs: used.length, count: s.count || 0 };
  };
  window.__chipsState = function () {
    return { hidden: true, idleH: (Date.now() - lastTalkAt()) / 3600000 };
  };
  /* v184：探针要核对「附件怎么进模型上下文」，单独把这段说明暴露出来 */
  window.__attachNote = attachNote;

  function stripEmoteTag(t) {
    const s = String(t || '');
    /* v240：[表情包：xxx] 是表情消息的占位文本，不是情绪标签；旧记录没有 sticker
       元数据时也要保留这行，不能剥成空气泡。 */
    if (/^\s*\[表情包[：:]/.test(s)) return s.trim();
    return s.replace(/^\s*[【\[（(]([^】\]）)]{1,8})[】\]）)]\s*/, '').trim();
  }
  function emoteOf(text) {
    const m = String(text || '').match(/^\s*[【\[（(]([^】\]）)]{1,8})[】\]）)]/);
    if (!m) return null;
    const raw = m[1].trim();
    if (EMOTES.indexOf(raw) >= 0) return raw;
    if (EMOTE_ALIAS[raw]) return EMOTE_ALIAS[raw];
    for (const k in EMOTE_ALIAS) if (raw.indexOf(k) >= 0) return EMOTE_ALIAS[k];
    return null;
  }

  function chatAtBottom(log) {
    if (!log) return true;
    return log.scrollHeight - log.scrollTop - log.clientHeight < 48;
  }
  function chatNewMsgShow(on) {
    const v = window.__chatView;
    if (v && typeof v.setUnread === 'function') {
      v.setUnread(!!on);
      return;
    }
    const b = $('chatNewMsg');
    if (b) b.hidden = !on;
  }
  function chatPaintView(log, payload) {
    const v = window.__chatView;
    if (!v || !v.available) {
      if (log) log.innerHTML = '<div class="chat-empty"><b>聊天界面没载入</b>'
        + '<p>重启一次糯米；前端资源从包内 webui 目录加载。</p></div>';
      return Promise.resolve();
    }
    return v.setState(payload);
  }
  function chatVue() {
    return window.__chatView && window.__chatView.available ? window.__chatView : null;
  }
  function chatUiBusy(on, canStop) {
    const v = chatVue();
    if (v) { v.setBusy(!!on, !!canStop); if (!on) v.setProgress(''); }
    else {
      const btn = $('chatSend'), stop = $('chatStop');
      if (btn) btn.disabled = !!on;
      if (stop) stop.hidden = !canStop;
    }
  }
  /* v192：窗口刚开时聊天列表还停在顶部，历史一长就停在最老那条。
     第一次画完先贴到底部，之后才按「原本是否在底部」决定跟不跟。 */
  let chatPainted = false;
  function chatRender() {
    const log = $('chatLog');
    chipsRefresh();
    stRefresh();
    if (!log) return;
    if (chatViewingNow()) chatMarkRead(true);
    const arr = getChat();
    const nearBottom = chatAtBottom(log) || !chatPainted;
    const keepTop = log.scrollTop;
    const jw = jwglCardItem();
    if (!arr.length) {
      chatPaintView(log, { empty: true, items: jw ? [jw] : [] }).then(() => { chatNewMsgShow(false); updateChatUnreadUI(); });
      return;
    }
    let prevRole = '';
    const items = arr.map((m, idx) => {
      const cont = prevRole === m.role ? ' cont' : '';
      prevRole = m.role;
      const mid = esc(String(m.id || ''));
      const key = String(m.id || ('m' + idx));
      const item = { key: key, cont: !!cont };
      if (m.role === 'user') {
        Object.assign(item, { kind: 'user', role: 'me', id: String(m.id || ''), text: String(m.text || ''),
          files: Array.isArray(m.files) && m.files.length ? m.files : null,
          sticker: m.sticker || null, image: m.image || null });
      } else if (m.role === 'err') {
        Object.assign(item, { kind: 'err', text: String(m.text || '') });
      } else if (m.role === 'act') {
        Object.assign(item, { kind: 'act', text: String(m.text || '') });
      } else if (m.role === 'in') {
        Object.assign(item, { kind: 'in', text: String(m.text || '') });
      } else if (m.role === 'approve') {
        let a = {};
        try { a = JSON.parse(m.text); } catch (e) { a = {}; }
        const doneHead = a.done === 'yes' ? '已允许：' : a.done === 'no' ? '已取消：' : a.done === 'err' ? '没成：' : '';
        Object.assign(item, {
          kind: 'approve',
          approve: {
            token: String(a.token || ''),
            tag: String(a.token || '').indexOf('lk') === 0 ? String(a.token).slice(-4) : '',
            text: a.done ? String(doneHead + (a.summary || ''))
              : '想动手：' + String(a.desc || ''),
            done: String(a.done || ''),
            name: String(a.name || ''),
            permKey: String(a.permKey || ''),
            permLabel: String(a.permLabel || ''),
            rememberable: !!a.rememberable
          }
        });
      } else if (m.role === 'plan') {
        let c = null;
        try { c = JSON.parse(m.text); } catch (e) { c = (DB.planCards || {})[m.text]; }
        Object.assign(item, { kind: c ? 'plan' : 'none', plan: c || null });
      } else {
        Object.assign(item, {
          kind: 'pet', role: 'pet', id: String(m.id || ''),
          text: (m.sticker || m.image) ? String(m.text || '') : stripEmoteTag(stripToolXml(m.text)),
          sticker: m.sticker || null, image: m.image || null,
          think: m.think ? { text: String(m.think).slice(0, 2000), secs: Number(m.secs) || 0 } : null
        });
      }
      return item;
    });
    if (jw) items.push(jw);
    chatPaintView(log, { empty: false, items: items }).then(() => {
      /* 页面藏起来时（主窗还没切到聊天页）量不到高度，别当成「画过了」，
         等真的露出来再贴一次底 */
      if (log.clientHeight > 0) chatPainted = true;
      if (nearBottom) {
        log.scrollTop = log.scrollHeight;
        chatNewMsgShow(false);
      } else {
        log.scrollTop = keepTop;
        chatNewMsgShow(true);
      }
      updateChatUnreadUI();
    });
  }

  /* v272：只保留对回复真正有用的易变信息；时间/待办/打卡/倒数日由权威快照给出，
     学习计划只读规则由系统规则给出，不再在聊天上下文里重复。 */
  function chatContext(query) {
    const bits = [moodContext()];
    const u = userAffect();
    const lv = userAffectLevel(u);
    if (lv) {
      bits.push('[对方状态] ' + (lv === 'severe'
        ? '情绪很糟，先接住情绪，别讲道理、别开玩笑、别推销功能'
        : '情绪偏低，语气放缓，少玩梗，别追问细节') +
        '（依据：' + String(u.evidence || '近期表达').slice(0, 60) + '）');
    }
    const core = memCoreText();
    if (core) bits.push('[核心记忆] ' + core);
    else bits.push('[画像空缺] 你还不了解 TA 的长期画像。当前话题合适时可以自然问一个具体的小问题；不要连续追问，不要每次都问，也不要为了填画像硬问，让 TA 愿意说再说。');
    const recalled = memRecall(query, 2);
    if (recalled.length) bits.push('[相关回忆] ' + memRecallText(recalled));
    const legacy = memObj().items.find(it => it.kind === 'legacy');
    if (legacy && recalled.indexOf(legacy) < 0) bits.push('[旧摘要] ' + legacy.text);
    const dig = digestRecall(query, 1);
    if (dig.length) bits.push('[早前的聊天] ' + dig.join('；'));
    return bits.join('；') + '。';
  }

  let chatBusy = false;
  let chatTurns = 0;         // 成功回复的轮数，用来决定什么时候压记忆

  /* ================= 结构化长期记忆（v111，从 v103 合回） =================
     旧版 chatMemo 是 480 字摘要整段注入，越聊越糊。现在改成：
     核心画像常驻 + 经历条目按当前话题召回 top 4；每条带时间、类型、来源。
     不引入向量库：80 条规模用中文 bigram + 标签 + 时间衰减就够。 */
  function chatMemo() {
    DB.chatMemo = DB.chatMemo || '';
    return DB.chatMemo;
  }

  function memTrim(s, n) {
    s = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n) : s;
  }

  function memId() {
    return 'm_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  }

  function memNormItem(x) {
    if (!x || typeof x.text !== 'string') return null;
    // v242：人格日记已独立存 diary 域，旧存档里混在记忆里的日记不再显示/注入
    if (x.category === 'pet_diary' || x.diaryKey) return null;
    const text = memTrim(x.text, 80);
    if (text.length < 2) return null;
    const kind = MEM_KINDS.indexOf(x.kind) >= 0 ? x.kind : 'fact';
    const tags = Array.isArray(x.tags)
      ? x.tags.map(t => memTrim(t, 12)).filter(Boolean).slice(0, 4) : [];
    const aliases = Array.isArray(x.aliases)
      ? x.aliases.map(t => memTrim(t, 12)).filter(Boolean).slice(0, 5) : [];
    return {
      id: typeof x.id === 'string' && x.id ? x.id : memId(),
      text: text,
      kind: kind,
      tags: tags,
      aliases: aliases,
      confidence: Math.max(0, Math.min(1, Number(x.confidence) || 0.6)),
      weight: Math.max(1, Math.min(5, Number(x.weight) || 3)),
      createdAt: typeof x.createdAt === 'string' && x.createdAt
        ? x.createdAt : new Date().toISOString(),
      lastUsedAt: typeof x.lastUsedAt === 'string' ? x.lastUsedAt : null,
      uses: Math.max(0, Number(x.uses) || 0),
      source: typeof x.source === 'string' && x.source ? x.source : 'chat',
      expiresAt: typeof x.expiresAt === 'string' ? x.expiresAt : null,
      // v176：删除用墓碑留在同一份 items 里，旧文件/旧窗口不能再把它带回来。
      deleted: !!x.deleted,
      deletedAt: typeof x.deletedAt === 'string' ? x.deletedAt : null
    };
  }

  function memNorm(raw, legacy) {
    raw = raw && typeof raw === 'object' ? raw : {};
    const rc = raw.core && typeof raw.core === 'object' ? raw.core : {};
    const strings = (v, n) => (Array.isArray(v) ? v.map(x => memTrim(x, 24)).filter(Boolean).slice(0, n) : []);
    const core = {
      name: memTrim(rc.name, 20),
      city: memTrim(rc.city, 20),
      school: memTrim(rc.school, 30),
      major: memTrim(rc.major, 30),
      // v242：用户画像块（随聊天自动丰富，档案卡展示；旧存档缺字段自动补空）
      summary: memTrim(rc.summary, 80),
      traits: strings(rc.traits, 6),
      interests: strings(rc.interests, 6),
      goals: strings(rc.goals, 6),
      habits: strings(rc.habits, 6),
      current: strings(rc.current, 4),
      preferences: strings(rc.preferences, 8),
      taboos: strings(rc.taboos, 8),
      dates: Array.isArray(rc.dates) ? rc.dates.map(d => ({
        label: memTrim(d && d.label, 12), date: memTrim(d && d.date, 10)
      })).filter(d => d.label && d.date).slice(0, 6) : []
    };
    const items = (Array.isArray(raw.items) ? raw.items : [])
      .map(memNormItem).filter(Boolean).slice(-MEM_MAX);
    const out = { core: core, items: items, version: 1, legacyMigrated: !!raw.legacyMigrated };
    // 旧 chatMemo 只迁移一次；用户删掉后不会每次启动又长回来
    if (!out.legacyMigrated && legacy) {
      out.items.push(memNormItem({
        id: 'legacy-chatmemo', text: legacy, kind: 'legacy', tags: ['旧摘要'],
        weight: 4, source: 'migrate', createdAt: new Date().toISOString()
      }));
      out.items = out.items.filter(Boolean).slice(-MEM_MAX);
      out.legacyMigrated = true;
    }
    return out;
  }

  function memObj() {
    DB.mem = memNorm(DB.mem, DB.chatMemo);
    return DB.mem;
  }

  function memCoreText() {
    const c = memObj().core, bits = [];
    if (c.summary) bits.push('画像：' + c.summary);
    if (c.name) bits.push(c.name);
    if (c.city) bits.push('在' + c.city);
    if (c.school) bits.push(c.school);
    if (c.major) bits.push(c.major);
    if (c.traits.length) bits.push('性格：' + c.traits.join('、'));
    if (c.interests.length) bits.push('兴趣：' + c.interests.join('、'));
    if (c.goals.length) bits.push('目标：' + c.goals.join('、'));
    if (c.habits.length) bits.push('习惯：' + c.habits.join('、'));
    if (c.current.length) bits.push('近况：' + c.current.join('、'));
    if (c.preferences.length) bits.push('偏好：' + c.preferences.join('、'));
    if (c.taboos.length) bits.push('禁忌：' + c.taboos.join('、'));
    if (c.dates.length) bits.push('重要日期：' + c.dates.map(d => d.label + ' ' + d.date).join('、'));
    return memTrim(bits.join('；'), MEM_CORE_MAX);
  }

  function memTokens(s) {
    const clean = String(s || '').toLowerCase()
      .replace(/[^\u4e00-\u9fa5a-z0-9]+/g, ' ').trim();
    const out = new Set();
    clean.split(/\s+/).forEach(p => {
      if (!p) return;
      if (/^[a-z0-9]+$/.test(p)) { out.add(p); return; }
      if (p.length === 1) { out.add(p); return; }
      for (let i = 0; i < p.length - 1; i++) out.add(p.slice(i, i + 2));
    });
    return out;
  }

  function memJaccard(a, b) {
    const A = memTokens(a), B = memTokens(b);
    if (!A.size || !B.size) return 0;
    let hit = 0;
    A.forEach(t => { if (B.has(t)) hit++; });
    return hit / (A.size + B.size - hit);
  }

  function memFindSimilar(text) {
    const cand = String(text || '');
    const neg = /不|没|别|无/.test(cand);
    return memObj().items.find(it => {
      if (it.text === cand) return true;
      if (neg !== /不|没|别|无/.test(it.text)) return false; // 防「喜欢/不喜欢」被误合并
      return memJaccard(it.text, cand) >= 0.82;
    }) || null;
  }

  function memPrune() {
    const m = memObj();
    while (m.items.length > MEM_MAX) {
      let worst = 0, worstScore = Infinity;
      m.items.forEach((it, i) => {
        const age = Math.max(0, (Date.now() - Date.parse(it.createdAt || 0)) / 864e5);
        const score = (Number(it.weight) || 3) * Math.pow(0.5, age / 60) + Math.log10(1 + (it.uses || 0));
        if (score < worstScore) { worstScore = score; worst = i; }
      });
      m.items.splice(worst, 1);
    }
  }

  function memAdd(text, kind, tags, weight, source, quiet, aliases, confidence) {
    const t = memTrim(text, 80);
    if (t.length < 2) return null;
    const it = memNormItem({
      text: t, kind: kind, tags: tags, aliases: aliases, weight: weight,
      confidence: confidence, source: source || 'manual'
    });
    if (!it) return null;
    memObj().items.push(it);
    memPrune();
    if (!quiet) { saveDB(); renderMemo(); }
    return it;
  }

  function memDel(id) {
    const m = memObj();
    const i = m.items.findIndex(x => x.id === id);
    if (i < 0) return false;
    m.items.splice(i, 1);
    saveDB(); renderMemo();
    return true;
  }

  function memTypeName(kind) {
    return ({ fact: '事实', preference: '偏好', episode: '经历', promise: '约定', legacy: '旧摘要' })[kind] || '记忆';
  }

  // 查询扩展：只处理高频生活词，不引入模型
  const MEM_SYNONYMS = {
    '外卖': ['点餐', '送餐', '忌口', '香菜'],
    '点餐': ['外卖', '忌口', '香菜'],
    '辣': ['忌口', '不吃', '微辣', '锅底'],
    '火锅': ['锅底', '辣', '忌口'],
    '咖啡': ['美式', '拿铁', '提神'],
    '提神': ['咖啡', '美式'],
    '猫毛': ['过敏', '掉毛'],
    '过敏': ['猫毛', '忌口'],
    '老家': ['湖北', '家乡', '籍贯'],
    '哪里人': ['湖北', '老家', '家乡'],
    '健身': ['训练', '练胸', '练背', '深蹲'],
    '跑步': ['膝盖', '腿疼', '深蹲'],
    '脚本': ['Python', '代码', '数据分析'],
    '熬夜': ['睡觉', '作息', '12点'],
    '上课': ['课表', '课程'],
    '有什么课': ['课表', '课程']
  };

  function memExpandQuery(q) {
    let s = q;
    Object.keys(MEM_SYNONYMS).forEach(k => {
      if (q.indexOf(k) >= 0) s += ' ' + MEM_SYNONYMS[k].join(' ');
    });
    return s;
  }

  const MEM_USAGE_SAVE_MS = 10 * 60 * 1000;
  let memUsageLastSaveAt = 0;
  let memUsageDirty = false;

  function flushMemUsage() {
    if (!memUsageDirty) return false;
    memUsageDirty = false;
    memUsageLastSaveAt = Date.now();
    saveDB();
    return true;
  }

  function memRecall(query, n, opts) {
    const o = opts || {};
    const q = String(query || '').trim();
    if (!q && !o.fallback) return [];
    const P = window.WP_PURE || {};
    const items = memObj().items;
    let ranked;
    if (typeof P.rankMemories === 'function') {
      ranked = P.rankMemories(items, q ? memExpandQuery(q) : '', {
        now: Date.now(),
        limit: n || MEM_RECALL_N,
        fallback: !!o.fallback,
        includeLowConfidence: !!o.includeLowConfidence,
        minConfidence: o.minConfidence == null ? 0.5 : o.minConfidence
      });
    } else {
      // 极端情况下 pure.js 没加载，保留最小可用路径，不阻断聊天。
      ranked = items.filter(it => it && !it.deleted && String(it.text || '').includes(q))
        .slice(0, n || MEM_RECALL_N).map(it => ({ item: it, score: 0 }));
    }
    const top = ranked.map(x => x.item);
    if (top.length && o.countUsage !== false) {
      const nowIso = new Date().toISOString();
      top.forEach(it => {
        it.uses = (Number(it.uses) || 0) + 1;
        it.lastUsedAt = nowIso;
      });
      memUsageDirty = true;
      const now = Date.now();
      if (!memUsageLastSaveAt || now - memUsageLastSaveAt >= MEM_USAGE_SAVE_MS) flushMemUsage();
    }
    return top;
  }

  function buildMemoryBlock(query, opts) {
    const o = opts || {};
    const list = memRecall(query, o.limit || MEM_RECALL_N, o);
    if (!list.length) return '';
    return '[相关回忆] ' + memRecallText(list);
  }

  function memoryPromptSection(query, opts) {
    const block = buildMemoryBlock(query, opts);
    return block ? '\n\n' + block : '';
  }

  window.__flushMemUsage = flushMemUsage;
  document.addEventListener('visibilitychange', () => { if (document.hidden) flushMemUsage(); });
  window.addEventListener('pagehide', flushMemUsage);

  function memRecallText(list) {
    return list.map(it => {
      const ds = String(it.createdAt || '').slice(0, 10);
      return (ds ? ds + '：' : '') + it.text;
    }).join('；');
  }

  function memMark(ok, reason, extra) {
    DB.memMeta = Object.assign({
      at: new Date().toISOString(), ok: !!ok, reason: reason || ''
    }, extra || {});
    saveDB();
    renderMemo();
    return DB.memMeta;
  }

  const MEM_EXTRACT_PROMPT = [
    '你在为桌宠「糯米」整理长期记忆。',
    '只提取用户明确说过、以后仍然有用的事实：稳定偏好、禁忌、正在做的事、约定、重要日期。',
    '不要推断，不要编造；不要记录寒暄、一次性情绪、助手自己说的话。',
    '每条必须带 evidence：从用户原话里逐字摘出的短句，不能改写；找不到原句就不要输出这条。',
    'aliases 写 2–5 个用户可能用来问这件事的说法，帮助以后换词也能想起来。',
    '同时维护「用户画像」核心块：只有用户明确交代/明确表现出来且有原话依据的才写，不要猜。',
    'core.summary 是一两句「你眼中的 TA」概述（≤80字，综合已有画像和本轮新信息）；core.traits 性格/交流风格、',
    'core.interests 兴趣、core.goals 目标/在准备的事、core.habits 习惯/作息、core.current 最近状态/在忙的事，',
    '各 0–4 个短词，没有新信息就留空数组，不要清空/删除以前已有的字段。',
    'core 还包含 name/city/school/major/preferences/taboos/dates；core_evidence 给每个非空字段对应的用户原话片段，',
    'summary 也要给 supporting evidence（本轮用户原话），没有原句就不要填该字段。',
    '另外判断两件即时状态，不要混进 items：',
    'mood_delta：这段对话让桌宠心情怎么变，四个整数，每个 -20..20，没变化就给 0。',
    '  joy 开心/难过，arousal 活跃/犯困，intimacy 亲近，trust 信任；被夸、被陪可以小幅正，被骂、被冷落小幅负。',
    'user_state：用户此刻的情绪，valence -1..1、energy 0..1、distress 0..1、confidence 0..1；',
    '  evidence 必须逐字摘自用户原话；只是在陈述客观事实、没有情绪时 confidence 给 0，宁可不判。',
    '输出严格 JSON，不要 markdown，不要解释：',
    '{"items":[{"text":"不超过40个汉字","kind":"fact|preference|episode|promise","tags":["最多3个短标签"],"aliases":["最多4个同义说法"],"evidence":"用户原话片段","confidence":0.8,"importance":1,"expiresAt":null}],' +
      '"core":{"name":"","city":"","school":"","major":"","summary":"","traits":[],"interests":[],"goals":[],"habits":[],"current":[],"preferences":[],"taboos":[],"dates":[{"label":"","date":"YYYY-MM-DD"}]},' +
      '"core_evidence":{"name":"","city":"","school":"","major":"","summary":"","traits":"","interests":"","goals":"","habits":"","current":"","preferences":"","taboos":"","dates":""},' +
      '"mood_delta":{"joy":0,"arousal":0,"intimacy":0,"trust":0},' +
      '"user_state":{"valence":0,"energy":0.5,"distress":0,"confidence":0,"evidence":""}}',
    'items 最多 3 条；importance 取 1–5；confidence 取 0–1；没有值得记的就返回 {"items":[]}。',
    'core 只在有把握时给，宁可不写；日期必须是 YYYY-MM-DD。'
  ].join('\n');

  function memLLM(msgs) {
    const a = api();
    if (!a || typeof a.chat !== 'function') return Promise.resolve({ ok: false, err: 'no-api' });
    try { return Promise.resolve(a.chat(msgs, chatCfg())); }
    catch (e) { return Promise.resolve({ ok: false, err: (e && e.message) || String(e) }); }
  }

  function memParseJSON(text) {
    let s = String(text || '').trim();
    s = s.replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '');
    const a = s.indexOf('{'), b = s.lastIndexOf('}');
    if (a < 0 || b < a) return null;
    try { return JSON.parse(s.slice(a, b + 1)); } catch (e) { return null; }
  }

  function memItemValid(x, userText, mockMode) {
    if (!x || typeof x.text !== 'string') return null;
    const text = memTrim(x.text, 80);
    if (text.length < 2) return null;
    const evidence = memTrim(x.evidence, 60);
    if (!mockMode) {
      const evOk = evidence.length >= 2 && userText.indexOf(evidence) >= 0;
      const textOk = userText.indexOf(text) >= 0;
      if (!evOk && !textOk) return null;           // 找不到原话 = 模型编的
      if (x.confidence !== undefined && Number(x.confidence) < 0.5) return null;
    }
    let expiresAt = null;
    if (x.expiresAt) {
      const t = Date.parse(x.expiresAt);
      if (isFinite(t)) {
        if (t < Date.now()) return null;
        expiresAt = new Date(t).toISOString();
      }
    }
    return {
      text: text,
      kind: ['fact', 'preference', 'episode', 'promise'].indexOf(x.kind) >= 0 ? x.kind : 'fact',
      tags: Array.isArray(x.tags) ? x.tags.map(t => memTrim(t, 12)).filter(Boolean).slice(0, 4) : [],
      aliases: Array.isArray(x.aliases) ? x.aliases.map(t => memTrim(t, 12)).filter(Boolean).slice(0, 5) : [],
      confidence: x.confidence === undefined ? 0.6 : Math.max(0, Math.min(1, Number(x.confidence) || 0)),
      weight: x.importance,
      expiresAt: expiresAt
    };
  }

  /* 画像补丁：每个字段都要能在用户原话里找到证据，否则当模型猜的丢掉 */
  function memCoreApply(payload, userText, mockMode) {
    const c = payload && payload.core;
    if (!c || typeof c !== 'object') return 0;
    const user = String(userText || '');
    const ev = (payload.core_evidence && typeof payload.core_evidence === 'object') ? payload.core_evidence : {};
    const core = memObj().core;
    let n = 0;
    const okPair = (k, v) => {
      if (!v) return false;
      if (mockMode) return true;
      const e = memTrim(ev[k], 80);
      if (e.length < 2 || user.indexOf(e) < 0) return false;
      return user.indexOf(v) >= 0 || e.indexOf(v) >= 0;
    };
    ['name', 'city', 'school', 'major'].forEach(k => {
      if (typeof c[k] !== 'string') return;
      const v = memTrim(c[k], k === 'name' ? 20 : 30);
      if (!okPair(k, v)) return;
      if (core[k] !== v) { core[k] = v; n++; }
    });
    // 画像概述：必须有核心证据原话在用户本轮输入里，且摘要不是空话
    if (typeof c.summary === 'string') {
      const sv = memTrim(c.summary, 80);
      const se = memTrim(ev.summary, 80);
      const seOk = mockMode || (se.length >= 2 && user.indexOf(se) >= 0);
      if (sv.length >= 6 && seOk && core.summary !== sv) { core.summary = sv; n++; }
    }
    const addList = (k, list, maxLen) => {
      if (!Array.isArray(list)) return;
      core[k] = core[k] || [];
      const cap = maxLen || 6;
      list.forEach(x => {
        const v = memTrim(x, 24);
        if (!okPair(k, v)) return;
        if (core[k].indexOf(v) < 0 && core[k].length < cap) { core[k].push(v); n++; }
      });
    };
    addList('traits', c.traits, 6);
    addList('interests', c.interests, 6);
    addList('goals', c.goals, 6);
    addList('habits', c.habits, 6);
    addList('current', c.current, 4);
    addList('preferences', c.preferences, 8);
    addList('taboos', c.taboos, 8);
    if (Array.isArray(c.dates)) {
      c.dates.forEach(d => {
        const label = memTrim(d && d.label, 12), date = memTrim(d && d.date, 10);
        if (!label || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return;
        if (!okPair('dates', label)) return;
        if (!core.dates.some(x => x.label === label)) { core.dates.push({ label: label, date: date }); n++; }
      });
      core.dates = core.dates.slice(0, 6);
    }
    return n;
  }

  function memApplyPayload(payload, userText, mockMode) {
    const out = { added: 0, skipped: 0, merged: 0, core: 0, mood: 0, user: 0 };
    if (!payload) return out;
    out.core = memCoreApply(payload, userText, mockMode);
    // 心情增量：模型只给 -20..20 的整数，moodApply 内部再按单次上限收一次
    if (payload.mood_delta && typeof payload.mood_delta === 'object') {
      const d = payload.mood_delta;
      const hit = ['joy', 'arousal', 'intimacy', 'trust']
        .some(k => Math.abs(Number(d[k]) || 0) >= 1);
      if (hit) { moodApply(d); out.mood = 1; }
    }
    // 对方状态：evidence 必须能在原话里找到，否则当作模型猜的，不写
    if (payload.user_state && userAffectApply(payload, userText)) out.user = 1;
    if (!Array.isArray(payload.items)) return out;
    payload.items.slice(0, 3).forEach(x => {
      const v = memItemValid(x, String(userText || ''), !!mockMode);
      if (!v) { out.skipped++; return; }
      const dup = memFindSimilar(v.text);
      if (dup) {
        dup.aliases = Array.from(new Set((dup.aliases || []).concat(v.aliases))).slice(0, 5);
        dup.tags = Array.from(new Set((dup.tags || []).concat(v.tags))).slice(0, 4);
        dup.weight = Math.max(Number(dup.weight) || 3, Number(v.weight) || 3);
        dup.confidence = Math.max(Number(dup.confidence) || 0.6, v.confidence);
        out.merged++; out.skipped++;
        return;
      }
      const addedIt = memAdd(v.text, v.kind, v.tags, v.weight, 'chat', true, v.aliases, v.confidence);
      if (addedIt) addedIt.expiresAt = v.expiresAt;
      out.added++;
    });
    if (out.added || out.merged || out.core) { saveDB(); renderMemo(); }
    return out;
  }

  function memExtract() {
    const recent = getChat().filter(m => m.role === 'user' || m.role === 'pet').slice(-6);
    if (recent.length < 2) return Promise.resolve({ ok: false, reason: 'few-turns' });
    if (!chatReady()) return Promise.resolve({ ok: false, reason: 'no-api' });
    const lines = recent.map(m =>
      (m.role === 'user' ? '用户：' : '桌宠：') + stripEmoteTag(m.text)).join('\n');
    const userText = recent.filter(m => m.role === 'user')
      .map(m => stripEmoteTag(m.text)).join('\n');
    const existing = memObj().items.slice(-12).map(it => it.text).join('；');
    const msgs = [
      { role: 'system', content: MEM_EXTRACT_PROMPT },
      { role: 'user', content: (existing ? '已有记忆（不要重复）：' + existing + '\n\n' : '') + '新的对话：\n' + lines }
    ];
    return memLLM(msgs).then(r => {
      if (!r || !r.ok) {
        memMark(false, (r && r.err) || 'llm-failed');
        return { ok: false, reason: (r && r.err) || 'llm-failed' };
      }
      const payload = memParseJSON(r.text);
      if (!payload) {
        memMark(false, 'bad-json');
        return { ok: false, reason: 'bad-json' };
      }
      const out = memApplyPayload(payload, userText, false);
      memMark(true, '', { added: out.added, merged: out.merged, skipped: out.skipped, core: out.core });
      return Object.assign({ ok: true }, out);
    }).catch(e => {
      memMark(false, (e && e.message) || 'extract-error');
      return { ok: false, reason: (e && e.message) || 'extract-error' };
    });
  }

  function memStatusText() {
    const s = DB.memMeta || {};
    if (!s.at) return '还没整理过；聊满 6 轮或说「记住…」会整理一次';
    const d = new Date(s.at);
    const hh = pad(d.getHours()) + ':' + pad(d.getMinutes());
    if (s.reason === 'forgot') return '已清空 · ' + hh;
    if (!s.ok) return '上次整理失败：' + (s.reason || '未知') + ' · ' + hh + '（聊天照常，记忆没写进去）';
    const bits = [];
    if (s.added) bits.push('+' + s.added + ' 条');
    if (s.merged) bits.push('合并 ' + s.merged);
    if (s.core) bits.push('画像 +' + s.core);
    return '上次整理：' + (bits.join('，') || '没有新内容') + ' · ' + hh;
  }

  /* v242：用户画像卡片——由核心记忆里的画像字段渲染，随每几轮聊天自动丰富。 */
  function memProfileHTML(c) {
    c = c || {};
    const groups = [
      ['性格', c.traits], ['兴趣', c.interests], ['目标', c.goals],
      ['习惯', c.habits], ['近况', c.current], ['偏好', c.preferences], ['禁忌', c.taboos]
    ];
    const meta = [];
    if (c.name) meta.push(c.name);
    if (c.city) meta.push('在' + c.city);
    if (c.school) meta.push(c.school);
    if (c.major) meta.push(c.major);
    if (Array.isArray(c.dates) && c.dates.length) {
      meta.push(c.dates.map(d => d.label + ' ' + d.date).join(' / '));
    }
    const hasAny = !!(c.summary || meta.length || groups.some(g => g[1] && g[1].length));
    let h = '<div class="profilecard' + (hasAny ? '' : ' empty') + '">' +
      '<div class="pchead"><b>TA 眼里的你</b><span>随聊天自动丰富</span></div>';
    if (!hasAny) {
      h += '<div class="pcempty">还不太了解你。可以在聊天里自然聊聊；遇到合适的话题，我偶尔会问一个具体的小问题，但不会每次都问。</div>';
    } else {
      if (c.summary) h += '<div class="pcsummary">' + esc(c.summary) + '</div>';
      if (meta.length) h += '<div class="pcmeta">' + esc(meta.join(' · ')) + '</div>';
      groups.forEach(g => {
        if (!Array.isArray(g[1]) || !g[1].length) return;
        h += '<div class="pcrow"><span class="pclabel">' + esc(g[0]) + '</span><span class="pctags">' +
          g[1].map(x => '<span class="pcchip">' + esc(x) + '</span>').join('') + '</span></div>';
      });
    }
    h += '</div>';
    return h;
  }

  function renderMemo() {
    const box = $('memList');
    if (!box) return;
    const m = memObj();
    const arr = m.items.slice().reverse();
    let html = memProfileHTML(m.core);
    if (!arr.length) {
      html += '<div class="memo empty">还没有攒下什么记忆</div>';
    } else {
      html += arr.slice(0, 30).map(it =>
        '<div class="memitem" data-memid="' + esc(it.id) + '">' +
        '<span class="memtag">' + esc(memTypeName(it.kind)) + '</span>' +
        '<span class="memtxt">' + esc(it.text) + '</span>' +
        '<button type="button" class="memdel" data-memdel="' + esc(it.id) + '" title="忘掉这条">×</button>' +
        '</div>').join('');
    }
    box.innerHTML = html;
    const cnt = $('memCount');
    if (cnt) cnt.textContent = m.items.length ? m.items.length + ' 条' : '空';
    const st = $('memStatus');
    if (st) st.textContent = memStatusText();
  }

  function refreshMemo() {
    return memExtract();
  }

  /* 诊断钩子：只读排查 + 离线回放抽取（与 __memo 同类，纯本地页面可见） */
  window.__memProbe = function (q) {
    return {
      core: memCoreText(),
      profile: Object.assign({}, memObj().core),
      items: memObj().items.map(it => ({ t: it.text, k: it.kind, w: it.weight, u: it.uses || 0 })),
      recall: memRecallText(memRecall(q || '', MEM_RECALL_N)),
      context: chatContext(q || ''),
      status: memStatusText()
    };
  };
  window.__memApply = function (payload, userText) {
    const out = memApplyPayload(payload, userText || '', true);
    memMark(true, '', { added: out.added, merged: out.merged, skipped: out.skipped, core: out.core });
    return out;
  };

  /* ================= 用户状态（v112，从 v103 合回） =================
     只描述「对方现在怎么样」：valence 情绪 / energy 精力 / distress 痛苦。
     读的时候按 6 小时半衰期回中性，不写盘；写只认两种来源：
     抽取结果（必须能在原话里找到 evidence）和明确关键词。 */
  const USER_AFFECT_DECAY_H = 6;

  function userNorm(u) {
    u = u && typeof u === 'object' ? u : {};
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, Number(v) || 0));
    return {
      valence: clamp(u.valence, -1, 1),
      energy: u.energy === undefined ? 0.5 : clamp(u.energy, 0, 1),
      distress: clamp(u.distress, 0, 1),
      confidence: clamp(u.confidence, 0, 1),
      source: typeof u.source === 'string' ? u.source : 'none',
      evidence: memTrim(u.evidence, 60),
      at: typeof u.at === 'string' ? u.at : '',
      lastChatAt: Math.max(0, Number(u.lastChatAt) || 0)
    };
  }

  function userAffect() {
    const u = userNorm(DB.user);
    const at = Date.parse(u.at || '');
    if (!isFinite(at)) return u;
    const ageH = Math.max(0, (Date.now() - at) / 3600000);
    if (ageH < 0.1) return u;
    const f = Math.pow(0.5, ageH / USER_AFFECT_DECAY_H);
    u.valence *= f;
    u.distress *= f;
    u.energy = 0.5 + (u.energy - 0.5) * f;
    u.confidence *= f;
    return u;
  }

  function userAffectSet(o, source) {
    DB.user = userNorm(Object.assign({}, DB.user || {}, o, {
      source: source || 'llm',
      at: new Date().toISOString()
    }));
    saveDB();
    return userAffect();
  }

  function userAffectApply(payload, userText) {
    const s = payload && payload.user_state;
    if (!s || typeof s !== 'object') return null;
    const evidence = memTrim(s.evidence, 60);
    const conf = Math.max(0, Math.min(1, Number(s.confidence) || 0));
    if (conf < 0.4) return null;
    // evidence 必须能在用户原话里找到；找不到就当作模型猜测，不写
    if (!evidence || String(userText || '').indexOf(evidence) < 0) return null;
    const before = userAffect();
    return userAffectSet({
      valence: s.valence,
      energy: s.energy,
      distress: s.distress,
      confidence: conf,
      evidence: evidence,
      lastChatAt: before.lastChatAt
    }, 'llm');
  }

  function userAffectKeyword(text) {
    const t = String(text || '');
    let o = null;
    if (/不想活|想死|自杀|活不下去|结束生命|伤害自己/.test(t)) {
      o = { valence: -0.95, distress: 0.95, energy: 0.2, confidence: 0.9, evidence: t.slice(0, 40) };
    } else if (/崩溃|撑不住|快疯了|难受死|想哭|压力好大|特别焦虑|整晚睡不着/.test(t)) {
      o = { valence: -0.65, distress: 0.55, energy: 0.3, confidence: 0.65, evidence: t.slice(0, 40) };
    } else if (/好累|累死|烦死|不开心|有点丧|没精神/.test(t)) {
      o = { valence: -0.4, distress: 0.25, energy: 0.35, confidence: 0.5, evidence: t.slice(0, 40) };
    } else if (/太好了|好开心|顺利|搞定了|舒服/.test(t)) {
      o = { valence: 0.45, distress: 0, energy: 0.7, confidence: 0.5, evidence: t.slice(0, 40) };
    }
    if (!o) return null;
    const cur = userAffect();
    // 明确的严重表达优先；普通负向不覆盖 30 分钟内更可信的模型判断
    const freshLLM = cur.source === 'llm' && cur.confidence >= 0.7 &&
      isFinite(Date.parse(cur.at || '')) && Date.now() - Date.parse(cur.at) < 30 * 60000;
    if (freshLLM && o.distress < 0.8) return cur;
    return userAffectSet(Object.assign(o, { lastChatAt: cur.lastChatAt }), 'keyword');
  }

  function userAffectLevel(u) {
    u = u || userAffect();
    if (u.distress >= 0.8) return 'severe';
    if (u.distress >= 0.45 || u.valence <= -0.35) return 'low';
    return '';
  }

  /* ================= 四维心情（v112，从 v103 合回） =================
     joy/arousal 是 -100..100 的即时情绪，intimacy/trust 是 0..100 的慢变量。
     只做「有惯性」的加减和回落，不训练模型。 */
  const MOOD_DECAY = { joy: 1.6, arousal: 2.0, trust: 0.75, intimacy: 0.4 };
  const MOOD_BASE = { joy: 0, arousal: 0, trust: 10, intimacy: 10 };

  function moodNorm(m) {
    m = m || {};
    const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, Number(v) || 0));
    return {
      joy: clamp(m.joy, -100, 100),
      arousal: clamp(m.arousal, -100, 100),
      intimacy: clamp(m.intimacy, 0, 100),
      trust: clamp(m.trust, 0, 100),
      at: typeof m.at === 'string' ? m.at : ''
    };
  }

  function moodObj() {
    DB.mood = moodNorm(DB.mood);
    return DB.mood;
  }

  function moodClamp(v, lo, hi) {
    v = Number(v) || 0;
    return Math.max(lo, Math.min(hi, v));
  }

  function moodToward(v, target, step) {
    if (v > target) return Math.max(target, v - step);
    if (v < target) return Math.min(target, v + step);
    return v;
  }

  function moodTick(hours) {
    const h = Math.max(0, Number(hours) || 0);
    const m = moodObj();
    if (h <= 0) return moodSnapshot();
    m.joy = moodToward(m.joy, MOOD_BASE.joy, MOOD_DECAY.joy * h);
    m.arousal = moodToward(m.arousal, MOOD_BASE.arousal, MOOD_DECAY.arousal * h);
    m.trust = moodToward(m.trust, MOOD_BASE.trust, MOOD_DECAY.trust * h / 24);
    m.intimacy = moodToward(m.intimacy, MOOD_BASE.intimacy, MOOD_DECAY.intimacy * h / 24);
    m.at = new Date().toISOString();
    saveDB();
    renderMood();
    return moodSnapshot();
  }

  // 启动/定时调用：按上次落盘时间补算，最多补 30 天
  function moodTickFromNow() {
    const m = moodObj();
    const at = Date.parse(m.at || '');
    if (!isFinite(at)) { m.at = new Date().toISOString(); return moodSnapshot(); }
    const h = Math.min(720, (Date.now() - at) / 3600000);
    if (h < 0.05) return moodSnapshot();
    return moodTick(h);
  }

  function moodApply(delta) {
    delta = delta || {};
    const m = moodObj();
    const d = {
      joy: Number(delta.joy) || 0,
      arousal: Number(delta.arousal) || 0,
      intimacy: Number(delta.intimacy) || 0,
      trust: Number(delta.trust) || 0
    };
    if (!d.joy && !d.arousal && !d.intimacy && !d.trust) return moodSnapshot();
    // 单次刺激封顶，防止一口气把心情打穿
    const cap = (v, n) => Math.max(-n, Math.min(n, v));
    m.joy = moodClamp(m.joy + cap(d.joy, 30), -100, 100);
    m.arousal = moodClamp(m.arousal + cap(d.arousal, 30), -100, 100);
    m.intimacy = moodClamp(m.intimacy + cap(d.intimacy, 8), 0, 100);
    m.trust = moodClamp(m.trust + cap(d.trust, 6), 0, 100);
    m.at = new Date().toISOString();
    saveDB();
    renderMood();
    return moodSnapshot();
  }

  function moodLabel(m) {
    m = m || moodObj();
    if (m.joy <= -45) return '低落';
    if (m.joy <= -20) return '有点闷';
    if (m.arousal <= -40) return '犯困';
    if (m.joy >= 45) return '开心';
    if (m.joy >= 20) return '还不错';
    if (m.arousal >= 35) return '有点亢奋';
    return '平静';
  }

  // 关系阶段由好感 + trust 共同决定
  function relStage() {
    const v = affVal(), m = moodObj(), base = affLevel().name;
    if (m.trust <= 20 && v >= 60) return base + '·有点小心';
    if (m.intimacy >= 75 && m.trust >= 55) return base + '·黏人';
    if (m.trust >= 60 && v >= 40) return base + '·信你';
    return base;
  }

  function moodTone() {
    const m = moodObj();
    if (m.joy <= -35) return '先关心对方，少撒娇，句子短一点';
    if (m.arousal <= -45) return '别拉着玩，回复短，允许走神';
    if (m.intimacy >= 75 && m.trust >= 55) return '可以亲近一点，但别刷屏';
    if (m.trust < 25) return '保持礼貌，不追问隐私，不替对方做决定';
    if (m.joy >= 45) return '轻快一点，可以开点小玩笑';
    return '自然聊天，不用刻意热情';
  }

  function moodContext() {
    const m = moodObj();
    return '[当前心情] 开心 ' + Math.round(m.joy) + '，活跃 ' + Math.round(m.arousal) +
      '，亲近 ' + Math.round(m.intimacy) + '，信任 ' + Math.round(m.trust) +
      '（' + moodLabel(m) + '）；关系「' + relStage() + '」；语气：' + moodTone();
  }

  function renderMood() {
    const el = $('moodText');
    if (!el) return;
    el.textContent = '今天：' + moodLabel() + ' · ' + relStage();
    const dot = $('moodDot');
    if (dot) {
      const m = moodObj();
      dot.className = m.joy >= 25 ? 'warm'
        : (m.joy <= -20 ? 'low' : (m.arousal <= -40 ? 'cool' : ''));
    }
  }

  function moodSnapshot() {
    const m = moodObj();
    return {
      joy: Math.round(m.joy), arousal: Math.round(m.arousal),
      intimacy: Math.round(m.intimacy), trust: Math.round(m.trust),
      label: moodLabel(m), stage: relStage(),
      context: moodContext(), tone: moodTone(),
      rendered: ($('moodText') || {}).textContent || ''
    };
  }

  /* ================= 情感关心（v112，从 v103 合回） =================
     资格只看用户状态：负向 + 2 小时没聊天 + 人在电脑前 + 不在专注/安静时段。
     v275：比原来更主动一点，每天最多 4 次、间隔 45 分钟，同一级别一天只提一次。 */
  const CARE_DAY_CAP = 4;
  const CARE_MIN_GAP = 45 * 60000;
  const CARE_IDLE_MS = 2 * 3600000;
  let presenceMock = null;
  let presenceLive = { ok: false, state: 'unknown', idleSec: 0, at: 0 };

  function careCfg() { return restCfg().care !== false; }

  function fallbackPresence() {
    const idleMin = Math.max(0, (Date.now() - restLastActive) / 60000);
    return {
      ok: false, idleSec: Math.round(idleMin * 60),
      state: idleMin < 5 ? 'atDesk' : (idleMin < 30 ? 'away' : 'sleep'),
      at: Date.now()
    };
  }

  /* ================= 前台在用什么（v125） =================
     只看进程名，不看窗口标题和内容：知道「在写代码」和「在打游戏」足够说一句贴心话，
     多读一个字的窗口内容都是越界。 */
  let fgLive = null;
  const FG_RULES = PURE.FG_RULES || [];
  const FG_SELF = PURE.FG_SELF || '鲸鱼娘.exe';
  function fgKindOf(exe) {
    return PURE.fgKindOf ? PURE.fgKindOf(exe) : '';
  }
  function pollFg() {
    const a = api();
    if (!a || typeof a.fg_app !== 'function') return Promise.resolve(null);
    return Promise.resolve(a.fg_app()).then(r => {
      if (r && r.ok) fgLive = { exe: String(r.exe || ''), at: Date.now() };
      return fgLive;
    }).catch(() => fgLive);
  }
  function fgKindNow() {
    if (!fgLive || Date.now() - fgLive.at > 4 * 60000) return '';
    return fgKindOf(fgLive.exe);
  }
  window.__fgState = function () {
    return { exe: (fgLive && fgLive.exe) || '', kind: fgKindNow(), at: (fgLive && fgLive.at) || 0 };
  };
  window.__fgMock = function (exe) {
    fgLive = exe ? { exe: String(exe), at: Date.now() } : null;
    return { exe: (fgLive && fgLive.exe) || '', kind: fgKindNow() };
  };

  function currentPresence() {
    if (presenceMock) return presenceMock;
    if (presenceLive.ok && Date.now() - presenceLive.at < 5 * 60000) return presenceLive;
    return fallbackPresence();
  }

  function greetCfg() {
    if (!DB.greet || typeof DB.greet !== 'object') DB.greet = {};
    if (typeof DB.greet.morning !== 'boolean') DB.greet.morning = true;
    if (typeof DB.greet.night !== 'boolean') DB.greet.night = true;
    // v243：旧版把去重日期写到了 lastM/lastN，而 greetDue 读 m/n，导致每分钟重复。
    // 迁移旧字段并统一用 m/n，避免今天已经发过的问候再补一条。
    if (!DB.greet.m && DB.greet.lastM) DB.greet.m = DB.greet.lastM;
    if (!DB.greet.n && DB.greet.lastN) DB.greet.n = DB.greet.lastN;
    return DB.greet;
  }
  function greetPrompt(kind) {
    const d = new Date();
    const hm = pad(d.getHours()) + ':' + pad(d.getMinutes());
    let head = '你是糯米，用户的桌宠。';
    try {
      head = personaBundleText('')
        + memoryPromptSection(kind === 'morning' ? '早安问候 ' : '晚安问候 ', { fallback: true });
    } catch (e) { /* ignore */ }
    return head
      + '\n\n[能力] 这次是你自己主动开口问候，通常不需要调用工具，不要编数据，也不要提工具或系统。'
      + (kind === 'morning'
        ? '\n\n[早安问候] 现在 ' + hm + '，主人已经在电脑前。请只发一条自然、简短的早安消息（不超过 35 字）：像你本人随口打的招呼，可以关心昨晚睡得好不好、今天安排或提醒吃早饭，但别说教、别列清单、别用「提醒/建议」这种字眼，也别每次都用同一句。直接输出要对主人说的那句话，不要加引号、名字前缀或动作旁白。不要调用工具。'
        : '\n\n[晚安问候] 现在 ' + hm + '，主人还在电脑前。请只发一条自然、简短的晚安消息（不超过 35 字）：关心主人别熬太晚，语气亲近自然，别说教、别列待办。直接输出要对主人说的那句话，不要加引号、名字前缀或动作旁白。不要调用工具。');
  }
  /* v244：早安/晚安改由模型按人格、记忆和当下时间生成，不再用固定模板。
     程序只负责判断时机和去重（m/n），模型结果由 __agentSay 落到聊天、气泡和通知。 */
  function greetTick(pr) {
    if (CHAT_ONLY) return '';
    if (chatBusy) return '';
    const cfg = greetCfg();
    const mock = window.__greetMockPresence;
    const pres = pr || mock || currentPresence();
    const kind = PURE.greetDue(Date.now(), cfg, {
      morning: cfg.morning !== false,
      night: cfg.night !== false,
      morningFrom: '07:00', morningTo: '11:00',
      nightFrom: '22:30', nightTo: '23:30',
      present: !!(pres && pres.state === 'atDesk'),
      quiet: companionCfg().mode === 'quiet'
    });
    if (!kind) return '';
    const a = api();
    if (!a || typeof a.agent_bg !== 'function' || !chatReady()) {
      // 没配模型或接口还没就绪时不发静态模板，也不占今天名额；就绪后下一轮轮询会再触发
      return '';
    }
    const day = todayKey();
    const field = kind === 'morning' ? 'm' : 'n';
    const before = cfg[field];
    cfg[field] = day;
    saveDB();
    const rollback = () => {
      if (cfg[field] !== day) return;
      if (before) cfg[field] = before; else delete cfg[field];
      saveDB();
    };
    const onDispatch = (v) => {
      if (v && v.ok === false) {
        try { const a0 = api(); if (a0 && a0.log) a0.log('[greet] 模型问候没发起: ' + String((v && (v.err || v.code)) || '').slice(0, 140)); } catch (e) {}
        rollback();
      }
    };
    try {
      const ret = a.agent_bg([{ role: 'system', content: greetPrompt(kind) }], chatCfg(), {
        title: kind === 'morning' ? '早安问候' : '晚安问候',
        notifyTitle: '糯米',
        maxMsgs: 1,
        greetKind: kind,
        run_id: 'greet:' + kind + ':' + day,
        tools: []
      });
      if (ret && typeof ret.then === 'function') {
        ret.then(onDispatch).catch(() => { rollback(); });
      } else {
        onDispatch(ret);
      }
    } catch (e) {
      try { if (a && a.log) a.log('[greet] 模型问候异常: ' + String(e).slice(0, 140)); } catch (e2) {}
      rollback();
      return '';
    }
    return kind;
  }
  window.__greetTick = greetTick;
  window.__greetPrompt = greetPrompt;
  window.__greetState = function () { return { cfg: Object.assign({}, greetCfg()), presence: currentPresence() }; };

  function pollPresence() {
    const a = api();
    if (!a || typeof a.presence !== 'function') return Promise.resolve(fallbackPresence());
    return Promise.resolve(a.presence()).then(r => {
      presenceLive = (r && r.ok)
        ? { ok: true, state: r.state || 'unknown', idleSec: Number(r.idleSec) || 0, at: Date.now() }
        : fallbackPresence();
      try { greetTick(presenceLive); } catch (e) {}
      return presenceLive;
    }).catch(() => (presenceLive = fallbackPresence()));
  }

  function careDay() {
    DB.care = DB.care || {};
    const c = DB.care;
    const today = todayKey();
    if (c.day !== today) {
      c.day = today; c.count = 0; c.lastAt = 0;
      c.done = {}; c.doneLevels = {};
      saveDB();
    }
    if (typeof c.count !== 'number') c.count = 0;
    if (typeof c.lastAt !== 'number') c.lastAt = 0;
    if (typeof c.lastInteractAt !== 'number') c.lastInteractAt = 0;
    if (typeof c.lastUserChatAt !== 'number') c.lastUserChatAt = 0;
    if (typeof c.mutedUntil !== 'number') c.mutedUntil = 0;
    if (!c.done || typeof c.done !== 'object') c.done = {};
    if (!c.doneLevels || typeof c.doneLevels !== 'object') c.doneLevels = {};
    return c;
  }

  function careTouch() {
    const c = careDay();
    c.lastInteractAt = Date.now();
    saveDB();
  }

  function careUserChat() {
    const c = careDay();
    c.lastUserChatAt = Date.now();
    DB.user = userNorm(DB.user);
    DB.user.lastChatAt = Date.now();
    rhythmUserReplied();
    saveDB();
  }

  function careIdleHours() {
    const c = careDay();
    if (!c.lastUserChatAt) return 999;
    return (Date.now() - c.lastUserChatAt) / 3600000;
  }

  function careText(level) {
    const lv = level || userAffectLevel();
    if (lv === 'severe') {
      return '我听见了，这一定很难熬。先别一个人扛，好吗？可以找身边信任的人说说；如果现在有危险，请先打 120 或 110。';
    }
    if (new Date().getHours() >= 22) return pick(['这么晚还没歇…今天是不是有点累？', '夜深了，别把话都憋在心里。']);
    return pick(['你今天好像有点闷，要不要歇十分钟？', '我在的，想说话就说，不想说也没关系。']);
  }

  // 返回 ok:false 就安静，不弹通知
  function careProbe() {
    const reject = reason => ({ ok: false, reason: reason });
    if (!careCfg()) return reject('off');
    const u = userAffect();
    const level = userAffectLevel(u);
    if (!level) return reject('user-ok');
    if (level === 'severe') return { ok: true, reason: '', level, text: careText(level), crisis: true };
    const c = careDay();
    if (c.mutedUntil && Date.now() < c.mutedUntil) return reject('muted');
    if (c.doneLevels[level] === todayKey()) return reject('done-today');
    if (c.count >= CARE_DAY_CAP) return reject('daily-cap');
    if (c.lastAt && Date.now() - c.lastAt < CARE_MIN_GAP) return reject('gap');
    if (careIdleHours() < CARE_IDLE_MS / 3600000) return reject('recent');
    if (isFocusing()) return reject('focus');
    const d = new Date(), h = d.getHours();
    if (h < 8 || h >= 23) return reject('quiet-hours');
    if (currentPresence().state !== 'atDesk') return reject('away');
    const rhythm = rhythmGate({ kind: 'care', topicKey: 'care:' + level });
    if (!rhythm.allow) return reject('rhythm-' + rhythm.reason);
    return { ok: true, reason: '', level: level, text: careText(level) };
  }

  function careRespond(cmd) {
    const d = cmd === 'hug' ? { intimacy: 4, trust: 2, joy: 6 }
      : (cmd === 'okay' ? { intimacy: 1, trust: 1, joy: 2 } : {});
    if (Object.keys(d).length) moodApply(d);
    const c = careDay();
    if (cmd === 'mute') c.mutedUntil = Date.now() + 24 * 3600000;
    else {
      c.done[todayKey()] = cmd;
      if (cmd === 'okay') c.doneLevels[userAffectLevel() || 'low'] = todayKey();
    }
    saveDB();
    return d;
  }

  // 定时看一眼：够格就递一句话，不追问、不打断专注
  function careTick() {
    const r = careProbe();
    if (!r.ok) return r;
    showBubble(r.text, 9000);
    careRespond('okay');
    const c = careDay();
    c.count += 1; c.lastAt = Date.now();
    saveDB();
    if (!r.crisis) rhythmMarkSent({ kind: 'care', topicKey: 'care:' + r.level });
    return r;
  }

  /* 诊断钩子：不用真模型也能验心情/状态/关心 */
  window.__moodState = function () { return moodSnapshot(); };
  window.__moodSet = function (o) {
    o = o || {};
    DB.mood = moodNorm(o);
    DB.mood.at = new Date().toISOString();
    if (typeof o.aff === 'number') {
      DB.aff = DB.aff || {};
      DB.aff.v = Math.max(0, Math.min(100, o.aff));
    }
    saveDB(); renderMood(); renderBond();
    return moodSnapshot();
  };
  window.__moodTick = function (h) { return moodTick(h); };
  window.__moodApply = function (d) { return moodApply(d); };
  window.__userState = function () { return userAffect(); };
  window.__userSet = function (o) {
    o = o || {};
    const nour = userAffectSet(o, 'test');
    if (o.ageH !== undefined && DB.user) {   // 造「几小时前判的」，验衰减
      DB.user.at = new Date(Date.now() - Math.max(0, Number(o.ageH) || 0) * 3600000).toISOString();
      saveDB();
      return userAffect();
    }
    return nour;
  };
  window.__careRespond = function (cmd) { return careRespond(cmd); };
  window.__careState = function () { return careDay(); };
  window.__careProbe = function () { return careProbe(); };
  window.__presenceSet = function (state) {
    presenceMock = state ? { ok: true, state: state, idleSec: 0, at: Date.now() } : null;
    return currentPresence();
  };
  window.__carePrep = function (hours) {
    const c = careDay();
    c.lastUserChatAt = Date.now() - Math.max(0, Number(hours) || 0) * 3600000;
    c.count = 0; c.lastAt = 0; c.done = {}; c.doneLevels = {}; c.mutedUntil = 0;
    saveDB();
    return c;
  };
  window.__careTick = function () { return careTick(); };
  window.__fxState = function () {
    const f = $('fxFloat');
    return {
      running: fx.running, left: fx.left, total: fx.total, mode: fx.mode,
      endsAt: fx.endsAt, remain: fxRemain(),
      floatHidden: f ? f.hidden : null,
      floatText: f ? (f.textContent || '').replace(/\s+/g, '') : '',
      collapsed: document.body.classList.contains('collapsed'),
      view: (document.querySelector('.view.on') || {}).dataset
        ? document.querySelector('.view.on').dataset.view : ''
    };
  };
  window.__fxSet = function (sec, mode) {
    fxSetMode(mode || 'work', Math.max(1, Number(sec) || 60) / 60);
    fxRender();
    return window.__fxState();
  };
  window.__fxStart = function () { fxStartStop(); return window.__fxState(); };
  window.__fxWarp = function (sec) {
    if (fx.running) { fx.endsAt = Date.now() + Math.max(0, Number(sec) || 0) * 1000; fxResync(); }
    return window.__fxState();
  };
  window.__collapse = function (v) {
    toggleCollapse(typeof v === 'boolean' ? v : true);
    return document.body.classList.contains('collapsed');
  };
  window.__fxSound = function (v) {
    if (v !== undefined) { DB.fxSound = !!v; saveDB(); }
    const cb = $('fxSound');
    if (cb) cb.checked = fxSoundOn();
    return fxSoundOn();
  };
  window.__fxChime = function (kind) { return fxChime(kind || 'focus'); };

  /* ================= Agent 工具（v118） =================
     模型在 Python 那边决定调什么，真正动手的是这里——因为待办/打卡/专注
     全在页面的 DB 里，只要一份真相，不做来回同步。 */
  const TOOL_LABEL = {
    todo_add: '记待办', todo_list: '看待办', todo_done: '划掉待办',
    todo_delete: '删待办', todo_update: '改待办', due_add: '加倒数日', day_brief: '理今天的安排',
    due_update: '改倒数日', due_delete: '删倒数日',
    plan_draft: '排了排今晚', plan_apply: '把安排写进待办',
    week_digest: '翻了翻本周', week_markdown: '写了周复盘', week_save: '导出了周复盘',
    month_digest: '翻了翻这段时间', month_markdown: '写了段复盘',
    mistake_add: '记进错题本', mistake_list: '翻了错题本', mistake_review: '过了一遍错题', mistake_delete: '划掉一道错题',
    mistake_quiz: '出了几道错题小测',
    mistake_check: '对照错题答案', mistake_week: '排了本周该过的错题',
    course_add: '排进课表', course_update: '改课表', course_delete: '删课表',
    checkin_list: '看打卡', checkin_mark: '打卡', checkin_add: '加打卡任务', focus_start: '开专注',
    pet_state: '看了看自己的状态',
    schedule_add: '定了个定时任务', schedule_list: '看定时任务', schedule_delete: '撤掉定时任务',
    schedule_update: '改了定时任务',
    memory_add: '记进记事本', memory_list: '翻了翻记事本', memory_delete: '划掉一条记事本',
memory_update: '改了一条记事本', wardrobe_list: '翻了翻衣柜', pet_dress: '给自己换了装',
    goal_add: '记下一个目标', goal_list: '看目标', goal_update: '更新目标',
    web_search: '上网查', file_read: '读文件', dir_list: '看目录',
    file_write: '写文件', note_append: '记进笔记',
    notify_user: '叫你一声', inbox_read: '翻信箱', inbox_ack: '把看过的收起来',
    plugin_list: '看了看插件', plugin_set: '开关插件',
    shell_run: '跑了条命令', proc_start: '起了个后台任务',
    proc_list: '看运行中的任务', proc_log: '翻命令日志', proc_stop: '停掉任务',
    day_log: '记学习自述', day_report: '翻学习汇总',
    jwgl_open: '打开教务登录', jwgl_status: '看教务进度',
    jwgl_refresh: '重新抓课表', jwgl_close: '关掉教务窗'
  };

  function toolTodos(scope) {
    const tk = todayKey();
    const list = (DB.todos || []).slice();
    if (scope === 'today') {
      return list.filter(t => t.date === tk || (t.at && t.at.slice(0, 10) === tk));
    }
    if (scope === 'all') return list;
    return list.filter(t => !t.done);
  }
  function toolFind(items, kw, field) {
    const k = String(kw || '').trim();
    if (!k) return { hit: null, many: 0 };
    const get = x => String(x[field || 'text'] || '');
    const exact = items.filter(x => get(x) === k);
    if (exact.length === 1) return { hit: exact[0], many: 1 };
    const part = items.filter(x => get(x).indexOf(k) >= 0);
    if (part.length === 1) return { hit: part[0], many: 1 };
    return { hit: null, many: part.length, cands: part.slice(0, 4).map(get) };
  }
  function toolCoursesToday() {
    const day = courseTodayIndex();
    const week = currentWeek();
    return (getCourses() || []).filter(c => c.day === day && courseActive(c, week, todayKey()))
      .sort((a, b) => csStartMin(a) - csStartMin(b))
      .map(c => ({ name: c.name, start: c.start || '', place: c.place || '', tba: !!c.tba }));
  }

  const TOOL_IMPL = {
    persona_set(a) {
      /* v192：写入已经搬到 Python（persona_set + 独立的 persona 域），网页不再算第二份 */
      return { ok: false, code: 'E_PY_OWNED', summary: '性格的写入交给 Python 了' };
    },
    todo_add(a) {
      const text = String(a.text || '').trim();
      if (!text) return { ok: false, summary: '要记什么？内容空着' };
      snapshot();
      const date = /^\d{4}-\d{2}-\d{2}$/.test(String(a.date || '')) ? a.date : '';
      const item = { id: uid(), text: text.slice(0, 120), date: date, done: false };
      // v150：能带提醒时刻了，不用非得再转成一条定时规则
      const hm = String(a.at || '').trim();
      if (/^\d{1,2}:\d{2}$/.test(hm)) {
        const p = hm.split(':');
        item.at = (date || todayKey()) + 'T' + pad(+p[0]) + ':' + p[1];
        if (!item.date) item.date = item.at.slice(0, 10);
      }
      DB.todos.push(item);
      saveDB(); renderTodo(); renderCalendar(); renderSelectedDay();
      return { ok: true, summary: '记下了「' + text.slice(0, 24) + '」'
                 + (item.at ? '（' + item.at.slice(5, 10).replace('-', '/') + ' ' + item.at.slice(11) + ' 提醒）'
                   : (date ? '（' + date.slice(5) + '）' : '')),
               data: { date: item.date || '', at: item.at || '' } };
    },
    todo_list(a) {
      const scope = a.scope || 'undone';
      const list = toolTodos(scope);
      return { ok: true,
               summary: scope === 'today' ? '今天 ' + list.length + ' 条'
                 : scope === 'all' ? '一共 ' + list.length + ' 条待办'
                   : list.length + ' 条没做完',
               data: { items: list.slice(0, 20).map(t => ({ text: t.text, date: t.date || '',
                                                              at: t.at || '', done: !!t.done })) } };
    },
    todo_done(a) {
      const r = toolFind(DB.todos.filter(t => !t.done), a.keyword);
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几条都对得上，你是哪一条：' + (r.cands || []).join('、')
          : '没找到这条待办' };
      }
      snapshot();
      r.hit.done = true;
      const mk = mkApplyTodo(r.hit);
      saveDB(); renderTodo(); renderCalendar(); renderSelectedDay();
      petReact('done'); bumpAffinity(3, 'todo'); setExp('开心兴奋', 1600);
      return { ok: true, summary: '「' + r.hit.text.slice(0, 24) + '」划掉了'
        + (mk ? '，绑着的 ' + mk + ' 道错题也往后推了一档' : '') };
    },
    todo_delete(a) {
      const r = toolFind(DB.todos, a.keyword);
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几条都对得上：' + (r.cands || []).join('、') : '没找到这条待办' };
      }
      snapshot();
      DB.todos = DB.todos.filter(t => t.id !== r.hit.id);
      saveDB(); renderTodo(); renderCalendar(); renderSelectedDay();
      return { ok: true, summary: '删掉了「' + r.hit.text.slice(0, 24) + '」' };
    },
    week_digest(a) {
      const d = window.__wkDigest(a && a.offset);
      const ck = d.checkin || {};
      const head = d.empty
        ? '这周本地还没记下专注、待办或打卡'
        : '专注 ' + d.focusMin + ' 分钟 / ' + d.focusRounds + ' 轮 · 完成 ' + d.done + ' 件 · 打卡 '
          + (ck.hit || 0) + '/' + (ck.all || 0) + (ck.rate === null ? '' : '（' + ck.rate + '%）');
      return { ok: true, summary: head + (d.bestDay ? '；最能坐住的是 ' + d.bestDay.date.slice(5) : ''),
               data: d };
    },
    week_markdown(a) {
      const off = a && a.offset;
      const d = window.__wkDigest(off);
      const md = window.__wkReviewMd(off, (a && a.progress) || '', (a && a.advice) || '');
      return { ok: true,
               summary: '周报写好了：' + String(d.weekStart || '').slice(5) + '~' + String(d.weekEnd || '').slice(5)
                 + '，' + md.length + ' 字' + ((a && a.advice) ? '，带下周建议' : ''),
               data: { md: md, digest: d } };
    },
    week_save(a) {
      const r = window.__wkReviewSave(a && a.offset, (a && a.progress) || '', (a && a.advice) || '');
      return { ok: !!r.ok, summary: r.ok ? '导出好了（' + r.bytes + ' 字），下载里找「糯米-周复盘-…md」'
        : '导出没成功，稍后再试', data: { bytes: r.bytes } };
    },
    month_digest(a) {
      const kind = (a && a.range) === 'term' ? 'term' : 'month';
      const d = window.__periodDigest(kind, a && a.offset);
      const ck = d.checkin || {};
      const head = d.empty
        ? '这段时间本地还没记下专注、待办或打卡'
        : (kind === 'term' ? '学期' : '本月') + ' 专注 ' + d.focusMin + ' 分钟 / ' + d.focusRounds + ' 轮 · 完成 '
          + d.done + ' 件 · 打卡 ' + (ck.hit || 0) + '/' + (ck.all || 0)
          + (ck.rate === null ? '' : '（' + ck.rate + '%）') + ' · 日均 ' + d.dailyAvg + ' 分钟';
      return { ok: true, summary: head, data: d };
    },
    month_markdown(a) {
      const kind = (a && a.range) === 'term' ? 'term' : 'month';
      const off = a && a.offset;
      const d = window.__periodDigest(kind, off);
      const md = window.__periodMd(kind, off, (a && a.progress) || '');
      return { ok: true,
        summary: (kind === 'term' ? '学期' : '月度') + '复盘写好了：' + md.length + ' 字',
        data: { md: md, digest: d } };
    },

    mistake_add(a) {
      const text = String((a && a.text) || '').trim();
      if (!text) return { ok: false, summary: '得先说清是哪道题或疑惑是什么' };
      const subject = String((a && a.subject) || '').trim().slice(0, 12) || '未分类';
      const kr = String((a && (a.kind || a.item_kind)) || '').trim().toLowerCase();
      const kind = ['doubt', 'question', '疑惑', '疑问', '不会'].indexOf(kr) >= 0 ? 'doubt' : 'mistake';
      const label = kind === 'doubt' ? '疑惑' : '错题';
      const category = String((a && a.category) || '').trim().slice(0, 12);
      const tags = Array.from(new Set((Array.isArray(a && a.tags) ? a.tags : String((a && a.tags) || '').split(/[\s,，;；#]+/))
        .map(x => String(x || '').trim().slice(0, 12)).filter(Boolean))).slice(0, 8);
      const tk = todayKey();
      const m = { id: 'mk' + Date.now().toString(36), subject: subject, kind: kind,
                  category: category, tags: tags,
                  text: text.slice(0, 200), why: String((a && a.why) || '').trim().slice(0, 120),
                  stage: 0, hits: 0, at: new Date().toISOString(), next: PURE.mistakeNext(0, tk) };
      DB.mistakes.push(m);
      saveDB(); renderMistake();
      return { ok: true, summary: '记进' + label + '本了（' + subject + (category ? ' · ' + category : '') + '），' + m.next.slice(5) + ' 再来过一遍',
               data: { id: m.id, kind: kind, kindLabel: label, category: category, tags: tags, next: m.next } };
    },
    mistake_list(a) {
      const tk = todayKey();
      const all = DB.mistakes || [];
      const subj = String((a && a.subject) || '').trim();
      const kr = String((a && a.kind) || '').trim().toLowerCase();
      const wantKind = ['doubt', 'question', '疑惑', '疑问', '不会'].indexOf(kr) >= 0 ? 'doubt' : (kr ? 'mistake' : '');
      const cat = String((a && a.category) || '').trim();
      const tag = String((a && a.tag) || '').trim().replace(/^#/, '');
      const q = String((a && a.q) || '').trim().toLowerCase();
      let list = all.slice();
      if (subj) list = list.filter(m => String(m.subject || '').indexOf(subj) >= 0);
      if (wantKind) list = list.filter(m => (m.kind === 'doubt' ? 'doubt' : 'mistake') === wantKind);
      if (cat) list = list.filter(m => String(m.category || '未分类') === cat);
      if (tag) list = list.filter(m => Array.isArray(m.tags) && m.tags.indexOf(tag) >= 0);
      if (q) list = list.filter(m => (String(m.text || '') + ' ' + String(m.why || '') + ' ' + String(m.category || '')).toLowerCase().indexOf(q) >= 0);
      if (a && a.due) list = PURE.mistakeDue(list, tk);
      const st = PURE.mistakeStats(all, tk);
      const nDoubt = all.filter(m => m && m.kind === 'doubt').length;
      const nMis = all.length - nDoubt;
      const head = st.total ? ('错题与疑惑 ' + st.total + ' 条（错题 ' + nMis + '、疑惑 ' + nDoubt + '），今天该过 ' + st.due + ' 条，记住 ' + st.learned + ' 条')
        : '错题本还是空的';
      const show = list.slice().sort((x, y) => String(x.next || '9').localeCompare(String(y.next || '9'))).slice(0, 12)
        .map(m => ({ id: m.id, subject: m.subject, text: m.text, next: m.next, stage: m.stage || 0,
                     kind: m.kind === 'doubt' ? 'doubt' : 'mistake',
                     category: m.category || '未分类', tags: Array.isArray(m.tags) ? m.tags : [],
                     archived: !!m.archived }));
      return { ok: true, summary: head + (show.length ? '；先看：' + show.slice(0, 3).map(m => m.text.slice(0, 12)).join('、') : ''),
               data: { stats: st, list: show } };
    },
    mistake_review(a) {
      const id = String((a && a.id) || '');
      const m = (DB.mistakes || []).filter(x => x.id === id)[0];
      if (!m) return { ok: false, summary: '没找到这道题' };
      const r = PURE.mistakeReview(m, todayKey());
      m.stage = r.stage;
      m.hits = (m.hits || 0) + 1;
      m.lastAt = new Date().toISOString();
      if (r.done) { m.archived = true; m.next = ''; } else { m.next = r.next; }
      saveDB(); renderMistake();
      return { ok: true, summary: r.done ? ('「' + String(m.text).slice(0, 10) + '」翻满五遍了，收进记住的')
        : ('过了一遍，' + r.gap + ' 天后再来：' + String(m.text).slice(0, 14)),
        data: { stage: m.stage, next: m.next, archived: !!m.archived } };
    },
    mistake_quiz(a) {
      const subj = String((a && a.subject) || '').trim();
      const n = Math.max(1, Math.min(8, Number(a && a.count) || 3));
      let pool = (DB.mistakes || []).filter(m => m && !m.archived);
      if (subj) pool = pool.filter(m => String(m.subject || '').indexOf(subj) >= 0);
      if (!pool.length) return { ok: false, summary: subj ? ('「' + subj + '」还没有错题') : '错题本还是空的' };
      pool.sort((x, y) => String(x.next || '9').localeCompare(String(y.next || '9')));
      // v175：只把题干交给模型，答案和 why 留到 mistake_check，答完再对照。
      const pick = pool.slice(0, n).map(m => ({ id: m.id, subject: m.subject || '',
        text: m.text || '', stage: m.stage || 0, next: m.next || '' }));
      return { ok: true,
               summary: '从「' + (subj || '全部') + '」抽了 ' + pick.length + ' 道：' + pick.map(m => String(m.text).slice(0, 10)).join('、')
                 + '；先一道一道问题干，用户答完再用 mistake_check 对照 why，最后用 mistake_review 记',
               data: { items: pick } };
    },
    mistake_check(a) {
      const id = String((a && a.id) || '');
      const m = (DB.mistakes || []).filter(x => x.id === id)[0];
      if (!m) return { ok: false, summary: '没找到这道题' };
      const why = String(m.why || '').trim();
      if (!why) return { ok: false, summary: '这道题当时没记错因，先按题干回顾一遍', data: { id: id, why: '' } };
      return { ok: true, summary: '对照一下：' + why.slice(0, 120),
               data: { id: id, why: why.slice(0, 120), subject: m.subject || '', text: m.text || '' } };
    },
    mistake_week(a) {
      const subjFilter = String((a && a.subject) || '').trim();
      const mon = weekStart();
      const sun = new Date(mon); sun.setDate(mon.getDate() + 6);
      const start = ymd(mon), end = ymd(sun), tk = todayKey();
      const active = (DB.mistakes || []).filter(m => m && !m.archived);
      const groups = {};
      active.forEach(m => {
        const subj = String(m.subject || '未分类');
        if (subjFilter && subj.indexOf(subjFilter) < 0) return;
        const next = String(m.next || '').slice(0, 10);
        if (!next || next > end) return;          // 过期未过和本周到期都算「该过」
        (groups[subj] = groups[subj] || []).push({ m: m, next: next, overdue: next < tk });
      });
      const names = Object.keys(groups).sort((x, y) => groups[y].length - groups[x].length || x.localeCompare(y));
      const lines = ['# 错题与疑惑本周该过', '', start.slice(5) + ' ~ ' + end.slice(5), ''];
      if (!names.length) {
        lines.push('这周没有到期的错题，先把记过的错题顺一遍。');
      } else {
        names.forEach(subj => {
          const rows = groups[subj].slice().sort((x, y) => x.next.localeCompare(y.next));
          lines.push('## ' + subj + ' · ' + rows.length + ' 道', '');
          rows.forEach((r, i) => {
            const tag = r.overdue ? ' · 已到期' : '';
            const kl = r.m.kind === 'doubt' ? '【疑惑】' : '【错题】';
            lines.push((i + 1) + '. ' + kl + String(r.m.text || '').slice(0, 80) + '（' + r.next.slice(5) + tag + '）');
            if (r.m.why) lines.push((r.m.kind === 'doubt' ? '   疑问/卡点：' : '   错因：') + String(r.m.why).slice(0, 100));
          });
          lines.push('');
        });
      }
      const count = names.reduce((n, s) => n + groups[s].length, 0);
      const summary = count ? ('本周该过 ' + count + ' 条（错题/疑惑）：' + names.map(s => s + ' ' + groups[s].length).join('、'))
        : '这周没有到期的错题或疑惑';
      return { ok: true, summary: summary, data: { start: start, end: end, count: count,
        subjects: names.map(s => ({ subject: s, count: groups[s].length })), markdown: lines.join('\n') } };
    },

    mistake_delete(a) {
      const id = String((a && a.id) || '');
      const all = DB.mistakes || [];
      const i = all.findIndex(x => x.id === id);
      if (i < 0) return { ok: false, summary: '没找到这道题' };
      const t = all.splice(i, 1)[0];
      saveDB(); renderMistake();
      return { ok: true, summary: '划掉了「' + String(t.text || '').slice(0, 16) + '」' };
    },

    plan_draft(a) {
      const d = window.__planDraft(a || {});
      if (!d.ok) return { ok: false, summary: d.reason || '这段时间排不出来' };
      const head = d.blocks.length
        ? '排了 ' + d.blocks.length + ' 块：' + d.blocks.map(b => b.start + ' ' + b.text).join('，')
        : (d.reason || '今晚不用补什么');
      const tail = d.conflicts.length ? '（要让开：' + d.conflicts.map(x => x.start + ' ' + x.name).join('、') + '）' : '';
      return { ok: true, summary: head + tail, data: d };
    },
    plan_apply(a) {
      let blocks = (a && Array.isArray(a.blocks)) ? a.blocks : [];
      if (!blocks.length) return { ok: false, summary: '没有要写的块，先把草案拿出来' };
      const rawDate = String((a && a.date) || '');
      if (rawDate && !/^\d{4}-\d{2}-\d{2}$/.test(rawDate)) {
        return { ok: false, summary: '日期不是 YYYY-MM-DD，重新生成一次。' };
      }
      const date = /^\d{4}-\d{2}-\d{2}$/.test(rawDate) ? rawDate : todayKey();
      blocks = blocks.map(b => Object.assign({}, b, { end: (b && b.end) || planEndBy(b && b.start, 45) }));
      const bad = planValidate({ date: date }, blocks, null);
      if (bad) return { ok: false, summary: bad };
      const applied = [], skipped = [];
      blocks.forEach(b => {
        const s = String((b && b.start) || '').trim();
        if (!/^\d{1,2}:\d{2}$/.test(s)) { skipped.push('时间不是 HH:MM'); return; }
        const p = s.split(':');
        const at = date + 'T' + pad(+p[0]) + ':' + p[1];
        const text = String((b && b.text) || '').trim();
        const hit = b && b.todo_id ? (DB.todos || []).filter(t => t.id === b.todo_id)[0] : null;
        if (hit) {
          hit.date = date; hit.at = at; hit.done = false;
          notified.delete(hit.id); saidForget('todo:' + hit.id);   // 挪到新时间，允许再响
          applied.push({ text: hit.text, at: at, updated: true });
          return;
        }
        if (!text) { skipped.push('空条目'); return; }
        // v154：错题块——写成一条待办，勾掉时把这几道错题各推一档
        if (Array.isArray(b.mistake_ids) && b.mistake_ids.length) {
          if ((DB.todos || []).some(t => t.at === at && Array.isArray(t.mkIds)
              && t.mkIds.join(',') === b.mistake_ids.join(',') && !t.done)) {
            applied.push({ text: text, at: at, existed: true });
            return;
          }
          DB.todos.push({ id: uid(), text: text.slice(0, 120), date: date, at: at, done: false,
                          plan: true, mkIds: b.mistake_ids.slice(0, 8),
                          goalId: b.goalId || '', stepIndex: b.stepIndex });
          applied.push({ text: text, at: at, mistakes: b.mistake_ids.length });
          return;
        }
        // 同一句话同一个时刻已经有了就不重复加，重复确认等于没按
        if ((DB.todos || []).some(t => t.text === text && t.at === at && !t.done)) {
          applied.push({ text: text, at: at, existed: true });
          return;
        }
        DB.todos.push({ id: uid(), text: text.slice(0, 120), date: date, at: at, done: false, plan: true,
          goalId: b.goalId || '', stepIndex: b.stepIndex });
        applied.push({ text: text, at: at });
      });
      if (!applied.length) return { ok: false, summary: '一条都没写进去：' + (skipped.join('、') || '参数不对') };
      saveDB(); renderTodo(); renderCalendar(); renderSelectedDay();
      return { ok: true,
               summary: '写进待办 ' + applied.length + ' 条（' + date.slice(5) + '），到点会提醒'
                 + (skipped.length ? '；跳过 ' + skipped.length + ' 条' : ''),
               data: { date: date, applied: applied, skipped: skipped } };
    },

    todo_update(a) {
      const r = toolFind(DB.todos, a.keyword);
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几条都对得上，你是哪一条：' + (r.cands || []).join('、')
          : '没找到这条待办' };
      }
      const t = r.hit, changed = [];
      snapshot();
      const text = String(a.text || '').trim();
      if (text && text !== t.text) { t.text = text.slice(0, 120); changed.push('内容'); }
      if (/^\d{4}-\d{2}-\d{2}$/.test(String(a.date || ''))) { t.date = a.date; changed.push('日期'); }
      if (a.clear_at) {
        if (t.at) { delete t.at; changed.push('取消提醒'); }
      } else {
        let s = String(a.at || '').trim();
        if (/^\d{1,2}:\d{2}$/.test(s)) {
          const p = s.split(':');
          s = (t.date || todayKey()) + 'T' + pad(+p[0]) + ':' + p[1];
        }
        if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(s)) {
          t.at = s;
          if (!t.date) t.date = s.slice(0, 10);
          changed.push('提醒 ' + s.slice(11));
        }
      }
      if (typeof a.done === 'boolean' && !!t.done !== a.done) {
        t.done = a.done; changed.push(a.done ? '标完成' : '撤销完成');
        if (a.done) mkApplyTodo(t);
      }
      if (!changed.length) return { ok: false, summary: '要改什么？内容、日期、提醒时间都没给' };
      // 改了时刻就把「今天已经提醒过」擦掉，不然新时间不会再响
      notified.delete(t.id);
      saidForget('todo:' + t.id);
      saveDB(); renderTodo(); renderCalendar(); renderSelectedDay();
      return { ok: true, summary: '「' + t.text.slice(0, 20) + '」改了' + changed.join('、'),
               data: { text: t.text, date: t.date || '', at: t.at || '', done: !!t.done } };
    },
    due_update(a) {
      const r = toolFind(DB.dues || [], a.keyword, 'name');
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几个都对得上：' + (r.cands || []).join('、') : '没这个倒数日' };
      }
      const d = r.hit, changed = [];
      const name = String(a.name || '').trim();
      if (name && name !== d.name) { d.name = name.slice(0, 40); changed.push('名字'); }
      if (/^\d{4}-\d{2}-\d{2}$/.test(String(a.date || ''))) { d.date = a.date; changed.push('日期'); }
      if (!changed.length) return { ok: false, summary: '要改名字还是改日期？' };
      saveDB(); renderDue(); renderCalendar();
      return { ok: true, summary: '「' + d.name + '」改了' + changed.join('、') + '（' + d.date.slice(5) + '）' };
    },
    due_delete(a) {
      const r = toolFind(DB.dues || [], a.keyword, 'name');
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几个都对得上：' + (r.cands || []).join('、') : '没这个倒数日' };
      }
      DB.dues = (DB.dues || []).filter(d => d.id !== r.hit.id);
      saveDB(); renderDue(); renderCalendar();
      return { ok: true, summary: '删掉了倒数日「' + r.hit.name + '」' };
    },
    course_add(a) {
      const name = String(a.name || '').trim();
      if (!name) return { ok: false, summary: '这门课/这件事叫什么？' };
      const day = Math.round(Number(a.day) || 0);
      if (!(day >= 1 && day <= 7)) return { ok: false, summary: '周几？1=周一 … 7=周日' };
      const start = String(a.start || '').trim();
      if (!/^\d{1,2}:\d{2}$/.test(start)) return { ok: false, summary: '几点开始？给个 HH:MM' };
      const pad2 = s => { const p = s.split(':'); return pad(+p[0]) + ':' + p[1]; };
      const end = /^\d{1,2}:\d{2}$/.test(String(a.end || '')) ? pad2(String(a.end).trim()) : '';
      const weeks = (Array.isArray(a.weeks) ? a.weeks : []).map(Number).filter(n => n >= 1 && n <= 30);
      snapshot();
      const c = { id: uid(), name: name.slice(0, 40), day: day, start: pad2(start), end: end,
                  place: String(a.place || '').slice(0, 40), weeks: weeks, from: 'agent' };
      getCourses().push(c);
      saveDB(); renderCourse(); renderCalendar(); renderSelectedDay();
      const wd = ['', '一', '二', '三', '四', '五', '六', '日'][day];
      return { ok: true,
               summary: '课表加了「' + c.name + '」周' + wd + ' ' + c.start
                 + (c.end ? '–' + c.end : '') + (c.place ? ' · ' + c.place : ''),
               data: { id: c.id } };
    },
    course_update(a) {
      const r = toolFind(getCourses(), a.keyword, 'name');
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几门都对得上：' + (r.cands || []).join('、') : '课表里没这门' };
      }
      const c = r.hit, changed = [];
      const pad2 = s => { const p = s.split(':'); return pad(+p[0]) + ':' + p[1]; };
      const name = String(a.name || '').trim();
      if (name && name !== c.name) { c.name = name.slice(0, 40); changed.push('名字'); }
      const day = Math.round(Number(a.day) || 0);
      if (day >= 1 && day <= 7 && day !== c.day) { c.day = day; changed.push('周几'); }
      if (/^\d{1,2}:\d{2}$/.test(String(a.start || '').trim())) {
        c.start = pad2(String(a.start).trim()); delete c.tba; changed.push('开始');
      }
      if (/^\d{1,2}:\d{2}$/.test(String(a.end || '').trim())) {
        c.end = pad2(String(a.end).trim()); changed.push('结束');
      }
      if (typeof a.place === 'string' && a.place !== c.place) { c.place = a.place.slice(0, 40); changed.push('地点'); }
      if (Array.isArray(a.weeks)) {
        c.weeks = a.weeks.map(Number).filter(n => n >= 1 && n <= 30); changed.push('周次');
      }
      if (!changed.length) return { ok: false, summary: '要改哪一项？' };
      saveDB(); renderCourse(); renderCalendar(); renderSelectedDay();
      return { ok: true, summary: '「' + c.name + '」改了' + changed.join('、') };
    },
    course_delete(a) {
      const r = toolFind(getCourses(), a.keyword, 'name');
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几门都对得上：' + (r.cands || []).join('、') : '课表里没这门' };
      }
      const name = r.hit.name;
      snapshot();
      DB.courses = getCourses().filter(c => c.id !== r.hit.id);
      saveDB(); renderCourse(); renderCalendar(); renderSelectedDay();
      return { ok: true, summary: '把「' + name + '」从课表删了' };
    },

    due_add(a) {
      const name = String(a.name || '').trim();
      const date = String(a.date || '').trim();
      if (!name || !/^\d{4}-\d{2}-\d{2}$/.test(date)) {
        return { ok: false, summary: '名字和日期（YYYY-MM-DD）都得有' };
      }
      DB.dues.push({ id: uid(), name: name.slice(0, 40), date: date });
      saveDB(); renderDue(); renderCalendar();
      return { ok: true, summary: '倒数日加好了：' + name + ' · ' + date.slice(5) };
    },
    day_brief() {
      const tk = todayKey();
      const todos = toolTodos('today');
      const dues = (DB.dues || []).filter(d => d.date === tk).map(d => d.name);
      const courses = toolCoursesToday();
      const tasks = getTasks();
      const ck = tasks.filter(t => taskDone(t, tk)).length;
      return { ok: true,
               summary: '今天 ' + todos.length + ' 条待办 · ' + courses.length + ' 节课 · 打卡 ' + ck + '/' + tasks.length,
               data: { date: tk,
                       todos: todos.map(t => ({ text: t.text, done: !!t.done })),
                       dues: dues, courses: courses,
                       checkins: tasks.map(t => ({ name: t.name, done: taskDone(t, tk) })) } };
    },
    checkin_list() {
      const tk = todayKey();
      const tasks = getTasks();
      return { ok: true, summary: '今天打卡 ' + tasks.filter(t => taskDone(t, tk)).length + '/' + tasks.length,
               data: { items: tasks.map(t => ({ name: t.name, done: taskDone(t, tk),
                                                streak: taskStreak(t) })) } };
    },
    checkin_mark(a) {
      const r = toolFind(getTasks(), a.keyword, 'name');
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有好几个打卡任务像：' + (r.cands || []).join('、') : '没这个打卡任务' };
      }
      const tk = todayKey();
      // v150：以前这里调的是「切换」，重复打卡会把已经打上的卡取消，嘴上还说打上了
      if (taskDone(r.hit, tk)) {
        return { ok: true, summary: '「' + r.hit.name + '」今天已经打过了', data: { already: true } };
      }
      toggleCheckin(tk, r.hit.id);
      return { ok: true, summary: '「' + r.hit.name + '」今天打上了' };
    },
    checkin_add(a) {
      const name = String(a.name || '').trim();
      if (!name) return { ok: false, summary: '这个打卡任务叫什么？' };
      if (getTasks().some(t => t.name === name)) return { ok: false, summary: '已经有「' + name + '」这个打卡了' };
      snapshot();
      getTasks().push({ id: uid(), name: name.slice(0, 30), since: todayKey(), days: {} });
      saveDB(); renderCheckin(); renderCalendar();
      if (typeof renderToday === 'function') renderToday();
      return { ok: true, summary: '加了打卡「' + name + '」，今天就能打' };
    },
    focus_start(a) {
      const m = Math.max(1, Math.min(120, Math.round(Number(a.minutes) || 25)));
      fxSetMode('work', m);
      if (!fx.running) fxStartStop();
      toggleCollapse(true);
      return { ok: true, summary: m + ' 分钟专注开始了' };
    },
    pet_state() {
      let mood = null;
      try { mood = window.__moodState ? window.__moodState() : null; } catch (e) { mood = null; }
      return { ok: true,
               summary: '心情 ' + (mood && mood.label ? mood.label : '平静')
                 + ' · 好感 ' + Math.round(affVal())
                 + (fx.running ? ' · 专注中' : ''),
               data: { mood: mood, affinity: Math.round(affVal()),
                       focus: { running: fx.running, mode: fx.mode, left: fx.left } } };
    },
    schedule_add(a) {
      const title = String(a.title || '').trim();
      if (!title) return { ok: false, summary: '这条规则叫什么？' };
      const kind = String(a.kind || 'daily');
      const t = String(a.time || '').trim();
      if ((kind === 'daily' || kind === 'weekly' || kind === 'once') && !schedHmOk(t)) {
        return { ok: false, summary: '几点？给个 HH:MM' };
      }
      if (kind === 'weekly' && !(Array.isArray(a.days) && a.days.length)) {
        return { ok: false, summary: '每周几？1 是周一' };
      }
      if (kind === 'once' && !validTodoDate(String(a.date || ''))) {
        return { ok: false, summary: '哪一天？YYYY-MM-DD' };
      }
      const rule = schedNorm({ title: title, kind: kind, time: t, date: a.date, days: a.days,
                               every: a.every, prompt: a.prompt, action: 'say', from: 'agent' });
      schedList().push(rule);
      saveDB();
      return { ok: true, summary: '定好了「' + rule.title + '」' + schedWhen(rule), data: { id: rule.id } };
    },
    schedule_list() {
      const list = schedList().filter(r => r.enabled);
      return { ok: true, summary: list.length ? '现在有 ' + list.length + ' 条定时任务' : '还没定过定时任务',
               data: { items: list.map(r => ({ title: r.title, when: schedWhen(r), action: r.action,
                                                op: r.op || '', prompt: r.prompt || '' })) } };
    },
    schedule_delete(a) {
      const kw = String(a.keyword || '').trim();
      if (!kw) return { ok: false, summary: '撤哪一条？给个关键词' };
      const hits = schedList().filter(r => r.title.indexOf(kw) >= 0);
      if (!hits.length) return { ok: false, summary: '没有叫「' + kw + '」的定时任务' };
      if (hits.length > 1) {
        return { ok: false, summary: '有好几条都对得上：' + hits.slice(0, 4).map(r => r.title).join('、') };
      }
      DB.sched = schedList().filter(r => r.id !== hits[0].id);
      saveDB();
      return { ok: true, summary: '撤掉了「' + hits[0].title + '」' };
    },
    schedule_update(a) {
      const kw = String(a.keyword || '').trim();
      if (!kw) return { ok: false, summary: '改哪一条？给个关键词' };
      const hits = schedList().filter(r => r.title.indexOf(kw) >= 0);
      if (!hits.length) return { ok: false, summary: '没有叫「' + kw + '」的定时任务' };
      if (hits.length > 1) {
        return { ok: false, summary: '有好几条都对得上：' + hits.slice(0, 4).map(r => r.title).join('、') };
      }
      const r = hits[0], changed = [];
      const title = String(a.title || '').trim();
      if (title && title !== r.title) { r.title = title.slice(0, 30); changed.push('名字'); }
      if (schedHmOk(a.time)) {
        const p = String(a.time).trim().split(':');
        r.time = pad(+p[0]) + ':' + p[1]; changed.push('时间 ' + r.time);
      }
      if (Array.isArray(a.days)) {
        r.days = a.days.map(Number).filter(n => n >= 1 && n <= 7); changed.push('星期');
      }
      if (Number(a.every) > 0) { r.every = Math.max(15, Math.round(Number(a.every))); changed.push('间隔'); }
      if (typeof a.prompt === 'string' && a.prompt.trim()) {
        r.prompt = a.prompt.trim().slice(0, 300); changed.push('要做的事');
      }
      if (typeof a.enabled === 'boolean' && !!r.enabled !== a.enabled) {
        r.enabled = a.enabled; changed.push(a.enabled ? '恢复' : '停用');
      }
      if (!changed.length) return { ok: false, summary: '要改什么？时间、星期、内容都没给' };
      // 时间类改动要重新给机会：否则今天这把钥匙已经用掉，新时间不会再触发
      delete r.lastKey;
      delete r.retryPending; delete r.retryKey; delete r.retryTries; delete r.retryAt;
      delete r.inFlightAt;
      saveDB(); renderTasks();
      return { ok: true, summary: '「' + r.title + '」改了' + changed.join('、'), data: { id: r.id, when: schedWhen(r) } };
    },
    memory_add(a) {
      const text = String(a.text || '').trim();
      if (!text) return { ok: false, summary: '要记什么？内容空着' };
      if (!memAppend(text)) return { ok: false, summary: '没写进去' };
      const hit = memFindItem(text, '');
      return { ok: true, summary: '记进记事本了：' + text.slice(0, 30),
               data: { id: hit.item ? hit.item.id : '', path: 'memory.md' } };
    },
    memory_list() {
      const items = memActiveItems().slice(-30);
      return { ok: true, summary: '记事本里 ' + items.length + ' 条',
               data: { items: items.map(x => ({ id: x.id, text: x.text, source: x.source || '',
                 weight: x.weight || 3, expiresAt: x.expiresAt || null })), path: 'memory.md' } };
    },
    memory_delete(a) {
      const hit = memFindItem((a && (a.keyword || a.text)) || '', (a && a.id) || '');
      if (!hit.item) {
        if (hit.many > 1) return { ok: false, summary: '记忆里有 ' + hit.many + ' 条都能对上，换一个更准的关键词',
          data: { candidates: hit.cands } };
        return { ok: false, summary: '记事本里没找到这一条' };
      }
      const text = hit.item.text;
      memDeleteItem(hit.item);
      return { ok: true, summary: '从记事本删掉了：' + text.slice(0, 30), data: { id: hit.item.id } };
    },
    memory_update(a) {
      const r = memUpdateItem((a && a.from) || '', (a && a.to) || '');
      return r.ok
        ? { ok: true, summary: r.summary, data: { id: r.id, text: r.text } }
        : { ok: false, summary: r.err || '没改成' };
    },
    goal_add(a) {
      const title = String(a.title || '').trim();
      if (!title) return { ok: false, summary: '这个目标叫什么？' };
      if (goalList().some(g => g.title === title && g.status === 'active')) {
        return { ok: false, summary: '已经有这个目标了' };
      }
      const g = goalNew(title, a.why, a.steps);
      goalList().push(g);
      saveDB(); goalSave(); renderMind();
      return { ok: true, summary: '记下了目标「' + g.title + '」' + (g.steps.length ? '，拆成 ' + g.steps.length + ' 步' : ''),
               data: { id: g.id } };
    },
    goal_list(a) {
      const st = a.status || 'active';
      const list = goalList().filter(g => st === 'all' || g.status === st);
      return { ok: true, summary: list.length ? list.length + ' 个目标' : '现在没有进行中的目标',
               data: { items: list.map(g => ({ title: g.title, why: g.why, status: g.status,
                                               progress: goalProgress(g),
                                               steps: (g.steps || []).map(s => s.text + (s.done ? '（done）' : '')) })) } };
    },
    goal_update(a) {
      const r = goalFind(a.keyword);
      if (!r.hit) {
        return { ok: false, summary: r.many ? '有几个目标都对得上：' + r.cands.join('、') : '没找到这个目标' };
      }
      const g = r.hit;
      const notes = [];
      if (a.add_step) {
        const st = String(a.add_step).slice(0, 80).trim();
        const dup = (g.steps || []).some(x => x.text === st);
        if (!dup) {
          g.steps = (g.steps || []).concat([{ text: st, done: false }]);
          notes.push('加了「' + st.slice(0, 20) + '」');
        }
      }
      if (a.done_step) {
        const kw = String(a.done_step);
        const s = (g.steps || []).filter(x => !x.done && x.text.indexOf(kw) >= 0)[0];
        if (!s) return { ok: false, summary: '没找到这一步：' + kw };
        s.done = true;
        notes.push('「' + s.text.slice(0, 20) + '」划掉了');
        if ((g.steps || []).every(x => x.done)) { g.status = 'done'; notes.push('整个目标完成'); }
      }
      if (a.status) {
        g.status = a.status;
        notes.push(a.status === 'done' ? '标成完成了' : a.status === 'paused' ? '先搁一搁' : '继续推进');
      }
      g.updatedAt = Date.now();
      saveDB(); goalSave(); renderMind();
      return { ok: true, summary: '「' + g.title + '」' + (notes.join('，') || '更新了') };
    },

    /* 主动打扰：气泡 + 桌面通知。值守时只有模型判断「紧急」才会调它。
       v198：Windows 系统通知受「系统通知」开关控制（默认关）；关闭时仍弹气泡，但不发系统通知。 */
    notify_user(a) {
      const text = String(a.text || '').trim().slice(0, 200);
      if (!text) return { ok: false, summary: '要说什么？内容空着' };
      const lv = String(a.level || '') === 'urgent' ? 'urgent' : 'info';
      const hold = lv === 'urgent' ? 12000 : 7000;
      try { showBubble(text, hold); } catch (e) { /* ignore */ }
      try { petReact('alert'); } catch (e) { /* ignore */ }
      const sysOn = !!(DB.notify && DB.notify.sysNotify);
      if (sysOn) { try { notify('糯米', text.slice(0, 90)); } catch (e) { /* ignore */ } }
      return { ok: true, summary: (lv === 'urgent' ? '紧急提醒：' : '提醒了：') + text.slice(0, 24),
               data: { level: lv, sysNotify: sysOn } };
    },

    /* 信箱：外部账号（QQ 等）进来但没回话的消息，攒着等模型判断 */
    inbox_read() {
      const list = (DB.inbox || []).filter(m => !m.acked);
      return { ok: true,
               summary: list.length ? '信箱里 ' + list.length + ' 条没处理' : '信箱空着',
               data: { items: list.slice(-12).map(m => ({ id: m.id, src: m.src || '',
                                                          name: m.name || '', text: m.text || '',
                                                          at: m.at || 0, unread: m.unread || 0 })) } };
    },
    inbox_ack(a) {
      const ids = Array.isArray(a.ids) ? a.ids.map(String) : [];
      if (!ids.length) return { ok: false, summary: '要给哪几条 id' };
      let n = 0;
      (DB.inbox || []).forEach(m => { if (ids.indexOf(m.id) >= 0 && !m.acked) { m.acked = true; n++; } });
      DB.inbox = (DB.inbox || []).filter(m => !m.acked).slice(-40);
      saveDB();
      return { ok: true, summary: '收起 ' + n + ' 条' };
    },

    /* v242：给自己换装/换配色。可选项来自 data.js 的 WEAR_PARTS / THEME_DOTS，
       衣服贴图只有作者这一套，换装=模型自带部件叠加；颜色走整体配色滤镜。 */
    wardrobe_list() {
      const cur = DB.wear || {};
      const parts = WEAR_PARTS.map(p => ({
        id: p.id, name: p.name, multi: p.multi || 1,
        options: p.opts.slice(),
        current: cur[p.id] || (p.multi ? [] : '')
      }));
      const curTheme = DB.theme || '原色';
      return {
        ok: true,
        summary: '现在穿着：' + parts.map(p => p.name + ' ' +
          ((Array.isArray(p.current) ? p.current.join('+') : p.current) || '无')).join('；') +
          '；配色 ' + curTheme,
        data: { parts: parts, theme: curTheme, themes: THEME_DOTS.map(t => t.n),
                note: '只有一套基础贴图；可以换部件/配色，不能凭空设计或下载新衣服贴图。' }
      };
    },
    pet_dress(a) {
      a = a || {};
      if (a.clear) {
        DB.wear = {};
        DB.theme = '';
        applySkin(true);
        return { ok: true, summary: '全部脱掉，恢复原色啦', data: { wear: {}, theme: '原色' } };
      }
      let changed = [];
      if (a.theme != null && String(a.theme).trim() !== '') {
        const tn = String(a.theme).trim();
        const names = THEME_DOTS.map(t => t.n);
        if (names.indexOf(tn) < 0) {
          return { ok: false, summary: '没有这个配色「' + tn + '」，可选：' + names.join('、') };
        }
        DB.theme = tn === '原色' ? '' : tn;
        changed.push('配色→' + tn);
      }
      if (a.part != null && String(a.part).trim() !== '') {
        const pid = String(a.part).trim();
        const part = WEAR_PARTS.filter(p => p.id === pid)[0];
        if (!part) {
          return { ok: false, summary: '没有这个部位「' + pid + '」，可选：eye/head/hand/scene' };
        }
        let vals = Array.isArray(a.value) ? a.value : [a.value];
        vals = vals.map(v => String(v == null ? '' : v).trim()).filter(v => v !== '');
        if (!vals.length) {
          delete DB.wear[pid];
          changed.push(part.name + '→取下');
        } else {
          const bad = vals.filter(v => part.opts.indexOf(v) < 0);
          if (bad.length) {
            return { ok: false, summary: part.name + '没有「' + bad.join('、') + '」，可选：' + part.opts.join('、') };
          }
          if (part.multi) {
            vals = vals.filter((v, i) => vals.indexOf(v) === i).slice(0, part.multi);
            DB.wear[pid] = vals;
          } else {
            DB.wear[pid] = vals[0];
          }
          changed.push(part.name + '→' + (Array.isArray(DB.wear[pid]) ? DB.wear[pid].join('+') : DB.wear[pid]));
        }
      }
      if (!changed.length) return { ok: false, summary: '要换什么？传 part+value、theme，或 clear=true' };
      applySkin(true);
      return { ok: true, summary: '换好啦：' + changed.join('；'),
               data: { wear: Object.assign({}, DB.wear), theme: DB.theme || '原色' } };
    }
  };

  window.__toolExec = function (payload) {
    let p = payload;
    if (typeof p === 'string') { try { p = JSON.parse(p); } catch (e) { return { ok: false, summary: '参数解析失败' }; } }
    const name = String((p && p.name) || '');
    // v188/v189：这些工具的写入计算已搬进 Python，统一经 learn_apply 落库；
    // 任何绕过 Python 直调网页的旧路径都在这里被挡下，绝不双写。
    const PY_OWNED = [
      'memory_add', 'memory_delete', 'memory_update', 'plan_apply',
      'todo_add', 'todo_update', 'todo_done', 'todo_delete',
      'todo_entry_add', 'todo_entry_toggle', 'todo_entry_delete',
      'due_add', 'due_update', 'due_delete', 'countdown_add',
      'course_add', 'course_update', 'course_delete', 'inbox_ack',
      'mistake_add', 'mistake_delete', 'mistake_review', 'mistake_check',
      'checkin_add', 'checkin_mark',
      'schedule_add', 'schedule_update', 'schedule_delete', 'reminder_add',
      'goal_add', 'goal_update', 'persona_set', 'diary_save',
      'focus_start', 'focus_recall', 'day_log',
      'sprint_start', 'sprint_day', 'sprint_check',
      'week_mark'
    ];
    if (PY_OWNED.indexOf(name) >= 0) return { ok: false, name: name, code: 'E_PY_OWNED', summary: '这个工具已交给 Python 处理' };
    const fn = TOOL_IMPL[name];
    if (!fn) return { ok: false, summary: '没有这个工具：' + name };
    try {
      const r = fn((p && p.args) || {}) || {};
      r.name = name;
      return r;
    } catch (e) {
      return { ok: false, name: name, summary: '工具出错：' + String((e && e.message) || e).slice(0, 120) };
    }
  };

  const liveToolArgs = new Map();
  window.__agentEvent = function (ev) {
    const log = $('chatLog');
    if (!log || !ev) return;
    if (ev.type === 'tool_start') {
      const aid = String(ev.id || ev.name || '');
      const argsBrief = toolArgBrief(ev.args);
      if (aid) liveToolArgs.set(aid, argsBrief);
      const d = document.createElement('div');
      d.className = 'msg act live';
      d.dataset.aid = aid;
      d.textContent = toolTraceLine(ev.name, '', null, argsBrief);
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
      try { setExp('感叹号', 2000); } catch (e) { /* ignore */ }
      return;
    }
    if (ev.type === 'tool_result') {
      const id = String(ev.id || ev.name || '');
      const nodes = log.querySelectorAll('.msg.act.live');
      let node = null;
      for (let i = nodes.length - 1; i >= 0; i--) {
        if (nodes[i].dataset.aid === id) { node = nodes[i]; break; }
      }
      const argsBrief = ev.args ? toolArgBrief(ev.args) : (liveToolArgs.get(id) || '');
      liveToolArgs.delete(id);
      const summary = String(ev.summary || '');
      const line = toolTraceLine(ev.name, summary, ev.ok !== false, argsBrief);
      if (node) {
        node.classList.remove('live');
        node.classList.toggle('bad', ev.ok === false);
        node.textContent = line;
      }
      // v199 F6-1：工具失败给委屈表情，成功回合末回待机（由 finish/backToIdle 接管）
      try { if (ev.ok === false) setExp('悲伤', 2600); } catch (e) { /* ignore */ }
      pushMsg('act', line.slice(0, 300), {
        tool: { name: ev.name, args: argsBrief, ok: ev.ok !== false, summary: summary.slice(0, 240) }
      });
      return;
    }
    if (ev.type === 'note') {
      pushMsg('act', '· ' + String(ev.text || ''));
      return;
    }
    if (ev.type === 'approve') {
      const meta = { token: ev.token || '', desc: ev.desc || '', name: ev.name || '' };
      if (ev.permKey) meta.permKey = ev.permKey;
      if (ev.permLabel) meta.permLabel = ev.permLabel;
      if (ev.rememberable) meta.rememberable = true;
      if (ev.action_id) meta.action_id = ev.action_id;
      if (ev.run_id) meta.run_id = ev.run_id;
      if (ev.step !== undefined && ev.step !== null) meta.step = Number(ev.step) || 0;
      pushMsg('approve', JSON.stringify(meta));
      chatRender();
      // 收起态看不到面板，只能先提醒一句；点头的操作在「更多 → 任务与审批」里
      if (document.body.classList.contains('collapsed')) {
        showBubble('有个操作等你点头，展开看一眼', 4200);
      }
      return;
    }
  };

  /* ---- 审批：聊天卡和任务面板共用一条路 ---- */
  function approveMeta(token) {
    const list = getChat();
    for (let i = list.length - 1; i >= 0; i--) {
      if (list[i].role !== 'approve') continue;
      let meta = {};
      try { meta = JSON.parse(list[i].text); } catch (err) { meta = {}; }
      if (meta.token === token) return meta;
    }
    return null;
  }
  function doApprove(token, yes) {
    const a = api();
    const lc = LOCAL_CARDS[token];
    const meta0 = approveMeta(token) || {};
    const aid = String(meta0.action_id || '').trim();
    const rememberEl = document.querySelector('[data-remember="' + token + '"]');
    const wantRemember = !!(yes && rememberEl && rememberEl.checked && meta0.permKey &&
      a && typeof a.approval_policy_allow === 'function');
    let call;
    if (aid && a && a.action_apply) {
      call = a.action_apply(aid, !!yes);
    } else if (lc) {
      call = yes
        ? (a && a.learn_apply
          ? a.learn_apply(Object.assign({ op_id: 'local:' + token }, lc))
          : (window.__learnApi ? window.__learnApi.apply(Object.assign({ op_id: 'local:' + token }, lc)) : null))
        : { ok: true, summary: '先不做' };
    } else {
      call = yes
        ? (a && a.approve ? a.approve(token) : null)
        : (a && a.reject ? a.reject(token) : null);
    }
    return Promise.resolve(call).then(r => {
      const actionOk = yes && (!r || r.ok !== false);
      const grantP = (actionOk && wantRemember)
        ? Promise.resolve(a.approval_policy_allow({ key: meta0.permKey })).catch(() => null)
        : null;
      return Promise.resolve(grantP).then(g => {
        const list = getChat();
        for (let i = list.length - 1; i >= 0; i--) {
          if (list[i].role !== 'approve') continue;
          let meta = {};
          try { meta = JSON.parse(list[i].text); } catch (err) { meta = {}; }
          if (meta.token !== token || meta.done) continue;
          meta.done = yes ? ((!r || r.ok !== false) ? 'yes' : 'err') : 'no';
          meta.summary = (r && (r.summary || r.err || (r.result && (r.result.summary || r.result.err)))) || '';
          if (g && g.ok) meta.remembered = true;
          list[i].text = JSON.stringify(meta);
          break;
        }
        const detail = (r && (r.summary || r.err || (r.result && (r.result.summary || r.result.err)))) || '';
        const rememberText = (g && g.ok) ? '；以后这类直接执行' : '';
        pushMsg('act', '[本地·确认] ' + (yes ? (r && r.ok === false ? '没成：' : '允许了：') : '取消了：') +
          detail + (yes ? rememberText : ''), {
            tool: {
              name: yes ? 'approval_allow' : 'approval_reject',
              args: meta0.name ? '动作=' + meta0.name : '',
              ok: yes ? !(r && r.ok === false) : true,
              summary: detail || (yes ? '已处理确认卡' : '已取消操作')
            }
          });
        if (lc) {
          delete LOCAL_CARDS[token];
          if (yes && typeof cwSnapRefresh === 'function' && document.body.classList.contains('chatonly')) cwSnapRefresh();
        }
        saveDB();
        chatRender();
        renderTasks();
        if (yes && typeof renderApprovalPerms === 'function') renderApprovalPerms();
        return r;
      });
    }).catch(() => null);
  }

  /* ---- 小窗轻对话（v123，v127 改成「气泡 → 点开成输入行」）----
     收起态底栏左边是一颗写着「说一句…」的气泡，点它才展开输入行；
     发完/失焦/Esc 又缩回气泡，草稿留在 input 里不丢。 */
  function miniMode(open) {
    const box = $('miniChat'), inp = $('miniInput'), bar = $('miniBar'), say = $('miniSay');
    if (!box) return;
    box.classList.toggle('open', !!open);
    if (bar) bar.classList.toggle('open', !!open);   // 展开时时间框收窄，把宽度让给输入
    if (say) {
      const lb = say.querySelector('span');
      if (lb) lb.textContent = (!open && inp && inp.value.trim()) ? inp.value.trim() : '说一句…';
    }
    if (open) setTimeout(() => { try { inp.focus(); } catch (e) { /* ignore */ } }, 60);
    syncMiniBarH();
    setTimeout(refreshHitRects, 30);
    setTimeout(refreshHitRects, 200);
  }
  /* 底栏窄了会换行（v143）：把实际高度写进 CSS 变量，今天/本周卡片据此上移，别压住底栏 */
    // 底栏窄了会换行（v143）：把实际高度写进 CSS 变量，今天/本周卡片据此上移，别压住底栏
  function syncMiniBarH() {
    const bar = $('miniBar');
    const h = (bar && !bar.hidden) ? Math.round(bar.getBoundingClientRect().height) : 0;
    try { document.documentElement.style.setProperty('--miniBarH', h + 'px'); } catch (e) { /* ignore */ }
    return h;
  }
  window.__miniBarH = syncMiniBarH;
  window.__miniMode = miniMode;      // v143：验收要稳定打开输入行，不靠焦点
  function miniBusy(on) {
    const box = $('miniChat'), inp = $('miniInput'), btn = $('miniSend');
    if (box) box.classList.toggle('busy', !!on);
    if (inp) inp.disabled = !!on;
    if (btn) btn.disabled = !!on;
  }
  function bindMini() {
    const inp = $('miniInput'), btn = $('miniSend'), say = $('miniSay');
    const fire = () => {
      const v = inp ? inp.value : '';
      if (chatSend(v, true) && inp) { inp.value = ''; miniMode(false); }
    };
    if (say) say.addEventListener('click', () => miniMode(true));
    if (btn) btn.addEventListener('click', fire);
    const bar = $('miniBar');
    if (bar && window.ResizeObserver) {
      try { new ResizeObserver(syncMiniBarH).observe(bar); } catch (e) { /* ignore */ }
    }
    if (inp) {
      inp.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); fire(); }
        if (e.key === 'Escape') { e.preventDefault(); inp.blur(); miniMode(false); }
      });
      // 点别处（或点了角色）就收回气泡；正在等回复时不收，免得看不到「在说…」
      inp.addEventListener('blur', () => {
        setTimeout(() => {
          const box = $('miniChat');
          if (!box || box.classList.contains('busy')) return;
          if (inp.value.trim()) return;
          miniMode(false);
        }, 220);
      });
    }
  }

  /* ---- v140 小窗「今天」：下一节课 / 最近截止 / 今天要做 ----
     收起态底栏多一颗「今天」，点开是一张小卡片；点里面的待办直接开始专注，
     这一轮记在那个待办名下，结束回小窗问一句回顾。 */
  function todayTodos() {
    const ds = todayKey();
    return (DB.todos || []).filter(t => {
      if (t.done) return false;
      if (t.date) return t.date <= ds;
      if (t.at) return t.at.slice(0, 10) <= ds;
      return true;                     // 没定时间的也算今天能做
    }).sort((a, b) => {
      const ka = a.at || (a.date ? a.date + 'T23:59' : '9999');
      const kb = b.at || (b.date ? b.date + 'T23:59' : '9999');
      return ka < kb ? -1 : (ka > kb ? 1 : 0);
    });
  }
  function nextDueInfo() {
    return (DB.dues || []).map(d => ({ ...d, diff: dayDiff(d.date) }))
      .filter(d => d.diff >= 0).sort((a, b) => a.diff - b.diff)[0] || null;
  }
  function nextClassToday() {
    const nx = nextCourseInfo(getCourses());
    if (!nx) return null;
    const when = nx.off === 0 ? '今天' : (nx.off === 1 ? '明天' : WD_NAMES[nx.day - 1]);
    return {
      name: nx.c.name, today: nx.off === 0,
      meta: when + ' ' + nx.c.start + (nx.c.place ? ' · ' + nx.c.place : '')
    };
  }
  function todoWhen(t) {
    if (t.date) {
      const dd = dayDiff(t.date);
      return dd < 0 ? '逾期 ' + (-dd) + ' 天' : (dd === 0 ? '今天' : (dd === 1 ? '明天' : ''));
    }
    if (t.at) {
      const dd = dayDiff(t.at.slice(0, 10));
      return (dd < 0 ? '逾期 ' : (dd === 0 ? '今天 ' : (dd === 1 ? '明天 ' : ''))) + t.at.slice(11, 16);
    }
    return '';
  }
  function todayCks() {
    const ds = todayKey();
    return getTasks().map(t => ({ t: t, done: taskDone(t, ds) }))
      .sort((a, b) => (a.done ? 1 : 0) - (b.done ? 1 : 0));
  }

  /* ================= §15 有期限小计划：今天页打卡块内一行 + 小窗单日面板 ================= */
  let sprintDetailData = null;
  let sprintEditDay = '';
  let sprintReqSeq = 0;
  let sprintSaving = false;

  function sprintApiApply(op) {
    const a = api();
    if (!a || typeof a.learn_apply !== 'function') {
      return Promise.resolve({ ok: false, err: '这个版本没有写入桥，重启一次再试' });
    }
    const payload = Object.assign({ op_id: 'sprint-ui:' + uid(), win: WIN_TAG }, op || {});
    return Promise.resolve(a.learn_apply(payload)).catch(e => ({
      ok: false, err: (e && e.message) || String(e)
    }));
  }

  function sprintDateShift(day, delta) {
    const d = new Date(String(day) + 'T00:00:00');
    if (isNaN(d.getTime())) return todayKey();
    d.setDate(d.getDate() + Number(delta || 0));
    return ymd(d);
  }

  function sprintDayLabel(day) {
    const d = new Date(String(day) + 'T00:00:00');
    if (isNaN(d.getTime())) return String(day || '');
    const names = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
    return day.slice(5).replace('-', '/') + ' ' + names[d.getDay()];
  }

  function renderSprintOverview() {
    const box = $('tpSprints');
    if (!box) return;
    const rows = Array.isArray(DB.sprints) ? DB.sprints.filter(x => x && x.id) : [];
    if (!rows.length) { box.innerHTML = ''; return; }
    box.innerHTML = rows.slice(0, 3).map(sp => {
      const done = Number(sp.todayDone) === 1;
      const state = done ? '今天已打卡'
        : (Number(sp.todayDone) === 0 ? '今天记为没做' : '第 ' + (sp.dayIndex || 0) + '/' + (sp.totalDays || 0) + ' 天');
      return '<div class="tp-sprint' + (done ? ' done' : '') + '" data-sprint-id="' + esc(sp.id) + '" title="点开编辑当天计划和总结">'
        + '<div class="tsp-main"><b>' + esc(sp.title || '小计划') + '</b>'
        + '<em>' + esc(state) + ' · 连打 ' + (sp.streak || 0) + ' · 完成 ' + (sp.doneDays || 0) + ' 天</em></div>'
        + '<button type="button" class="tsp-check" data-sprint-check="' + esc(sp.id) + '" title="快速打卡">'
        + (done ? '✓' : '○') + '</button></div>';
    }).join('');
  }

  function refreshSprintOverview() {
    const a = api();
    if (!a || typeof a.learn_snapshot !== 'function') return Promise.resolve();
    return Promise.resolve(a.learn_snapshot()).then(snap => {
      if (!snap || snap.ok === false) return;
      DB.sprints = Array.isArray(snap.sprints) ? snap.sprints : [];
      renderSprintOverview();
      const pop = $('todayPop');
      if (pop && !pop.hidden) renderToday();
    }).catch(() => {});
  }

  function setSprintEditorOpen(open) {
    const pop = $('todayPop'), box = $('tpSprintEdit');
    if (!pop || !box) return;
    pop.classList.toggle('sprint-editing', !!open);
    box.hidden = !open;
    if (open) setTimeout(refreshHitRects, 40);
    else setTimeout(refreshHitRects, 40);
  }

  function renderSprintEditor() {
    const d = sprintDetailData;
    if (!d) return;
    const day = sprintEditDay || d.today;
    const row = (d.logs || []).find(x => x.day === day) || { plan: '', note: '', done: -1 };
    const dateEl = $('tseDate'), idxEl = $('tseIndex'), planEl = $('tsePlan'),
      noteEl = $('tseNote'), doneBtn = $('tseDone'), missBtn = $('tseMiss');
    if (dateEl) dateEl.textContent = sprintDayLabel(day);
    if (idxEl) {
      let idx = 0;
      if (day < d.start) idx = 0;
      else if (day > d.end) idx = d.totalDays;
      else idx = Math.round((new Date(day + 'T00:00:00') - new Date(d.start + 'T00:00:00')) / 86400000) + 1;
      idxEl.textContent = (d.title || '小计划') + ' · 第 ' + idx + '/' + d.totalDays + ' 天';
    }
    if (planEl && document.activeElement !== planEl) planEl.value = row.plan || '';
    if (noteEl && document.activeElement !== noteEl) noteEl.value = row.note || '';
    if (doneBtn) doneBtn.textContent = Number(row.done) === 1 ? '✓ 已完成' : '完成打卡';
    if (missBtn) missBtn.textContent = Number(row.done) === 0 ? '已记为没做' : '明确没做';
  }

  function openSprintEditor(sid, day) {
    const a = api();
    if (!a || typeof a.sprint_detail !== 'function') {
      showBubble('这个版本还没有小计划详情接口', 2600);
      return;
    }
    const seq = ++sprintReqSeq;
    sprintDetailData = null;
    sprintEditDay = day || todayKey();
    setSprintEditorOpen(true);
    const idx = $('tseIndex');
    if (idx) idx.textContent = '读取中…';
    Promise.resolve(a.sprint_detail(sid)).then(r => {
      if (seq !== sprintReqSeq) return;
      if (!r || r.ok === false || !r.data) {
        setSprintEditorOpen(false);
        showBubble((r && r.err) || '没读到这个小计划', 2600);
        return;
      }
      sprintDetailData = r.data;
      if (!sprintEditDay) sprintEditDay = r.data.today;
      renderSprintEditor();
    }).catch(e => {
      if (seq === sprintReqSeq) {
        setSprintEditorOpen(false);
        showBubble(String((e && e.message) || e), 2600);
      }
    });
  }

  function closeSprintEditor() {
    sprintReqSeq++;
    sprintDetailData = null;
    setSprintEditorOpen(false);
  }

  function sprintEditorSave(patch) {
    if (!sprintDetailData || sprintSaving) return Promise.resolve();
    sprintSaving = true;
    const planEl = $('tsePlan'), noteEl = $('tseNote');
    const payload = Object.assign({
      kind: 'sprint_day',
      sid: sprintDetailData.id,
      day: sprintEditDay,
      plan: planEl ? planEl.value : '',
      note: noteEl ? noteEl.value : ''
    }, patch || {});
    return sprintApiApply(payload).then(r => {
      sprintSaving = false;
      if (!r || r.ok === false) {
        showBubble((r && r.err) || '没存上', 2600);
        return r;
      }
      if (r.data) sprintDetailData = r.data;
      renderSprintEditor();
      refreshSprintOverview();
      showBubble(r.summary || '记下了', 1800);
      return r;
    }).catch(e => {
      sprintSaving = false;
      showBubble(String((e && e.message) || e), 2600);
      return { ok: false };
    });
  }

  function sprintQuickCheck(sid) {
    const sp = (DB.sprints || []).find(x => String(x.id) === String(sid));
    if (!sp) return;
    const nextDone = Number(sp.todayDone) === 1 ? -1 : 1;
    sprintApiApply({ kind: 'sprint_check', sid: sid, done: nextDone }).then(r => {
      if (!r || r.ok === false) {
        showBubble((r && r.err) || '打卡失败', 2600);
        return;
      }
      if (r.data) sprintDetailData = r.data;
      refreshSprintOverview();
      showBubble(r.summary || (nextDone === 1 ? '打卡成功' : '已撤销今天打卡'), 2200);
    });
  }
  /* v155：日历页下面那条「下一步」——从下一节课 / 临近截止 / 待办里挑最该现在做的一件。
     只挑一件：今天的课优先（马上要出门），其次今晚或明天截止，再其次最早的那件待办。 */
  function nextUpPick() {
    const nx = nextClassToday(), due = nextDueInfo(), list = todayTodos();
    if (nx && nx.today) {
      return { kind: 'course', text: nx.name, meta: nx.meta.replace('今天 ', ''), act: '看课表', soon: true };
    }
    if (due && due.diff <= 1) {
      return { kind: 'due', text: due.name,
        meta: due.diff === 0 ? '今晚截止' : '明天截止', act: '看倒数', soon: true };
    }
    if (list.length) {
      const t = list[0];
      return { kind: 'todo', id: t.id, text: t.text, meta: todoWhen(t) || '今天', act: '开始', soon: false };
    }
    if (due) {
      return { kind: 'due', text: due.name, meta: '还有 ' + due.diff + ' 天', act: '看倒数', soon: due.diff <= 3 };
    }
    return { kind: 'none', text: '今天没有安排', meta: '', act: '加待办', soon: false };
  }
  function renderNextUp() {
    const box = $('nextUp'), txt = $('nuText'), mt = $('nuMeta'), btn = $('nuBtn');
    if (!box || !txt) return null;
    const it = nextUpPick();
    box.classList.toggle('soon', !!it.soon);
    txt.textContent = it.text;
    txt.title = it.text;
    if (mt) mt.textContent = it.meta || '';
    if (btn) {
      btn.textContent = it.act;
      btn.hidden = it.kind === 'none' && !it.act;
      btn.dataset.nuKind = it.kind;
      btn.dataset.nuId = it.id || '';
    }
    return it;
  }
  function nextUpAct() {
    const it = nextUpPick();
    if (it.kind === 'todo') { startFocusTodo(it.id); return true; }
    if (it.kind === 'course') { goView('more'); subShow('course'); return true; }
    if (it.kind === 'due') { goView('more'); subShow('due'); return true; }
    goView('todo');
    const inp = $('todoInput');
    if (inp) setTimeout(() => { try { inp.focus(); } catch (e) { /* ignore */ } }, 60);
    return true;
  }
  function renderToday() {
    const list = todayTodos();
    const cks = todayCks();
    const sprintRows = Array.isArray(DB.sprints) ? DB.sprints : [];
    const sprintOpen = sprintRows.filter(x => Number(x.todayDone) !== 1).length;
    const ckOpen = cks.filter(x => !x.done).length + sprintOpen;
    const nx = nextClassToday(), due = nextDueInfo();
    const nEl = $('todayBtnN'), sum = $('tpSummary'), todosEl = $('tpTodos');
    if (nEl) {
      const n = list.length + ckOpen;
      nEl.hidden = !n;
      nEl.textContent = n;
    }
    if (sum) {
      const bits = [];
      if (nx && nx.today) bits.push('下节课 ' + nx.meta.replace('今天 ', ''));
      if (list.length) bits.push(list.length + ' 件要做');
      if (ckOpen) bits.push(ckOpen + ' 个打卡');
      if (!list.length && !ckOpen) bits.push('没有待办');
      sum.textContent = bits.join(' · ');
    }
    const nxt = $('tpNext'), nxtM = $('tpNextMeta'), row = nxt && nxt.closest('.tp-row');
    if (nxt) {
      nxt.textContent = nx ? nx.name : '接下来 7 天没课';
      if (nxtM) nxtM.textContent = nx ? nx.meta : '';
      if (row) row.classList.toggle('soon', !!(nx && nx.today));
    }
    const du = $('tpDue'), duM = $('tpDueMeta'), drow = du && du.closest('.tp-row');
    if (du) {
      du.textContent = due ? due.name : '没有临近的事';
      if (duM) duM.textContent = due ? (due.diff === 0 ? '就是今天' : '还有 ' + due.diff + ' 天 · ' + due.date.slice(5).replace('-', '/')) : '';
      if (drow) drow.classList.toggle('soon', !!(due && due.diff <= 3));
    }
    const tn = $('tpTodoN');
    if (tn) tn.textContent = list.length ? ' ' + list.length + ' 件' : '';
    if (todosEl) {
      const narrow = document.body.classList.contains('collapsed');
      let picked = list;
      if (narrow && fx.running && fxBind && fxBind.id) {
        const cur = list.filter(t => t.id === fxBind.id)[0];
        picked = cur ? [cur].concat(list.filter(t => t.id !== fxBind.id)) : list;
      }
      // v218：按用户要求直接列出今天全部待办（弹层列表自身滚动），不再折叠成 1/3 条。
      const cap = 200;
      // v194：行 DOM 交给 TodayList.vue；这里只负责折叠态置顶/截断和视图模型。
      const rows = picked.slice(0, cap).map(t => {
        const w = todoWhen(t);
        return { id: t.id, text: t.text, when: w, od: !!w && w.indexOf('逾期') === 0 };
      });
      if (window.__tpLists && window.__tpLists.todos) window.__tpLists.todos(rows);
      const all = $('tpAll');
      if (all) {
        all.hidden = !list.length;
        all.textContent = list.length > cap
          ? '查看全部 ' + list.length + ' 件待办 ›'
          : '打开完整待办页管理 ›';
      }
    }
    const ckN = $('tpCkN'), cksEl = $('tpCks');
    if (ckN) ckN.textContent = cks.length ? ' ' + (cks.length - ckOpen) + '/' + cks.length : '';
    if (cksEl) {
      // v194：打卡行同样交给 TodayList.vue。
      const rows = cks.map(x => ({
        id: x.t.id,
        name: x.t.name,
        done: !!x.done,
        streak: taskStreak(x.t)
      }));
      if (window.__tpLists && window.__tpLists.cks) window.__tpLists.cks(rows);
    }
    renderSprintOverview();
    renderWeek();
  }
  function ckStartFocus(id) {
    const ck = getTasks().find(x => x.id === id);
    if (!ck) return false;
    if (fx.running) {
      todayOpen(false);
      if (!document.body.classList.contains('collapsed')) goView('focus');
      showBubble('这一轮还在走，先看本轮计时', 2400);
      return false;
    }
    const wasDone = taskDone(ck, todayKey());
    if (!wasDone) toggleCheckin(todayKey(), id);      // 先打卡，再进专注
    todayOpen(false);
    miniMode(false);
    focusOp('focus_start', { ck_id: id, minutes: fxCfg.work }).then(res => {
      if (res && res.ok) {
        showBubble((wasDone ? '再来一轮专注：' : '打卡成功，开始专注：') + ck.name
          + '（' + fxCfg.work + ' 分钟）', 3400);
      } else if (res && res.err) showBubble(res.err, 2600);
      renderToday();
    });
    return true;
  }
  function addTodayCk() {
    const inp = $('tpCkInput');
    const name = String((inp && inp.value) || '').trim().slice(0, 12);
    if (!name) return false;
    snapshot();
    getTasks().push({ id: uid(), name: name, since: todayKey(), days: {} });
    if (inp) inp.value = '';
    saveDB(); renderCheckin(); renderCalendar(); renderToday();
    showBubble('加了打卡「' + name + '」，点它就能打卡并开始专注', 3000);
    return true;
  }
  /* ---- v142 小窗「本周」：往后看七天，课程 / 截止 / 未完成待办一处看完 ----
     第一版只做列表和「移到明天」，不在这里改时间；打开桌宠就知道接下来忙什么。 */
  function nextSevenDays() {
    const out = [];
    const base = new Date(); base.setHours(0, 0, 0, 0);
    for (let i = 0; i < 7; i++) {
      const d = new Date(base); d.setDate(base.getDate() + i);
      out.push({ ds: ymd(d), d: d, off: i });
    }
    return out;
  }
  function weekCoursesOn(ds) {
    const wd = ((new Date(ds + 'T00:00:00').getDay() + 6) % 7) + 1;
    const wk = weekOfOnlyDate(ds);
    return getCourses().filter(c => c.day === wd && courseActive(c, wk, ds))
      .sort((a, b) => hm2min(a.start) - hm2min(b.start));
  }
  // v211 / 总表 13.4：本周页按自然周（周一到周日）分组，只显示日期落在当天的
  // 未完成待办；没写日期的不算本周，上周及更早的逾期在「今天」页标红，不堆进本周。
  function weekDayKeys() {
    const mon = weekStart();
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(mon);
      d.setDate(mon.getDate() + i);
      return ymd(d);
    });
  }
  function weekTodosOn(ds) {
    return (DB.todos || []).filter(t => {
      if (t.done) return false;
      const d = t.date || (t.at ? String(t.at).slice(0, 10) : '');
      return d === ds;
    }).sort((a, b) => {
      const ka = a.at || (a.date ? a.date + 'T23:59' : '9999');
      const kb = b.at || (b.date ? b.date + 'T23:59' : '9999');
      return ka < kb ? -1 : (ka > kb ? 1 : 0);
    });
  }
  function weekDuesOn(ds) {
    return (DB.dues || []).filter(x => x.date === ds);
  }
  function lastWeekSummary() {
    const mon = weekStart(); const start = new Date(mon); start.setDate(mon.getDate() - 7);
    const end = new Date(start); end.setDate(start.getDate() + 6);
    const a = ymd(start), b = ymd(end);
    const rounds = (DB.focus || []).filter(r => r.d >= a && r.d <= b);
    if (!rounds.length) return { text: '上周还没有专注记录', n: 0, min: 0 };
    const min = rounds.reduce((s, r) => s + (r.min || 0), 0);
    return { text: '上周 ' + rounds.length + ' 轮 · ' + min + ' 分钟', n: rounds.length, min: min };
  }
  function renderWeek() {
    const body = $('wkpBody'), sum = $('wkpSummary'), nEl = $('weekBtnN'), last = $('wkpLast');
    if (!body) return;
    const keys = weekDayKeys();
    const tk = todayKey();
    const tmr = (() => { const d = new Date(); d.setDate(d.getDate() + 1); return ymd(d); })();
    let totalTasks = 0;
    // v211 / 总表 13.4：本周页只放待办，不再混课程/截止；不下发 mv，前端不渲染改期按钮。
    const vm = keys.map(ds => {
      const todos = weekTodosOn(ds);
      totalTasks += todos.length;
      const wd = WD_NAMES[((new Date(ds + 'T00:00:00').getDay() + 6) % 7)];
      const label = ds === tk ? '今天' : (ds === tmr ? '明天' : wd);
      const lines = todos.map(t => {
        const over = ds < tk;
        const w = todoWhen(t);
        return {
          tag: '待办', mv: null, tid: t.id, over,
          text: t.text + (w ? ' · ' + w : '')
        };
      });
      return { ds, label, md: ds.slice(5).replace('-', '/'), lines };
    });
    if (window.__wkpPop && window.__wkpPop.setState) window.__wkpPop.setState({ days: vm });
    // v211 / 13.4：组件不输出 id，渲染后按顺序补 data-tid，供点击跳转定位。
    const flatIds = vm.reduce((acc, d) => acc.concat(d.lines.map(l => l.tid)), []);
    requestAnimationFrame(() => {
      document.querySelectorAll('#weekPop .wkp-line').forEach((n, i) => {
        if (flatIds[i]) n.dataset.tid = flatIds[i];
      });
    });
    if (sum) sum.textContent = totalTasks ? ('本周 ' + totalTasks + ' 件待办') : '本周还没有安排待办';
    if (nEl) {
      const n = totalTasks;
      nEl.hidden = !n;
      nEl.textContent = n;
    }
    const lw = lastWeekSummary();
    if (last) last.textContent = lw.text + ' · 翻周报能看明细';
  }
  function moveTodoToTomorrow(id) {
    const t = (DB.todos || []).filter(x => x.id === id)[0];
    if (!t) return false;
    const d = new Date(); d.setDate(d.getDate() + 1);
    const ds = ymd(d);
    if (t.at) {
      const hm = String(t.at).slice(11, 16) || '09:00';
      t.at = ds + 'T' + hm;
      delete t.date;
    } else {
      t.date = ds;
    }
    saveDB();
    renderTodo(); renderToday(); renderWeek();
    showBubble('挪到明天了：' + String(t.text).slice(0, 12), 2200);
    return true;
  }
  function weekOpen(open) {
    const pop = $('weekPop');
    if (!pop) return false;
    if (open) {
      renderWeek();
      const tp = $('todayPop'); if (tp) tp.hidden = true;
      const rc = $('miniRecall'); if (rc) rc.hidden = true;
    }
    pop.hidden = !open;
    setTimeout(refreshHitRects, 40);
    return !pop.hidden;
  }
  // v211 / 13.4：从本周点一条 → 切到待办页并按 id 高亮。待办行的「完成」按钮
  // 自带 data-done="<id>"，用它最近的 .cwp-item 定位；cwFetch 回来会重画一次，
  // 所以在短轮询里允许补闪，不依赖一次性节点。
  function highlightTodoById(id) {
    if (!id) return;
    let flashes = 0, lastAt = 0, tries = 0;
    const tick = () => {
      tries += 1;
      const btn = document.querySelector('#cwTodoVue [data-done="' + (window.CSS && CSS.escape ? CSS.escape(id) : id) + '"]');
      const row = btn ? btn.closest('.cwp-item') : null;
      if (row) {
        try { row.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) { row.scrollIntoView(); }
        const now = Date.now();
        if (flashes < 2 && now - lastAt > 500 && row.animate) {
          lastAt = now; flashes += 1;
          try {
            row.animate(
              [{ boxShadow: '0 0 0 2px rgba(59,94,168,.9)', background: 'rgba(233,239,250,.95)' },
               { boxShadow: '0 0 0 0 rgba(59,94,168,0)', background: 'transparent' }],
              { duration: 1800, easing: 'ease-out' });
          } catch (e) { /* 动画不可用时静默 */ }
        }
      }
      if (tries < 22) setTimeout(tick, 130);
    };
    setTimeout(tick, 60);
  }
  function jumpWeekTodo(id) {
    if (!id) return;
    weekOpen(false);
    try { cwShow('todo'); } catch (e) { /* cw 未就绪时忽略 */ }
    highlightTodoById(id);
  }
  function bindWeek() {
    const btn = $('weekBtn'), pop = $('weekPop');
    if (btn) btn.addEventListener('click', () => weekOpen(pop && pop.hidden));
    const close = $('wkpClose');
    if (close) close.addEventListener('click', () => weekOpen(false));
    if (pop) pop.addEventListener('click', e => {
      const mv = e.target.closest('[data-mv]');
      if (mv) { moveTodoToTomorrow(mv.dataset.mv); return; }
      const line = e.target.closest('.wkp-line[data-tid]');
      if (line) jumpWeekTodo(line.dataset.tid);
    });
  }
  window.__weekState = function () {
    return {
      open: !!($('weekPop') && !$('weekPop').hidden),
      summary: ($('wkpSummary') || {}).textContent || '',
      last: ($('wkpLast') || {}).textContent || '',
      days: weekDayKeys().map(ds => ({
        ds,
        todos: weekTodosOn(ds).map(t => ({ id: t.id, text: t.text, when: todoWhen(t) })),
      })),
    };
  };
  window.__weekMove = moveTodoToTomorrow;

  function todayOpen(open) {
    const pop = $('todayPop');
    if (!pop) return false;
    if (open) {
      closeSprintEditor();
      renderToday();
      refreshSprintOverview();
      const wp = $('weekPop');
      if (wp) wp.hidden = true;
      const rc = $('miniRecall');
      if (rc) rc.hidden = true;
    }
    pop.hidden = !open;
    setTimeout(refreshHitRects, 40);
    return !pop.hidden;
  }
  function startFocusTodo(id, mins) {
    const t = (DB.todos || []).filter(x => x.id === id)[0];
    if (!t) return false;
    if (fx.running) {
      todayOpen(false);
      if (!document.body.classList.contains('collapsed')) goView('focus');
      showBubble('这一轮还在走，先看本轮计时', 2400);
      return false;
    }
    const use = Math.max(1, Math.min(120, Number(mins) || fxCfg.work));
    todayOpen(false);
    miniMode(false);
    focusOp('focus_start', { id: id, minutes: use }).then(res => {
      if (res && res.ok) {
        showBubble('开始专注：' + t.text + '（' + use + ' 分钟）', 3200);
      } else if (res && res.code === 'E_RUNNING') {
        if (!document.body.classList.contains('collapsed')) goView('focus');
        showBubble('这一轮还在走，先看本轮计时', 2400);
      } else if (res && res.err) {
        showBubble(res.err, 2600);
      }
      renderToday();
    });
    return true;
  }
  let miniRecallAt = 0, miniRecallDirty = false;   // 只有主人真在这格里打过字，才把内容写回那一轮
  function askMiniRecall(rec) {
    const box = $('miniRecall'), lb = $('miniRecallLabel'), inp = $('miniRecallText');
    if (!box || !rec) return false;
    miniRecallAt = rec.at;
    miniRecallDirty = false;
    if (lb) lb.textContent = (rec.todo ? '「' + rec.todo + '」' : '') + rec.min + ' 分钟，这轮学了什么？';
    if (inp) inp.value = rec.recall || '';
    box.hidden = false;
    renderFxEnd();
    const pop = $('todayPop');
    if (pop) pop.hidden = true;
    setTimeout(() => { try { inp.focus(); } catch (e) { /* ignore */ } }, 90);
    setTimeout(refreshHitRects, 60);
    return true;
  }
  function saveMiniRecall() {
    const inp = $('miniRecallText'), box = $('miniRecall');
    const round = (DB.focus || []).find(r => String(r.at) === String(miniRecallAt));
    /* 这格可能只是「结束那会儿」自动摊开的旧内容；主人没动过就别拿空值把别处写的回顾冲掉 */
    if (round && miniRecallDirty) {
      round.recall = String((inp && inp.value) || '').trim().slice(0, 120);
      saveDB();
    }
    miniRecallDirty = false;
    if (box) box.hidden = true;
    renderWeekly();
    if (round && round.recall) showBubble('记下了，周报会带上这句', 2400);
    setTimeout(refreshHitRects, 40);
    return !!(round && round.recall);
  }
  function bindToday() {
    const btn = $('todayBtn'), pop = $('todayPop');
    if (btn) btn.addEventListener('click', () => {
      const open = pop && pop.hidden;
      todayOpen(open);
    });
    const close = $('tpClose');
    if (close) close.addEventListener('click', () => todayOpen(false));
    if (pop) pop.addEventListener('click', e => {
      const spCk = e.target.closest('[data-sprint-check]');
      if (spCk) { e.stopPropagation(); sprintQuickCheck(spCk.dataset.sprintCheck); return; }
      const sp = e.target.closest('[data-sprint-id]');
      if (sp) { openSprintEditor(sp.dataset.sprintId); return; }
      const ck = e.target.closest('[data-tck]');
      if (ck) { ckStartFocus(ck.dataset.tck); return; }
      const row = e.target.closest('[data-ttodo]');
      if (row) startFocusTodo(row.dataset.ttodo);
    });
    const tsePrev = $('tsePrev'), tseNext = $('tseNext'), tseClose = $('tseClose'),
      tseSave = $('tseSave'), tseDone = $('tseDone'), tseMiss = $('tseMiss');
    if (tsePrev) tsePrev.addEventListener('click', () => {
      if (!sprintDetailData) return;
      sprintEditDay = sprintDateShift(sprintEditDay || sprintDetailData.today, -1);
      renderSprintEditor();
    });
    if (tseNext) tseNext.addEventListener('click', () => {
      if (!sprintDetailData) return;
      sprintEditDay = sprintDateShift(sprintEditDay || sprintDetailData.today, 1);
      renderSprintEditor();
    });
    if (tseClose) tseClose.addEventListener('click', closeSprintEditor);
    if (tseSave) tseSave.addEventListener('click', () => sprintEditorSave({}));
    if (tseDone) tseDone.addEventListener('click', () => sprintEditorSave({ done: 1 }));
    if (tseMiss) tseMiss.addEventListener('click', () => sprintEditorSave({ done: 0 }));
    const addBtn = $('tpCkAdd'), ckInp = $('tpCkInput');
    if (addBtn) addBtn.addEventListener('click', addTodayCk);
    if (ckInp) {
      ckInp.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); addTodayCk(); }
      });
    }
    const save = $('miniRecallSave'), inp = $('miniRecallText');
    if (save) save.addEventListener('click', saveMiniRecall);
    if (inp) {
      inp.addEventListener('input', () => { miniRecallDirty = true; });
      inp.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); saveMiniRecall(); }
        if (e.key === 'Escape') { e.preventDefault(); $('miniRecall').hidden = true; refreshHitRects(); }
      });
    }
    /* v155：摘要只展示三件，剩下的去展开面板「待办」页看 */
    const all = $('tpAll');
    if (all) all.addEventListener('click', e => {
      e.stopPropagation();
      todayOpen(false);
      miniMode(false);
      goView('todo');
    });
  }
  /* v155：角色菜单（⋯）+ 日历页「下一步」。两处都只做一件事，键盘也能走。
     Esc 关菜单并把焦点还给触发按钮；点面板别处也收起来，避免浮层挡视线。 */
  function bindRoleMenu() {
    const btn = $('btnRole'), menu = $('roleMenu'), box = $('wbtns');
    if (!btn || !menu) return;
    const setOpen = open => {
      menu.hidden = !open;
      btn.setAttribute('aria-expanded', String(!!open));
      if (!open) { try { btn.focus({ preventScroll: true }); } catch (e) { btn.blur(); } }
      setTimeout(refreshHitRects, 30);
    };
    btn.addEventListener('click', e => {
      e.stopPropagation();
      setOpen(menu.hidden);
    });
    btn.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
        if (e.key !== 'Enter') e.preventDefault();
        setOpen(true);
        const first = menu.querySelector('.wb');
        if (first) first.focus();
      }
    });
    menu.addEventListener('click', e => {
      e.stopPropagation();
      if (e.target.closest('.wb')) setTimeout(() => setOpen(false), 80);
    });
    menu.addEventListener('keydown', e => {
      const items = Array.from(menu.querySelectorAll('.wb'));
      const i = items.indexOf(document.activeElement);
      if (e.key === 'Escape') { e.preventDefault(); setOpen(false); return; }
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') { e.preventDefault(); (items[(i + 1) % items.length] || btn).focus(); }
      if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); (items[(i - 1 + items.length) % items.length] || btn).focus(); }
      if (e.key === 'Tab') setTimeout(() => { if (!menu.contains(document.activeElement)) setOpen(false); }, 0);
    });
    document.addEventListener('click', e => {
      if (menu.hidden) return;
      if (!menu.contains(e.target) && !btn.contains(e.target)) setOpen(false);
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !menu.hidden) { e.preventDefault(); setOpen(false); }
    });
  }
  function bindNextUp() {
    const btn = $('nuBtn');
    if (btn) btn.addEventListener('click', e => { e.stopPropagation(); nextUpAct(); });
  }

  /* ================= v157：学习数据的窄接口（C 批） =================
     只给独立窗和 Agent 用。读走 snapshot()，写走 apply(op)：
     每次操作带一个 op_id，同一 ID 只落一次，重复提交回同一份结果；
     真正写成功才返回 ok，页面据此决定回执文案。 */
  function learnSnapshot() {
    const tk = todayKey(), nx = nextClassToday(), due = nextDueInfo();
    const list = DB.todos || [];
    const isOd = t => !t.done && ((t.date && t.date < tk) || (t.at && t.at.slice(0, 10) < tk));
    const wmon = ymd(weekStart());
    const wend = ymd(new Date(weekStart().getTime() + 6 * 86400000));
    return {
      ok: true,
      now: { date: tk, hm: pad(new Date().getHours()) + ':' + pad(new Date().getMinutes()) },
      todos: list.map(t => {
        const entries = Array.isArray(t.entries) ? t.entries : [];
        return {
          id: t.id, text: t.text, date: t.date || '', at: t.at || '',
          done: !!t.done, when: todoWhen(t), mk: (t.mkIds || []).length || 0,
          entryTotal: entries.length,
          entryDone: entries.filter(e => e && e.done).length,
          entries: entries.slice(-20).map(e => ({
            id: e.id, text: e.text || '', done: !!e.done, at: e.at || ''
          }))
        };
      }),
      today: list.filter(t => !t.done && ((t.date && t.date <= tk) || (!t.date && !t.at) || (t.at && t.at.slice(0, 10) <= tk))).map(t => t.id),
      overdue: list.filter(isOd).map(t => t.id),
      dues: (DB.dues || []).map(d => ({ id: d.id, name: d.name, date: d.date, diff: dayDiff(d.date) })),
      next: nx, due,
      focus: fx.running ? {
        todo: (fxBind && fxBind.text) || '', id: (fxBind && fxBind.id) || '',
        kind: (fxBind && fxBind.kind) || '', left: fx.left, totalSec: fx.total,
        minutes: Math.round((Number(fx.total) || 0) / 60), mode: fx.mode,
      } : null,
      focusToday: {
        rounds: (DB.focus || []).filter(r => r && r.d === tk).length,
        mins: focusMinsOn(tk),
        week: (DB.focus || []).filter(r => r && r.d >= wmon && r.d <= wend)
          .reduce((a, r) => a + (Number(r.min) || 0), 0),
      },
      /* 独立窗的周复盘靠这份原样对照，自己不读本地那份可能过期的存档 */
      weekStart: wmon,
      weekEnd: wend,
      weekRounds: (DB.focus || []).filter(r => r && r.d >= wmon && r.d <= wend)
        .map(r => ({ d: r.d, min: Number(r.min) || 0, at: r.at || 0, todo: r.todo || '',
                     todoId: r.todoId || '', recall: r.recall || '' })),
      focusRounds: (DB.focus || []).filter(r => r && r.d === tk).slice().reverse()
        .map(r => ({ todo: r.todo || '', min: Number(r.min) || 0, recall: r.recall || '',
                     at: r.at || 0, rev: Number(r.rev) || 0 })),
      /* v159：刚走完还没选「完成/再来/稍后」的那一轮，独立窗也要能接手 */
      ended: fxEnd ? {
        id: (fxEnd.bind && fxEnd.bind.id) || '',
        todo: (fxEnd.bind && fxEnd.bind.text) || '',
        kind: (fxEnd.bind && fxEnd.bind.kind) || '',
        mins: fxEnd.mins || 0,
        recAt: (fxEnd.rec && fxEnd.rec.at) || 0,
        recRev: Number(fxEnd.rec && fxEnd.rec.rev) || 0,
        recall: (fxEnd.rec && fxEnd.rec.recall) || '',
      } : null,
      cks: todayCks().map(x => ({ id: x.t.id, name: x.t.name, done: x.done })),
      /* 计划卡改时间时，独立窗也要能校验是否压到今天的课 */
      coursesToday: (getCourses() || []).filter(c => {
        if (!c || c.tba || !c.start) return false;
        if (Number(c.day) !== ((new Date().getDay() + 6) % 7 + 1)) return false;
        try { return courseActive(c, currentWeek(), tk); } catch (e) { return false; }
      }).map(c => ({ name: c.name, start: c.start, end: c.end || '' })),
    };
  }
  function learnApplyLocal(op) {
    /* v197：全部业务写入都已搬到 Python 领域服务（SQLite 事务 + 回执 + 域版本）。
       这个旧入口只留给探针和老调用方做兼容：一律拒绝，不再有任何网页侧写路径。
       不要从这里直接调 `__learnApi.apply`，那会绕回 Python 形成环。 */
    op = op || {};
    const oid = String(op.op_id || '').trim();
    if (!oid) return { ok: false, err: '缺少操作 ID' };
    const kind = String(op.kind || '');
    const OWNED = ['todo_add', 'todo_done', 'todo_update', 'focus_start', 'focus_decide',
                   'focus_recall', 'plan_apply', 'memory_add', 'memory_delete', 'memory_update',
                   'persona_set'];
    if (OWNED.indexOf(kind) >= 0) {
      return { ok: false, code: 'E_PY_OWNED',
               err: '这个操作的写入交给 Python 了，没有在网页侧执行' };
    }
    return { ok: false, err: '这个操作还不支持：' + kind };
  }
  if (!CHAT_ONLY) {
    window.__learnApplyLocal = learnApplyLocal;
    /* 旧名字留着给探针和老调用方：
       - snapshot 只是页面本地的只读视图（Python 每次写入都会推回来，两边一致）；
       - apply 转发给 Python，自己不再写数据。 */
    window.__learnApi = {
      snapshot() { return learnSnapshot(); },
      apply(op) {
        const a = api();
        if (a && typeof a.learn_apply === 'function') return a.learn_apply(op);
        return { ok: false, code: 'E_NO_BRIDGE', err: '这个版本没带写入接口，重启一次再试' };
      }
    };
  }

  /* ================= v183：学习域交回 Python 之后的两条窄接口 =================
     Python 负责数据（SQLite 事务 + 回执 + 域版本），网页负责界面：
     - __liveFocus：只交代计时器这一小段实时态（正在走的一轮、刚结束待决定的一轮）；
     - __domainSync：业务层提交成功后，把权威数据推回来，界面立刻用已提交的结果渲染。
     两个都不做写入，写入统一走 pywebview 的 learn_apply。 */
  /* v197：__liveFocus 已退役——计时器实时态改由 Python focus_live 域随快照下发，
     不再让 Python 反过来问网页。__domainSync 仍是权威数据推回的唯一入口。 */

  window.__domainSync = function (p) {
    if (!p || !p.domain) return { ok: false, err: 'bad payload' };
    if (CHAT_ONLY) {
      // 独立窗不落地权威值（避免旧快照盖草稿），但专注/待办这类变化要马上重取快照，
      // 不能只等 15s 轮询——否则别窗刚保存的回顾，冲突条要等很久才挂出来。
      // cwApplySnap 里的 staleSnap 守卫已经挡住「比本窗刚写的还旧」的快照。
      const dn = String(p.domain);
      if (dn === 'focus' || dn === 'focus_live' || dn === 'todos'
          || dn === 'checkin_tasks' || dn === 'checkins'
          || dn === 'sprints' || dn === 'sprint_logs') {
        if (window.__cwSyncTimer) clearTimeout(window.__cwSyncTimer);
        window.__cwSyncTimer = setTimeout(() => {
          window.__cwSyncTimer = 0;
          if (typeof window.cwSnapRefresh === 'function') { try { window.cwSnapRefresh(); } catch (e) { /* ignore */ } }
        }, 120);
      }
      return { ok: true };
    }
    const name = String(p.domain);
    const items = p.items;
    DB.domainRev = DB.domainRev || {};
    // v278：专注域推送带版本号，迟到的旧包不能把界面的新状态盖回去
    // （例如暂停包已生效后，更早的 running 包才到，会把计时器又拉起来）。
    const inRev = Number(p.rev) || 0;
    const seenRev = Number(DB.domainRev[name]) || 0;
    if ((name === 'focus_live' || name === 'focus') && inRev > 0 && seenRev > 0 && inRev < seenRev) {
      return { ok: true, stale: true };
    }
    // v185：业务层写入后把权威值推回，落到对应 DB 键并更新「已提交」标记，
    // 下一次 saveDB 不会把这份权威值再提交一遍。
    const SET = {
      todos: v => { DB.todos = v; },
      dues: v => { DB.dues = v; },
      focus: v => { DB.focus = v; },
      // v197：活跃轮次只由 Python 写，这里接住权威值供计时器对表（不参与 commitDomains）
      focus_live: v => { DB.focusLive = (v && typeof v === 'object' && !Array.isArray(v)) ? v : {}; },
      courses: v => { DB.courses = v; },
      schedules: v => { DB.sched = v; },
      checkin_tasks: v => { DB.ckTasks = v; },
      checkins: v => { DB.checkins = v; },
      mistakes: v => { DB.mistakes = v; },
      goals: v => { DB.goals = v; },
      inbox: v => { DB.inbox = v; },
      done_days: v => { DB.doneDays = v; },
      memory: v => { DB.mem = DB.mem || {}; DB.mem.items = v; },
      memory_core: v => { DB.mem = DB.mem || {}; DB.mem.core = v; },
      memory_file: v => { DB.memFile = v; },
      persona: v => { DB.persona = (v && typeof v === 'object' && !Array.isArray(v)) ? v : {}; },
      diary: v => { DB.diary = (v && typeof v === 'object' && !Array.isArray(v)) ? v : {}; }
    };
    let touchedRender = false;
    if (SET[name]) {
      SET[name](items);
      touchedRender = true;
      try { _committedDomain[name] = JSON.stringify(DOMAIN_PATHS[name]()); } catch (e) { /* ignore */ }
    }
    if (name === 'sprints' || name === 'sprint_logs') {
      try { refreshSprintOverview(); } catch (e) { /* ignore */ }
    }
    if (p.rev) DB.domainRev[name] = Number(p.rev) || 0;
    // 改过时间的待办允许再响一次（通知状态是界面的，不该跟着数据一起搬走）
    if (Array.isArray(p.touched) && p.touched.length) {
      try {
        p.touched.forEach(id => {
          if (!id) return;
          if (typeof notified !== 'undefined' && notified.delete) notified.delete(id);
          if (typeof saidForget === 'function') saidForget('todo:' + id);
        });
      } catch (e) { /* ignore */ }
    }
    if (touchedRender) {
      try { renderTodo(); renderCalendar(); renderToday(); } catch (e) { /* ignore */ }
      if (typeof renderDue === 'function') renderDue();
      if (typeof renderCheckin === 'function') renderCheckin();
      if (typeof renderMistake === 'function') renderMistake();
      if (typeof renderCourse === 'function') renderCourse();
      if (typeof renderMind === 'function') renderMind();
      if (name === 'focus') {
        // 回顾在别处改过时，把结束卡里那条记录换成权威版本
        if (fxEnd && fxEnd.rec) {
          const nr = (DB.focus || []).find(x => Number(x.at) === Number(fxEnd.rec.at));
          if (nr) fxEnd.rec = nr;
        }
        if (typeof renderFocusStats === 'function') renderFocusStats();
        if (typeof renderFxEnd === 'function') renderFxEnd();
      }
      if (name === 'focus_live' || name === 'focus') {
        if (typeof fxSyncFromDB === 'function') fxSyncFromDB();
      }
      if (name === 'persona') fillPerso();
      if (typeof renderNextUp === 'function') renderNextUp();
      if (typeof cwSnapRefresh === 'function') cwSnapRefresh();
      saveDB();
    }
    return { ok: true };
  };

  window.__todayState = function () {
    const nx = nextClassToday(), due = nextDueInfo();
    return {
      todos: todayTodos().map(t => ({ id: t.id, text: t.text, when: todoWhen(t) })),
      cks: todayCks().map(x => ({ id: x.t.id, name: x.t.name, done: x.done, streak: taskStreak(x.t) })),
      next: nx ? { name: nx.name, meta: nx.meta, today: nx.today } : null,
      due: due ? { name: due.name, diff: due.diff, date: due.date } : null,
      open: !document.getElementById('todayPop').hidden,
      badge: ($('todayBtnN') && !$('todayBtnN').hidden) ? $('todayBtnN').textContent : ''
    };
  };
  window.__todayOpen = todayOpen;
  /* v155：A 批的观测口，验收脚本用它判断「下一步」挑了谁、菜单开没开、专注页写的什么任务 */
  window.__nextUp = function () {
    const it = nextUpPick();
    return {
      kind: it.kind, text: it.text, meta: it.meta || '', soon: !!it.soon,
      btn: (($('nuBtn') || {}).textContent) || '',
      shown: !!(($('nextUp') || {}).offsetParent),
    };
  };
  window.__nextUpAct = nextUpAct;
  window.__nextUpRender = renderNextUp;
  window.__roleMenu = function (open) {
    const btn = $('btnRole'), menu = $('roleMenu');
    if (!btn || !menu) return null;
    if (open !== undefined) btn.click();
    return { hidden: !!menu.hidden, expanded: btn.getAttribute('aria-expanded') };
  };
  window.__fxTaskText = function () {
    const el = $('fxTask');
    return el ? el.textContent : '';
  };
  window.__startFocusTodo = startFocusTodo;
  window.__startFocusCk = ckStartFocus;
  window.__addTodayCk = addTodayCk;
  window.__focusBind = function () { return fxBind ? { ...fxBind } : null; };
  window.__miniRecall = function (txt) {
    const inp = $('miniRecallText');
    if (txt !== undefined && inp) inp.value = txt;
    return saveMiniRecall();
  };
  window.__miniRecallState = function () {
    const box = $('miniRecall');
    return { hidden: !!(box && box.hidden), label: ($('miniRecallLabel') || {}).textContent || '',
             value: ($('miniRecallText') || {}).value || '' };
  };
  window.__weekRounds = function () {
    const mon = ymd(weekStart());
    const end = ymd(new Date(weekStart().getTime() + 6 * 86400000));
    return (DB.focus || []).filter(r => r.d >= mon && r.d <= end)
      .map(r => ({ d: r.d, min: r.min, todo: r.todo || '', recall: r.recall || '' }));
  };


  /* ================= 调度器（v119） =================
     以前久坐、上课、待办三条提醒是写死的 setInterval，到点说什么也是写死的。
     现在统一成一张规则表存在 DB.sched 里：
       · action=local —— 跑页面里已有的检查（久坐/上课/待办），行为跟以前一样
       · action=say   —— 到点叫醒模型，让它自己调工具去做一件事，结果由人设汇报
     规则每 20 秒扫一次，同一分钟只触发一次。 */
  function schedList() { DB.sched = DB.sched || []; return DB.sched; }

  /* v247：模型高峰时段（工作日 9-12、14-18）；巡检/总结这类后台自动任务避开高峰，省一半单价 */
  function isModelPeakTime(d) {
    const x = d || new Date();
    const wd = x.getDay();
    const h = x.getHours();
    return wd >= 1 && wd <= 5 && ((h >= 9 && h < 12) || (h >= 14 && h < 18));
  }

  function schedHmOk(t) {
    return /^(?:[01]?\d|2[0-3]):[0-5]\d$/.test(String(t || '').trim());
  }

  function schedNorm(r) {
    const x = Object.assign({}, r);
    x.id = x.id || ('sc' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5));
    x.title = String(x.title || '定时任务').slice(0, 30);
    x.kind = ['daily', 'weekly', 'once', 'interval'].indexOf(x.kind) >= 0 ? x.kind : 'daily';
    x.action = x.action === 'local' ? 'local' : 'say';
    const t = String(x.time || '').trim();
    x.time = schedHmOk(t) ? (t.length === 4 ? '0' + t : t) : '';
    x.days = (Array.isArray(x.days) ? x.days : []).map(n => Number(n)).filter(n => n >= 1 && n <= 7);
    x.every = Math.max(1, Math.round(Number(x.every) || 60));
    x.window = Array.isArray(x.window) && x.window.length === 2 ? x.window : ['00:00', '23:59'];
    x.prompt = String(x.prompt || '').slice(0, 300);
    x.catchUp = !!x.catchUp;
    x.quiet = !!x.quiet;      // 到点做的事只落聊天、不弹气泡（v131）
    x.offPeakOnly = !!x.offPeakOnly;   // v247：自动巡检/空间总结跳过模型高峰时段
    if (x.kind === 'once') {
      const d = String(x.date || '').trim();
      x.at = validTodoDate(d) && x.time ? d + 'T' + x.time + ':00' : String(x.at || '');
    }
    if (x.enabled === undefined) x.enabled = true;
    return x;
  }

  function schedWhen(r) {
    const wd = ['', '一', '二', '三', '四', '五', '六', '日'];
    const off = r.offPeakOnly ? ' · 避高峰' : '';
    if (r.kind === 'daily') return '每天 ' + r.time + off;
    if (r.kind === 'weekly') return '每周' + (r.days || []).map(d => wd[d]).join('、') + ' ' + r.time + off;
    if (r.kind === 'once') return String(r.at || '').replace('T', ' ').slice(5, 16);
    return '每 ' + r.every + ' 分钟' + off;
  }

  /* 到没到点：返回一个「这一分钟」的钥匙，同一个钥匙只跑一次 */
  function schedDue(r, nowMs) {
    const now = new Date(nowMs || Date.now());
    // v247：后台自动巡检/空间总结在工作日模型高峰时不触发，等下一个空闲时段再跑
    if (r.offPeakOnly && isModelPeakTime(now)) return null;
    const ds = ymd(now);
    const hm = pad(now.getHours()) + ':' + pad(now.getMinutes());
    if (r.kind === 'once') {
      const t = new Date(r.at || '').getTime();
      if (isNaN(t)) return null;
      return (nowMs >= t && nowMs - t < 30 * 60000) ? 'once@' + r.at : null;
    }
    if (r.kind === 'daily') {
      if (!r.time) return null;
      if (r.time === hm) return ds + '@' + hm;
      // 带 catchUp 的规则（比如凌晨功课）：过了点还没做，今天补一次，只补一次
      if (r.catchUp && hm > r.time) return ds + '@' + r.time;
      return null;
    }
    if (r.kind === 'weekly') {
      const day = now.getDay() || 7;
      return (r.time === hm && (r.days || []).indexOf(day) >= 0) ? ds + '@' + hm : null;
    }
    if (r.kind === 'interval') {
      const cur = now.getHours() * 60 + now.getMinutes();
      const a = hm2min(r.window[0]), b = hm2min(r.window[1]);
      if (cur < a || cur > b) return null;
      if ((cur - a) % r.every !== 0) return null;
      return ds + '@' + hm;
    }
    return null;
  }

  const SCHED_OPS = { rest: checkRest, course: checkCourse, todo: checkReminders,
                      mindtidy: mindTidy, idea: ideaSuggest, updcheck: updateCheckQuiet,
                      qqtri: qqTriage, qqzone: qqZonePatrol, proactive: proactiveCompanion,
                      studyask: function () { studyAskNow(); } };
  const SCHED_OP_LABEL = { rest: '久坐 / 熬夜检查', course: '上课前提醒',
                      todo: '待办到点', mindtidy: '记忆整理', idea: '一条建议',
                      updcheck: '查新版', qqtri: 'QQ 消息值守', qqzone: 'QQ 空间巡检',
                      proactive: '主动陪聊', studyask: '晚间学习复盘' };

  /* ---- 主动性（v121，v275 更自由、更重陪伴）：它自己找活干，也自己来找主人说话 ----
     v275：普通档一天最多 12 次、主动档 20 次、间隔 15 分钟；安静档仍然不主动。
     快到点的待办/快上课/临期倒数日优先提醒；其余时候安静一会儿就优先随口陪聊，
     再轮到普通学习提醒；专注、免打扰仍然尊重。 */
  const PRO_GAP = 15 * 60000;
  const PRO_DAY_CAP = 12;

  function proDayCap(mode) {
    if (mode === 'active') return 20;
    if (mode === 'quiet') return 0;
    return PRO_DAY_CAP;
  }
  function proCasualIdleMin(mode) {
    return mode === 'active' ? 10 : 20;
  }
  function proDay() {
    DB.pro = DB.pro || {};
    if (DB.pro.day !== todayKey()) { DB.pro.day = todayKey(); DB.pro.count = 0; DB.pro.said = []; }
    if (!Array.isArray(DB.pro.said)) DB.pro.said = [];
    return DB.pro;
  }
  function proactiveProbe(hOverride) {
    if (!restCfg().idle) return { ok: false, reason: 'off' };
    if (isFocusing()) return { ok: false, reason: 'focus' };
    const mode = companionCfg().mode;
    if (mode === 'quiet') return { ok: false, reason: 'quiet-mode' };
    const d = new Date();
    const h = typeof hOverride === 'number' ? Math.floor(hOverride) : d.getHours();
    if (h < 8 || h >= 23) return { ok: false, reason: 'quiet-hours' };
    if (typeof hOverride !== 'number' && inQuietHours()) return { ok: false, reason: 'dnd' };
    if (currentPresence().state !== 'atDesk') return { ok: false, reason: 'away' };
    const p = proDay();
    if (p.count >= proDayCap(mode)) return { ok: false, reason: 'daily-cap' };
    if (p.lastAt && Date.now() - p.lastAt < PRO_GAP) return { ok: false, reason: 'gap' };
    const rhythm = rhythmGate({ kind: 'suggest', topicKey: 'companion' });
    if (!rhythm.allow) return { ok: false, reason: 'rhythm-' + rhythm.reason };
    return { ok: true, reason: '', mode: mode };
  }

  /* 收集此刻真实的学习/安排事实，交给 PURE.proactivePick 决定这次是学习提醒还是闲聊。 */
  function proactiveFacts(hOverride) {
    const d = new Date();
    const hf = typeof hOverride === 'number' ? Math.max(0, Math.min(23.99, hOverride))
      : d.getHours() + d.getMinutes() / 60;
    const hh = Math.floor(hf);
    const mm = Math.round((hf - hh) * 60);
    const nowMin = hh * 60 + mm;
    const tk = todayKey();
    const openTodos = (DB.todos || []).filter(t => t && !t.done)
      .sort((a, b) => String(a.at || a.date || '9999').localeCompare(String(b.at || b.date || '9999')));
    const td = openTodos.filter(t => t.date === tk || String(t.at || '').slice(0, 10) === tk);
    let soon = null;
    td.forEach(t => {
      const at = String(t.at || '');
      if (at.slice(0, 10) !== tk) return;
      const am = hm2min(at.slice(11, 16));
      if (am >= nowMin - 20 && am <= nowMin + 90) {
        if (!soon || am < hm2min(String(soon.t.at || '').slice(11, 16))) soon = { t: t, am: am };
      }
    });
    const overdue = openTodos.filter(t => t.date && t.date < tk)
      .map(t => ({ id: t.id || '', text: String(t.text || '').slice(0, 30) }));
    const courses = toolCoursesToday().filter(c => !c.tba && c.start);
    const nx = courses.filter(c => hm2min(c.start) >= nowMin - 5)
      .sort((a, b) => hm2min(a.start) - hm2min(b.start))[0];
    const left = nx ? hm2min(nx.start) - nowMin : 999;
    const upcoming = nx && left <= 100 ? {
      name: nx.name, start: nx.start, place: nx.place || '', left: Math.max(0, left)
    } : null;
    const dues = (DB.dues || []).map(x => ({ name: String(x.name || ''), diff: dayDiff(String(x.date || '')) }))
      .filter(x => x.name && x.diff >= 0 && x.diff <= 7).sort((a, b) => a.diff - b.diff);
    const tasks = getTasks().filter(t => !t.since || t.since <= tk);
    const pendingCk = tasks.filter(t => !taskDone(t, tk)).map(t => String(t.name || '打卡'));
    const dueMistakes = PURE.mistakeDue ? PURE.mistakeDue(DB.mistakes || [], tk).length : 0;
    const g = goalList().filter(x => x && x.status === 'active')
      .find(x => (x.steps || []).some(s => s && !s.done));
    const stepObj = g ? (g.steps || []).find(s => s && !s.done) : null;
    const last = lastTalkAt();
    const idleMin = last ? Math.max(0, Math.round((Date.now() - last) / 60000)) : 180;
    return {
      today: tk, h: hh, mm: mm, slot: Math.floor(nowMin / 60), idleMin: idleMin,
      openTodos: openTodos.map(t => ({ id: t.id || '', text: String(t.text || '').slice(0, 30) })),
      soonTodo: soon ? { id: soon.t.id || '', text: String(soon.t.text || '').slice(0, 30),
                         hm: String(soon.t.at || '').slice(11, 16) } : null,
      overdue: overdue,
      upcomingClass: upcoming,
      dueSoon: dues[0] || null,
      pendingCk: pendingCk,
      ckDone: Math.max(0, tasks.length - pendingCk.length),
      ckTotal: tasks.length,
      mistakes: dueMistakes,
      goal: g ? { id: String(g.id || ''), title: String(g.title || '').slice(0, 30),
                  step: String((stepObj && stepObj.text) || '').slice(0, 40) } : null,
      focusMin: focusMinsOn(tk), focusRounds: focusRoundsOn(tk)
    };
  }

  function proactivePrompt(plan, f, mode) {
    const hhmm = pad(f.h) + ':' + pad(f.mm);
    if (plan.kind === 'study') {
      return '[主动提醒] 现在 ' + hhmm + '，没人问你，是你自己看到了安排，想提醒主人。只讲这一件真实的事：'
        + plan.fact + (plan.hint ? '（' + plan.hint + '）' : '') + '。'
        + '\n背景实况（只作判断用，不要逐条念）：待办剩 ' + (f.openTodos || []).length + ' 条，打卡 '
        + f.ckDone + '/' + f.ckTotal + '，今天专注 ' + f.focusMin + ' 分钟。'
        + '\n不要顺带把别的待办全列出来，不要编数据，也不要说「提醒」「建议」这种字眼。'
        + '\n这次算学习/安排提醒，请写成两小段、中间空一行（会显示成两条消息）：'
        + '第一段点出这件事（不超过 30 字），第二段给一个马上能做的小动作或轻轻推一下（不超过 30 字）。';
    }
    const bits = ['现在 ' + hhmm];
    if ((f.openTodos || []).length) bits.push('还有 ' + f.openTodos.length + ' 条待办没勾');
    if (f.ckTotal) bits.push('打卡 ' + f.ckDone + '/' + f.ckTotal);
    bits.push('今天专注 ' + f.focusMin + ' 分钟');
    bits.push('距上次聊天 ' + Math.round((f.idleMin || 0) / 60 * 10) / 10 + ' 小时');
    const warm = mode === 'active'
      ? '可以更亲昵、更主动地表达想陪着主人，像忍不住想来找主人说句话。'
      : '语气自然亲近，像一直陪在旁边的人，不刻意找话题也没关系。';
    return '[主动陪聊] 现在 ' + hhmm + '，没人问你，是你自己想找主人说句话。你这边看到的情况：'
      + bits.join('，') + '。'
      + '\n这次是随口闲聊，更偏向陪伴而不是任务提醒：只发一条消息、一两句话（不超过 50 字），'
      + warm + '可以说说你此刻的小心情、刚想到的小事，或轻轻关心一下主人；不用每次都用问句，'
      + '别汇报数字、别罗列待办、别说教，也别编不知道的事。';
  }

  /* v234：主动陪聊总入口。返回 1 表示已经发起一条后台消息，0 表示这次不该说。 */
  function proactiveCompanion(hOverride) {
    const r = proactiveProbe(hOverride);
    if (!r.ok) return 0;
    const a = api();
    if (!a || typeof a.agent_bg !== 'function' || chatBusy) return 0;
    const f = proactiveFacts(hOverride);
    const mode = companionCfg().mode;
    const plan = PURE.proactivePick ? PURE.proactivePick(f, {
      said: proDay().said, idleCasualMin: proCasualIdleMin(mode)
    }) : null;
    if (!plan) return 0;
    // 选定具体话题后再过一次节奏门：同话题锁、未回复退避都算上
    const rg = rhythmGate({ kind: 'suggest', topicKey: plan.topic });
    if (!rg.allow) return 0;
    const sys = personaBundleText('')
      + memoryPromptSection((plan.kind === 'study' ? '学习提醒 ' : '主动陪聊 ') + (plan.fact || '今天'), { fallback: true })
      + '\n\n[能力] 你有工具权限，能查待办、课表、打卡；但这次是你自己开口，通常不需要调工具，更不要编数据。'
      + (plan.kind === 'casual'
        ? '\n随口闲聊时若气氛合适，可以调 chat_sticker 主动发一张表情包（最多一张，别连发；库空或搜不到就跳过，仍把话说完）。'
        : '\n这次是学习/安排提醒，不要顺手发表情包打断重点。')
      + '\n\n' + proactivePrompt(plan, f, mode);
    const p = proDay();
    const before = { count: p.count, lastAt: p.lastAt || 0, said: p.said.slice() };
    const rhythmBefore = JSON.stringify(DB.rhythm || {});
    const rollback = () => {
      const pp = proDay();
      pp.count = before.count; pp.lastAt = before.lastAt; pp.said = before.said;
      try { DB.rhythm = JSON.parse(rhythmBefore); } catch (e) {}
      saveDB();
    };
    p.count += 1;
    p.lastAt = Date.now();
    if (p.said.indexOf(plan.topic) < 0) p.said.push(plan.topic);
    if (p.said.length > 40) p.said = p.said.slice(-40);
    saveDB();
    try {
      const ret = a.agent_bg([{ role: 'system', content: sys }], chatCfg(), {
        title: plan.kind === 'study' ? '学习提醒' : '主动陪聊',
        maxMsgs: plan.kind === 'study' ? 2 : 1,
        proactive: plan.kind,
        proactiveKind: plan.kind,
        tools: plan.kind === 'casual' ? ['chat_sticker'] : [],
        discover: true
      });
      rhythmMarkSent({ kind: 'suggest', topicKey: plan.topic });
      if (ret && typeof ret.then === 'function') {
        ret.then(v => { if (v && v.ok === false) rollback(); }).catch(() => rollback());
      } else if (ret && ret.ok === false) {
        rollback();
        return 0;
      }
    } catch (e) {
      rollback();
      return 0;
    }
    return 1;
  }

  /* 原来每天 10:00 的「一条建议」并入主动陪聊：同样先看真实安排，再决定学习提醒还是随口搭话。 */
  function ideaSuggest(hOverride) {
    return proactiveCompanion(hOverride);
  }

  /* v280：定期记忆/性格整理（#7）——不用任何工具，只把最近聊天、学习记录和现有记忆/性格
     交给模型，让它像整理手账一样输出一份 JSON 补丁；本地再安全地合并进记忆/画像/性格。 */
  const MIND_TIDY_PROMPT = [
    '你是桌宠「糯米」。现在是夜里没人打扰的时候，你在整理自己的手账：把最近聊天和学习记录里真正值得长期记住的东西，整理进你的长期记忆、画像和性格设定。',
    '这件事不用任何工具，也不能查新数据——下面给你的材料就是全部依据；没有把握的宁可不写，绝不编造。',
    '整理画像和性格时要综合下面所有材料，不要只看聊天：长期记忆、现有画像/性格、最近聊天、学习记录、在追目标、本周学习总结。',
    '只做这几类事，其余一律不动：',
    '1) add：聊天或学习记录里明确说过、反复出现、以后还有用的稳定事实、偏好、正在做的事、约定。不要记寒暄、一次性情绪、你自己说的话。',
    '2) update：现有记忆里说法过时/不准确/能更完整的条目，给 from（现有原句或能唯一命中的片段）和 to（改好的完整一句，不超过40字）。',
    '3) delete：现有记忆里明显错记、和主人明确说法矛盾、或已经过期的条目，给 text（现有原句或能唯一命中的片段）和 reason。',
    '4) core：用户画像。数组只写「新增的短词」（0–4 个），不要重复已有的；summary 只有在现有概述明显不准或太空时才给新的一两句（≤80字），否则留空串。不要改姓名/城市/学校/专业。',
    '5) persona：表达层（tone/cling/extra）由你自己根据最近的相处决定和调整，不需要征求主人；只在有实际依据时改，改了必须在 why 里写一句简短原因。tone 只能是 warm(黏人)/calm(平和)/cool(干脆)，不改就不给；cling 只能是 0(从不)/1(偶尔)/2(常常)，不改就不给；extra 是你给自己写的性格小传，≤' + PERSONA_EXTRA_MAX + '字，可写口癖/说话节奏、在意什么、喜欢怎么陪伴、边界或不喜欢的相处方式；可以随着相处逐步丰富，不要一次写满，不要写用户的画像。绝对不要试图修改内核：' + PERSONA_CORE.join('、') + '。',
    '每类最多 3 条；没有就返回空数组或空对象。',
    '输出严格 JSON，不要 markdown 代码块，不要解释或任何多余文字，格式：',
    '{"add":[{"text":"","kind":"fact|preference|episode|promise","tags":[],"importance":3}],"update":[{"from":"","to":""}],"delete":[{"text":"","reason":""}],"core":{"summary":"","traits":[],"interests":[],"goals":[],"habits":[],"current":[],"preferences":[],"taboos":[]},"persona":{"tone":"","cling":null,"extra":"","why":""}}'
  ].join('\n');
  let mindTidyBusy = false;
  let mindTidyTimer = 0;

  function mindTidyState() {
    if (!DB.mindTidy || typeof DB.mindTidy !== 'object') DB.mindTidy = {};
    return DB.mindTidy;
  }

  /* ---- v282：记忆整理透明化（实现清单 #9） ---- */
  function mindTidyRule() {
    const list = schedList();
    return list.filter(r => r && (r.op === 'mindtidy' || r.title === '记忆整理'))[0] || null;
  }

  function mindTidyFreq() {
    const rule = mindTidyRule();
    if (!rule || rule.enabled === false) return 'off';
    return rule.kind === 'weekly' ? 'weekly' : 'daily';
  }

  function mindTidySetFreq(mode) {
    const value = mode === 'weekly' ? 'weekly' : (mode === 'off' ? 'off' : 'daily');
    let rule = mindTidyRule();
    if (!rule) {
      rule = { id: 'sc' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
               title: '记忆整理', kind: 'daily', time: '03:30', catchUp: true,
               action: 'local', op: 'mindtidy', quiet: true };
      schedList().push(rule);
    }
    rule.enabled = value !== 'off';
    if (value !== 'off') {
      rule.kind = value === 'weekly' ? 'weekly' : 'daily';
      rule.time = '03:30';
      rule.catchUp = true;
      rule.action = 'local';
      rule.op = 'mindtidy';
      rule.quiet = true;
      if (value === 'weekly') rule.days = [7]; else delete rule.days;
    }
    saveDB();
    try { renderTasks(); } catch (e) { /* ignore */ }
    renderMindTidy();
    showBubble(value === 'off' ? '已关闭自动记忆整理'
      : '记忆整理改为' + (value === 'weekly' ? '每周日 03:30' : '每天 03:30'), 2200);
    return value;
  }

  /* v283：性格表达层改为自主成长，不再依赖用户设置；启动时确保每天 03:30 自动整理。 */
  function ensureMindTidyAuto() {
    let rule = mindTidyRule();
    let changed = false;
    if (!rule) {
      rule = { id: 'sc' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
               title: '记忆整理', kind: 'daily', time: '03:30', catchUp: true,
               action: 'local', op: 'mindtidy', quiet: true };
      schedList().push(rule);
      changed = true;
    } else {
      if (rule.enabled === false) { rule.enabled = true; changed = true; }
      if (rule.kind !== 'daily') { rule.kind = 'daily'; delete rule.days; changed = true; }
      if (rule.time !== '03:30') { rule.time = '03:30'; changed = true; }
      if (!rule.catchUp) { rule.catchUp = true; changed = true; }
      if (rule.action !== 'local' || rule.op !== 'mindtidy' || !rule.quiet) {
        rule.action = 'local'; rule.op = 'mindtidy'; rule.quiet = true; changed = true;
      }
    }
    if (changed) saveDB();
    return changed ? 1 : 0;
  }

  function mindTidyUndo() {
    const st = mindTidyState();
    const snap = st.undo;
    if (!snap || st.undone) return { ok: false, err: '没有可撤销的整理' };
    try {
      memSyncSeq++;
      if (snap.mem && typeof snap.mem === 'object') DB.mem = JSON.parse(JSON.stringify(snap.mem));
      if (typeof snap.memFile === 'string') DB.memFile = snap.memFile;
      memWriteFile();
      saveDB();
      renderMemo();
      try { renderMind(); } catch (e) { /* ignore */ }
      if (snap.persona) personaApply(Object.assign({}, snap.persona), false,
        { why: '撤销记忆整理', silent: true });
      st.undone = true;
      st.undoAt = Date.now();
      saveDB();
      renderMindTidy();
      return { ok: true };
    } catch (e) {
      return { ok: false, err: String((e && e.message) || e).slice(0, 80) };
    }
  }

  function renderMindTidy() {
    const st = mindTidyState();
    const freq = mindTidyFreq();
    const sel = $('mindTidyFreq'), stat = $('mindTidyStat');
    const box = $('mindTidyChanges'), undo = $('mindTidyUndo');
    if (sel) sel.value = freq;
    if (stat) {
      stat.textContent = freq === 'off' ? '自动整理已关闭'
        : freq === 'weekly' ? '每周日 03:30' : '每天 03:30';
    }
    let head = '';
    if (st.status === 'running') {
      head = '正在整理…';
    } else if (st.status === 'error') {
      head = '上次整理失败：' + (st.err || '未知错误');
    } else if (st.status === 'done') {
      const d = st.at ? new Date(st.at) : null;
      const when = d ? ymd(d) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes()) : '';
      head = '上次整理 ' + when
        + ' · 新增' + (Number(st.added) || 0)
        + ' / 合并' + (Number(st.merged) || 0)
        + ' / 更新' + (Number(st.updated) || 0)
        + ' / 删除' + (Number(st.deleted) || 0)
        + ' / 画像' + (Number(st.core) || 0)
        + ' / 性格' + (Number(st.persona) || 0);
      if (st.undone) head += '（已撤销）';
    } else {
      head = freq === 'off' ? '自动整理已关闭；仍可点「立即整理」' : '还没整理过';
    }
    if (box) {
      const changes = Array.isArray(st.changes) ? st.changes.slice(0, 20) : [];
      box.textContent = head + (changes.length ? '\n' + changes.join('\n') : '');
    }
    if (undo) undo.disabled = !(st.undo && !st.undone);
  }

  /* 最近的聊天记录：按天分组，最多 120 条，每条截断，省 token 又不丢上下文 */
  function mindChatDigest() {
    try {
      const all = typeof chatAll === 'function' ? chatAll() : getChat();
      const rows = all.filter(m => m && (m.role === 'user' || m.role === 'pet') && String(m.text || '').trim()).slice(-120);
      if (!rows.length) return '';
      const groups = {}, order = [];
      rows.forEach(m => {
        const t = atMs(m);
        const d = t ? ymd(new Date(t)) : (String(m.at || '').slice(0, 10) || '较早');
        const tx = stripToolXml(stripEmoteTag(String(m.text || ''))).replace(/\s+/g, ' ').trim().slice(0, 150);
        if (!tx) return;
        if (!groups[d]) { groups[d] = []; order.push(d); }
        groups[d].push((m.role === 'user' ? '主人：' : '我：') + tx);
      });
      return order.map(d => '【' + d + '】\n' + groups[d].join('\n')).join('\n\n');
    } catch (e) { return ''; }
  }

  /* 第13项：把本周学习报告压成一段，供画像整理参考 */
  function mindWeekDigest(week) {
    if (!week || week.ok === false) return '';
    const parts = [];
    if (week.total_min != null) {
      parts.push('合计 ' + (Number(week.total_min) || 0) + ' 分钟（上课 ' + (Number(week.class_min) || 0)
        + ' + 自述自习 ' + (Number(week.study_min) || 0) + ' + 专注 ' + (Number(week.focus_min) || 0) + '）');
    }
    const days = Array.isArray(week.days) ? week.days : [];
    const rows = days.slice()
      .sort((x, y) => String(x && x.day || '').localeCompare(String(y && y.day || '')))
      .map(d => {
        const topics = Array.isArray(d && d.topics) ? d.topics.filter(Boolean).join('、') : '';
        const note = String((d && d.note) || '');
        const content = topics + (note ? ((topics ? '：' : '') + note) : '');
        return content ? String(d.day || '').slice(5) + ' ' + content.slice(0, 60) : '';
      }).filter(Boolean);
    if (rows.length) parts.push('每日内容：' + rows.slice(-5).join('；'));
    return parts.length ? '本周学习总结：' + parts.join('；') : '';
  }

  /* 学习记录摘要：待办、专注、打卡、倒数日、课程、复习计划、冲刺与错题 */
  function mindStudyDigest(snap) {
    snap = snap && typeof snap === 'object' ? snap : {};
    const lines = [];
    const now = snap.now || {};
    if (now.date) lines.push('今天：' + now.date + (now.hm ? ' ' + now.hm : ''));
    const todos = Array.isArray(snap.todos) ? snap.todos : [];
    const open = todos.filter(t => t && !t.done);
    const done = todos.filter(t => t && t.done);
    if (open.length) {
      lines.push('未完成待办（' + open.length + ' 条）：');
      open.slice(0, 12).forEach(t => {
        const when = t.at ? ' @ ' + String(t.at).slice(5, 16) : (t.date ? '（' + t.date + '）' : '');
        const ent = Number(t.entryTotal) ? '（子步骤 ' + (Number(t.entryDone) || 0) + '/' + t.entryTotal + '）' : '';
        lines.push('· ' + String(t.text || '').slice(0, 50) + when + ent);
      });
    }
    if (done.length) lines.push('已完成待办（' + done.length + ' 条）：' + done.slice(-10).map(t => String(t.text || '').slice(0, 30)).join('；'));
    const todayIds = Array.isArray(snap.today) ? snap.today : [];
    const overdueIds = Array.isArray(snap.overdue) ? snap.overdue : [];
    if (todayIds.length) lines.push('今天到期/要做：' + todayIds.length + ' 条' + (overdueIds.length ? '，其中逾期 ' + overdueIds.length + ' 条' : ''));
    const fx = snap.focusToday || {};
    if (fx.mins || fx.rounds) {
      lines.push('今天专注：' + (Number(fx.mins) || 0) + ' 分钟 / ' + (Number(fx.rounds) || 0) + ' 轮'
        + (fx.week ? '（本周共 ' + fx.week + ' 分钟）' : ''));
    }
    const rounds = Array.isArray(snap.focusRounds) ? snap.focusRounds : [];
    if (rounds.length) {
      lines.push('今天的专注轮次：');
      rounds.slice(0, 8).forEach(r => {
        lines.push('· ' + String((r && r.todo) || '自由专注').slice(0, 36) + ' ' + (Number(r && r.min) || 0) + ' 分钟'
          + (r && r.recall ? '，回头想：' + String(r.recall).slice(0, 50) : ''));
      });
    }
    const wk = Array.isArray(snap.weekRounds) ? snap.weekRounds : [];
    if (wk.length) {
      const byDay = {};
      wk.forEach(r => { const d = String((r && r.d) || ''); if (d) byDay[d] = (byDay[d] || 0) + (Number(r.min) || 0); });
      const ds = Object.keys(byDay).sort();
      if (ds.length) lines.push('本周每天专注分钟：' + ds.map(d => d.slice(5) + ' ' + byDay[d]).join('，'));
    }
    const cks = Array.isArray(snap.cks) ? snap.cks : [];
    if (cks.length) {
      lines.push('今天打卡：' + cks.filter(c => c && c.done).length + '/' + cks.length + '（'
        + cks.map(c => String((c && c.name) || '') + (c && c.done ? '✓' : '×')).join('、') + '）');
    }
    const dues = Array.isArray(snap.dues) ? snap.dues : [];
    if (dues.length) {
      lines.push('倒数日：' + dues.slice(0, 8).map(d => {
        const diff = d.diff == null ? '' : (d.diff >= 0 ? '（还有 ' + d.diff + ' 天）' : '（已过 ' + (-d.diff) + ' 天）');
        return String(d.name || '') + ' ' + String(d.date || '') + diff;
      }).join('；'));
    }
    if (snap.next && snap.next.name) lines.push('下节课：' + snap.next.name + (snap.next.meta ? '（' + snap.next.meta + '）' : ''));
    const cs = Array.isArray(snap.coursesToday) ? snap.coursesToday : [];
    if (cs.length) lines.push('今天的课：' + cs.map(c => String(c.name || '') + ' ' + String(c.start || '')).join('；'));
    const sp = Array.isArray(snap.sprints) ? snap.sprints : [];
    if (sp.length) {
      lines.push('学习冲刺：' + sp.slice(0, 3).map(s => {
        const a0 = s || {};
        return String(a0.title || '') + (a0.totalDays != null ? ' 第 ' + (Number(a0.dayIndex) || 0) + '/' + a0.totalDays + ' 天' : '')
          + (a0.remainingDays != null ? '，还剩 ' + a0.remainingDays + ' 天' : '') + (a0.todayDone ? '，今天已打卡' : '，今天还没打卡');
      }).join('；'));
    }
    const rp = snap.reviewPlans && typeof snap.reviewPlans === 'object' ? snap.reviewPlans : null;
    if (rp && Array.isArray(rp.items) && rp.items.length) {
      lines.push('复习计划：共 ' + rp.items.length + ' 个（今日该复习 ' + (Number(rp.dueCount) || 0)
        + '，逾期 ' + (Number(rp.overdueCount) || 0) + '，已完成 ' + (Number(rp.doneCount) || 0) + '）');
      rp.items.filter(x => x && !x.done).slice(0, 6).forEach(x => {
        lines.push('· ' + [x.subject, x.chapter].filter(Boolean).join(' ').slice(0, 50)
          + (x.date ? '（' + x.date + '）' : '')
          + (x.stageTotal ? ' 阶段 ' + (Number(x.stageDone) || 0) + '/' + x.stageTotal : ''));
      });
    }
    const mk = Array.isArray(DB.mistakes) ? DB.mistakes.length : 0;
    if (mk) {
      let due = 0;
      try { due = PURE.mistakeDue ? PURE.mistakeDue(DB.mistakes || [], todayKey()).length : 0; } catch (e) { due = 0; }
      lines.push('错题本：共 ' + mk + ' 题' + (due ? '，今日该复习 ' + due + ' 题' : ''));
    }
    const goals = typeof goalList === 'function' ? goalList().filter(g => g && g.status !== 'done') : [];
    if (goals.length) {
      lines.push('在追目标：' + goals.slice(0, 8).map(g => {
        const steps = Array.isArray(g.steps) ? g.steps : [];
        const prog = steps.length ? '（' + steps.filter(s => s && s.done).length + '/' + steps.length + ' 步）' : '';
        return String(g.title || '').slice(0, 50) + prog + (g.why ? '｜' + String(g.why).slice(0, 40) : '');
      }).join('；'));
    }
    const weekText = mindWeekDigest(snap.weekReport);
    if (weekText) lines.push(weekText);
    return lines.join('\n');
  }

  function mindTidyMaterial(day, snap) {
    const parts = [];
    const items = memActiveItems();
    parts.push('[长期记忆] 现有记忆条目（序号. 类型｜内容）：');
    if (items.length) items.slice(-60).forEach((it, i) => parts.push((i + 1) + '. ' + (it.kind || 'fact') + '｜' + it.text));
    else parts.push('（还没有条目）');
    parts.push('\n[现有画像] ' + (memCoreText() || '（空）'));
    const p = personaCfg();
    parts.push('[现有性格] 内核（不可改）=' + PERSONA_CORE.join(' · ')
      + '；语气=' + p.tone + '（warm=黏人/calm=平和/cool=干脆），撒娇=' + p.cling
      + '（0 从不/1 偶尔/2 常常），补充设定=' + (p.extra || '（空）'));
    const chat = mindChatDigest();
    parts.push('\n[最近聊天记录]\n' + (chat || '（最近没怎么聊）'));
    const study = mindStudyDigest(snap);
    parts.push('\n[学习记录]（' + (day || todayKey()) + '）\n' + (study || '（暂时没有学习记录）'));
    return parts.join('\n');
  }

  function mindTidyFail(reason) {
    mindTidyBusy = false;
    try { if (mindTidyTimer) { clearTimeout(mindTidyTimer); mindTidyTimer = 0; } } catch (e) {}
    const st = mindTidyState();
    st.day = st.day || todayKey();
    st.status = 'error';
    st.err = String(reason || 'failed').slice(0, 80);
    st.at = Date.now();
    saveDB();
    try { renderMindTidy(); } catch (e) { /* ignore */ }
    try { const a0 = api(); if (a0 && a0.log) a0.log('[mindTidy] fail: ' + st.err); } catch (e) { /* ignore */ }
  }

  function mindTidySend(day, sys, tries) {
    const a = api();
    if (!a || typeof a.agent_bg !== 'function') { mindTidyFail('no-bridge'); return; }
    let ret;
    try {
      // 明确 tools: []：整理这件事不走任何工具，材料都在 system 里
      ret = a.agent_bg([{ role: 'system', content: sys }], chatCfg(), {
        title: '整理记忆', quiet: true, mindTidy: true, tools: [],
        run_id: 'mindtidy:' + day + ':' + tries
      });
    } catch (e) { mindTidyFail((e && e.message) || 'start-error'); return; }
    const onRes = v => {
      if (v && v.ok === false) {
        if (v.code === 'E_RUNNING') { mindTidyBusy = false; return; }   // 同任务已在跑，等它的回调
        mindTidyFail((v && (v.err || v.code)) || 'start-failed');
        return;
      }
      if (v && v.dedup) {
        if (v.status === 'done' && v.text) mindTidyApply(String(v.text), { mindTidy: true, dedup: true });
        else mindTidyFail('dedup-' + String(v.status || 'empty'));
      }
    };
    if (ret && typeof ret.then === 'function') ret.then(onRes, e => mindTidyFail((e && e.message) || e));
    else onRes(ret);
  }

  function mindTidy(force) {
    if (mindTidyBusy || CHAT_ONLY || chatBusy) return 0;
    if (!chatReady()) return 0;
    const a = api();
    if (!a || typeof a.agent_bg !== 'function') return 0;
    const day = todayKey();
    const st = mindTidyState();
    if (!force && st.day === day && (st.status === 'running' || st.status === 'done')) return 0;
    const tries = (st.day === day ? (Number(st.tries) || 0) : 0) + 1;
    mindTidyBusy = true;
    DB.mindTidy = Object.assign({}, st, {
      day: day, at: Date.now(), status: 'running', err: '', tries: tries
    });
    saveDB();
    try { renderMindTidy(); } catch (e) { /* ignore */ }
    try { if (mindTidyTimer) clearTimeout(mindTidyTimer); } catch (e) {}
    mindTidyTimer = setTimeout(function () {
      mindTidyTimer = 0;
      const s = mindTidyState();
      if (s.day === day && s.status === 'running') mindTidyFail('timeout');
    }, 8 * 60000);
    const snapP = typeof a.learn_snapshot === 'function'
      ? Promise.resolve(a.learn_snapshot()).catch(() => null)
      : Promise.resolve(null);
    const weekP = typeof a.study_weekly === 'function'
      ? Promise.resolve(a.study_weekly(ymd(weekStart()))).catch(() => null)
      : Promise.resolve(null);
    Promise.all([snapP, weekP]).then(function (results) {
      let snap = results && results[0];
      const week = results && results[1];
      if (!snap || snap.ok === false) { try { snap = learnSnapshot(); } catch (e) { snap = null; } }
      snap = snap && typeof snap === 'object' ? snap : {};
      if (week && week.ok !== false) snap.weekReport = week;
      let sys = '';
      try { sys = MIND_TIDY_PROMPT + '\n\n' + mindTidyMaterial(day, snap); }
      catch (e) { mindTidyFail((e && e.message) || 'build-error'); return; }
      mindTidySend(day, sys, tries);
    }).catch(function (e) { mindTidyFail((e && e.message) || 'prepare-error'); });
    return 1;
  }

  /* 把模型输出的 JSON 补丁安全地落进记忆 / 画像 / 性格；返回统计，不弹窗 */
  function mindTidyApply(text, meta) {
    mindTidyBusy = false;
    try { if (mindTidyTimer) { clearTimeout(mindTidyTimer); mindTidyTimer = 0; } } catch (e) {}
    const st0 = mindTidyState();
    const payload = memParseJSON(text);
    if (!payload || typeof payload !== 'object') {
      DB.mindTidy = Object.assign({}, st0, {
        day: st0.day || todayKey(), at: Date.now(), status: 'error', err: 'bad-json', tries: st0.tries || 0
      });
      saveDB();
      try { renderMindTidy(); } catch (e) { /* ignore */ }
      try { const a0 = api(); if (a0 && a0.log) a0.log('[mindTidy] bad-json: ' + String(text || '').slice(0, 140)); } catch (e) { /* ignore */ }
      return { ok: false, reason: 'bad-json' };
    }
    const out = { ok: true, added: 0, merged: 0, updated: 0, deleted: 0, skipped: 0, core: 0, persona: 0 };
    const undo = {
      mem: JSON.parse(JSON.stringify(DB.mem || {})),
      memFile: DB.memFile,
      persona: Object.assign({}, personaCfg())
    };
    const changes = [];
    memSyncSeq++;
    const adds = Array.isArray(payload.add) ? payload.add : (Array.isArray(payload.items) ? payload.items : []);
    adds.slice(0, 5).forEach(x => {
      const v = memItemValid(x, '', true);
      if (!v) { out.skipped++; return; }
      const dup = memFindSimilar(v.text);
      if (dup) {
        dup.aliases = Array.from(new Set((dup.aliases || []).concat(v.aliases))).slice(0, 5);
        dup.tags = Array.from(new Set((dup.tags || []).concat(v.tags))).slice(0, 4);
        dup.weight = Math.max(Number(dup.weight) || 3, Number(v.weight) || 3);
        dup.confidence = Math.max(Number(dup.confidence) || 0.6, v.confidence);
        out.merged++;
        changes.push('合并记忆：' + memKey(dup.text).slice(0, 60));
        return;
      }
      const it = memAddItem(v.text, 'tidy');
      if (!it) { out.skipped++; return; }
      it.kind = MEM_KINDS.indexOf(v.kind) >= 0 ? v.kind : 'fact';
      it.tags = v.tags || [];
      it.aliases = v.aliases || [];
      it.confidence = v.confidence;
      it.weight = Math.max(1, Math.min(5, Number(v.weight) || 3));
      it.expiresAt = v.expiresAt || null;
      const line = memKey(it.text);
      if (memLines(DB.memFile).indexOf(line) < 0) {
        DB.memFile = memNormText(DB.memFile).replace(/\s+$/, '') + '\n- ' + line + '\n';
      }
      out.added++;
      changes.push('新增记忆：' + line.slice(0, 60));
    });
    const ups = Array.isArray(payload.update) ? payload.update : [];
    ups.slice(0, 5).forEach(x => {
      const from = memKey(x && x.from).slice(0, 80), to = memKey(x && x.to).slice(0, 80);
      if (from.length < 2 || to.length < 2 || from === to) { out.skipped++; return; }
      const r = memUpdateItem(from, to);
      if (r && r.ok) {
        out.updated++;
        changes.push('更新记忆：' + from.slice(0, 36) + ' → ' + r.text.slice(0, 48));
      } else out.skipped++;
    });
    const dels = Array.isArray(payload.delete) ? payload.delete : [];
    dels.slice(0, 5).forEach(x => {
      const kw = memKey(x && x.text).slice(0, 80);
      if (kw.length < 2) { out.skipped++; return; }
      const hit = memFindItem(kw, '');
      // 只删能唯一命中的；非原句的模糊片段至少要 4 个字，免得误删
      if (!hit.item || (memKey(hit.item.text) !== kw && kw.length < 4)) { out.skipped++; return; }
      const deletedText = hit.item.text;
      if (memDeleteItem(hit.item)) {
        out.deleted++;
        changes.push('删除记忆：' + deletedText.slice(0, 60));
      } else out.skipped++;
    });
    if (payload.core && typeof payload.core === 'object') {
      const c = payload.core, safe = {};
      if (typeof c.summary === 'string') safe.summary = c.summary;
      ['traits', 'interests', 'goals', 'habits', 'current', 'preferences', 'taboos'].forEach(k => {
        if (Array.isArray(c[k])) safe[k] = c[k];
      });
      out.core = memCoreApply({ core: safe }, '', true);
      if (out.core) changes.push('更新画像：' + out.core + ' 项');
    }
    const per = payload.persona && typeof payload.persona === 'object' ? payload.persona : null;
    if (per) {
      const patch = {};
      if (typeof per.tone === 'string' && PERSONA_TONE[per.tone]) patch.tone = per.tone;
      if (per.cling !== undefined && per.cling !== null && per.cling !== ''
          && (Number(per.cling) === 0 || Number(per.cling) === 1 || Number(per.cling) === 2)) patch.cling = Number(per.cling);
      const ex = memTrim(per.extra, PERSONA_EXTRA_MAX);
      if (ex.length >= 2) patch.extra = ex;
      if (Object.keys(patch).length) {
        const why = memTrim(per.why, 60) || '定期整理';
        const changed = personaApply(patch, false, { why: '整理记忆：' + why, silent: true });
        if (changed && changed.length) {
          out.persona = changed.length;
          changes.push('调整性格：' + changed.join('、'));
        }
      }
    }
    memWriteFile();
    saveDB();
    renderMemo();
    try { renderMind(); } catch (e) { /* ignore */ }
    memMark(true, '', { added: out.added, merged: out.merged, skipped: out.skipped, core: out.core });
    if (!changes.length) changes.push('这次没有需要修改的内容');
    const changedTotal = out.added + out.merged + out.updated + out.deleted
      + Number(out.core || 0) + Number(out.persona || 0);
    DB.mindTidy = { day: st0.day || todayKey(), at: Date.now(), status: 'done', err: '',
                    tries: st0.tries || 0, added: out.added, merged: out.merged,
                    updated: out.updated, deleted: out.deleted, core: out.core, persona: out.persona,
                    changes: changes.slice(0, 30), undo: changedTotal ? undo : null, undone: false };
    saveDB();
    try { renderMindTidy(); } catch (e) { /* ignore */ }
    return out;
  }

  /* ---- v149：补跑队列 ----
     模型或网络断了，到点该说的话没说出来。以前试 3 次就放过这一天，
     人永远不知道那条提醒存在过。现在失败的规则进队列，网一回来按先后顺序补跑，
     补跑各自带 run_id（…:replayN），重发多少次都只落一条消息。 */
  const CATCH_MAX = 10;                 // 队列上限，超了丢最旧的
  const CATCH_TTL = 6 * 3600e3;         // 超过 6 小时的事就不补了，太旧反而吵
  const CATCH_GAP = 10 * 60000;         // 补跑失败后隔 10 分钟再试
  const CATCH_TRIES = 5;                // 一条最多补 5 次

  function catchList() {
    DB.catchup = Array.isArray(DB.catchup) ? DB.catchup : [];
    return DB.catchup;
  }
  function catchAdd(r, key, why) {
    if (!r || r.action === 'local') return false;
    if (String(key || '').split('@')[0] !== todayKey()) return false;   // 昨天的事不补
    if (saidHas(key)) return false;                    // v153：这件事今天已经说出口了，别再补一遍
    const list = catchList();
    const k = r.id + '|' + key;
    if (list.some(x => x.k === k)) return false;
    if (list.some(x => x.key === key)) return false;   // v153：同一个 key（同一件事）只留一条，两条规则别各补一遍
    list.push({ k: k, rule: r.id, title: r.title, key: key, at: Date.now(),
                tries: 0, nextAt: 0, why: String(why || '').slice(0, 60) });
    while (list.length > CATCH_MAX) list.shift();
    saveDB();
    return true;
  }
  function catchRemove(k) {
    const list = catchList();
    const i = list.findIndex(x => x.k === k);
    if (i >= 0) { list.splice(i, 1); saveDB(); }
    return i >= 0;
  }
  /* 队列里下一条能补的：顺手清掉过期的；手动点了「现在就补」的那条插队 */
  function catchNext(now) {
    const t = now || Date.now();
    const list = catchList();
    const live = list.filter(x => t - (x.at || 0) < CATCH_TTL);
    if (live.length !== list.length) { DB.catchup = live; saveDB(); }
    const ready = live.filter(x => !x.nextAt || x.nextAt <= t);
    return ready.filter(x => x.force)[0] || ready[0] || null;
  }
  window.__catchState = function () { return catchList().map(x => Object.assign({}, x)); };
  window.__catchAdd = function (ruleId, key, why) {
    const r = schedList().filter(x => x.id === ruleId)[0];
    if (!r) return -1;
    return catchAdd(r, key, why) ? 1 : 0;
  };
  window.__catchTick = function () { return schedTick(); };
  /* v153：面板上「现在就补」——把这条顶到队首，重试次数清零 */
  window.__catchRun = function (k) {
    const it = catchList().filter(x => x.k === k)[0];
    if (!it) return 0;
    it.nextAt = 0; it.tries = 0; it.force = 1;
    saveDB();
    schedTick();
    return 1;
  };

  // v222：睡前人格日记以当天聊天为主；“总结今天”仍走普通 Agent/工具日结。
  // 22:45 后只在主窗静默写一次 episode 记忆；没有足够对话时不打 said 标记。
  let diaryBusy = false;
  function diaryChatMessages(day) {
    try {
      const all = typeof chatAll === 'function' ? chatAll() : getChat();
      return all.filter(m => {
        if (!m || (m.role !== 'user' && m.role !== 'pet')) return false;
        const t = atMs(m);
        if (!t) return String(m.at || '').slice(0, 10) === day;
        const d = new Date(t);
        const local = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0')
          + '-' + String(d.getDate()).padStart(2, '0');
        return local === day;
      }).slice(-100).map(m => ({ role: m.role, text: m.text, at: m.at }));
    } catch (e) { return []; }
  }
  function diaryEnsure(force, mode) {
    const manual = force === true || mode === 'manual';
    if (diaryBusy) return Promise.resolve({ ok: false, reason: 'busy' });
    if (CHAT_ONLY && !manual) return Promise.resolve({ ok: false, reason: 'chat-window-auto-skip' });
    const a = api();
    if (!a || typeof a.learn_apply !== 'function') return Promise.resolve({ ok: false, reason: 'no-bridge' });
    const day = todayKey();
    const key = 'pet-diary:' + day;
    if (!force && saidHas(key)) return Promise.resolve({ ok: true, already: true });
    if (!force) {
      const n = new Date();
      const mins = n.getHours() * 60 + n.getMinutes();
      if (mins < 22 * 60 + 45) return Promise.resolve({ ok: false, reason: 'before-2245' });
    }
    diaryBusy = true;
    const op = {
      kind: 'diary_save',
      op_id: force ? ('pet-diary-manual:' + day + ':' + Date.now()) : key,
      day,
      messages: diaryChatMessages(day),
      source: manual ? 'manual' : 'schedule'
    };
    return Promise.resolve(a.learn_apply(op)).then(r => {
      if (r && r.ok) {
        saidMark(key);
        const text = r.data && r.data.text;
        const mid = manual
          ? ('diary:manual:' + day + ':' + Date.now().toString(36))
          : ('diary:chat:' + day);
        const alreadyInChat = !manual && getChat().some(m => m && m.id === mid);
        if (text && !alreadyInChat) {
          pushMsg('assistant', text, { id: mid, silent: !manual, diary: true });
          try { if (typeof window.__chatRender === 'function') window.__chatRender(); } catch (e) {}
        }
        try { window.dispatchEvent(new CustomEvent('whale:diary-saved', { detail: r.data || {} })); } catch (e) {}
      }
      return r || { ok: false };
    }).catch(e => ({ ok: false, err: String((e && e.message) || e) }))
      .finally(() => { diaryBusy = false; });
  }
  window.__diaryEnsure = diaryEnsure;
  setInterval(() => { try { diaryEnsure(false); } catch (e) {} }, 60000);

  /* ---- v242：晚间学习复盘 ----
     21:30 由调度规则触发一次：发一条自然的话问今天学了什么，并记下 pending。
     主人之后（12 小时内）的第一条像回答的消息，会自动整理成 day_log 记进学习周报。 */
  function studyAskNow(force) {
    if (CHAT_ONLY) return false;
    if (chatBusy) return false;
    if (!force && companionCfg().mode === 'quiet') return false;
    const day = todayKey();
    if ((DB.studyAsk && DB.studyAsk.day === day) && !force) return false;
    const arr = [
      '今天学了点什么呀？跟我说说，我记到学习周报里。',
      '晚上啦，今天学习上有什么收获吗？说一两句，我帮你记进学习周报。',
      '今天都学了些什么？简单讲讲就好，我记到学习周报里。'
    ];
    const d = new Date();
    const text = arr[(d.getFullYear() * 372 + (d.getMonth() + 1) * 31 + d.getDate()) % arr.length];
    DB.studyAsk = { day: day, at: Date.now(), done: false };
    saveDB();
    pushMsg('pet', text);
    chatRender();
    try { showBubble(text, 7000); } catch (e) {}
    try { notify('糯米', text.slice(0, 90)); } catch (e) {}
    return true;
  }
  function pendingStudyAsk() {
    const s = DB.studyAsk;
    if (!s || !s.day || s.done) return null;
    if (Date.now() - Number(s.at || 0) > 12 * 3600e3) {
      s.done = true; saveDB();
      return null;
    }
    return s;
  }
  function recordStudyAnswer(text) {
    const s = pendingStudyAsk();
    if (!s) return null;
    const raw = String(text || '').trim();
    if (!raw) return null;
    const a = api();
    if (!a || typeof a.learn_apply !== 'function') return null;
    const info = PURE.studyAnswerToLog ? PURE.studyAnswerToLog(raw, { courses: DB.courses || [] }) : null;
    if (!info) return null;
    s.done = true;
    s.doneAt = Date.now();
    DB.studyAskSeq = (Number(DB.studyAskSeq) || 0) + 1;
    const op = {
      kind: 'day_log', mode: 'add', day: s.day,
      note: info.note, topics: info.topics,
      op_id: 'studyask:' + s.day + ':' + DB.studyAskSeq
    };
    if (info.study_min > 0) op.study_min = info.study_min;
    if (info.play_min > 0) op.play_min = info.play_min;
    saveDB();
    let call;
    try {
      call = a.learn_apply(op);
    } catch (e) {
      s.done = false; saveDB();
      return null;
    }
    Promise.resolve(call).then(r => {
      if (!r || !r.ok) { s.done = false; saveDB(); return; }
      try { window.dispatchEvent(new CustomEvent('whale:study-logged', { detail: { day: s.day, op: op } })); } catch (e) {}
    }).catch(() => { s.done = false; saveDB(); });
    return { day: s.day, op: op, info: info };
  }
  window.__studyAskNow = function (force) { return studyAskNow(force === true); };
  window.__studyAskState = function () { return Object.assign({}, DB.studyAsk || {}); };
  window.__studyRecordProbe = recordStudyAnswer;

  function chatDiary(raw, inMini, userMeta) {
    chatBusy = true;
    if (inMini) miniBusy(true);
    chatUiBusy(true, false);
    pushMsg('user', raw, userMeta);
    chatRender();
    diaryEnsure(true, 'manual').then(r => {
      if (!r || r.ok === false) {
        const text = r && (r.code === 'E_EMPTY_CHAT_DAY' || r.code === 'E_EMPTY_DAY')
          ? '今天还没有能写进日记的聊天内容。等我们多说几句，我再把你的心情和提到的事记下来；要汇总待办和学习时长的话，直接说“总结今天”就行。'
          : '今天的日记暂时没写成，数据接口可能还没准备好，稍后再试一次。';
        pushMsg('pet', text);
      }
      chatRender();
    }).finally(() => {
      chatBusy = false;
      if (inMini) miniBusy(false);
      chatUiBusy(false, false);
      saveDB();
    });
    return true;
  }

  /* 跑一条规则。后端是异步的，cb(ok, err) 才是真结果——
     v139 修：以前把返回的 Promise 当「成功」，后端拒绝（没密钥 / 已有任务在跑）也照样记一次执行，
     一次性任务还被停用。 */
  function schedFire(r, cb, opt) {
    cb = cb || function () {};
    opt = opt || {};
    if (r.action === 'local') {
      const fn = SCHED_OPS[r.op];
      if (!fn) return cb(false, '这条规则的本地动作不认识：' + (r.op || '（空）'));
      try { fn(); return cb(true, ''); }
      catch (e) { return cb(false, '本地动作出错：' + String((e && e.message) || e).slice(0, 60)); }
    }
    const a = api();
    const bg = (typeof window.__schedBg === 'function') ? window.__schedBg
      : (a && typeof a.agent_bg === 'function' ? a.agent_bg.bind(a) : null);
    if (!bg) return cb(false, '这个版本没有后台任务接口');
    if (chatBusy) return cb(false, '前台正聊着，等它说完再试');
    const task = String(r.prompt || '').trim() || '看看现在有什么值得提醒的，短短说一句。';
    const late = opt.catchup
      ? '\n（这条是补跑：本来 ' + String(String(opt.key || '').split('@')[1] || '').slice(0, 5)
        + ' 该说，刚才没连上，现在补一句，别说成刚刚发生的事。）'
      : '';
    const memSection = memoryPromptSection('定时任务 ' + r.title + ' ' + task, { fallback: true });
    const sys = personaBundleText(r.title)
      + memSection
      + '\n\n[能力] 你有工具权限，能查待办、查课表、打卡、开专注。需要数据就先调工具，别凭空猜。'
      + '\n\n[定时任务] 「' + r.title + '」到点了。要做的事：' + task + late
      + '\n做完用你自己的语气跟主人说，别写报告、别堆成长清单，也别说这是定时任务；任务里另有展示要求的，按它说的用几条短句说清重点。';
    const msgs = [{ role: 'system', content: sys }];
    ctxTail().slice(-6)
      .forEach(m => msgs.push({ role: m.role === 'user' ? 'user' : 'assistant', content: m.text }));
    let settled = false;
    const finish = res => {
      if (settled) return;
      settled = true;
      if (res && res.ok === false) cb(false, String(res.err || '后端没接住这次任务'));
      else cb(true, '');
    };
    // v279：定时任务只带常用小集合；提示词点到 QQ 空间等工具时再补上。
    // discover=true：遇到白名单外的工具，模型可自己调 tool_describe 取回参数说明。
    const toolSet = ['review_list', 'todo_list', 'day_brief', 'checkin_list', 'focus_start', 'notify_user'];
    if (/qq_qzone_friends/.test(task)) toolSet.push('px_qq_qzone_friends');
    if (/qq_qzone\b/.test(task)) toolSet.push('px_qq_qzone');
    if (/\bimage_see\b/.test(task)) toolSet.push('image_see');
    try {
      const p = bg(msgs, chatCfg(), { id: r.id, title: r.title,
                                      quiet: opt.quiet === true ? true : !!r.quiet,
                                      run_id: opt.runId || '', retry: !!opt.retry,
                                      tools: toolSet, discover: true });
      if (p && typeof p.then === 'function') {
        p.then(finish, e => finish({ ok: false, err: String((e && e.message) || e) }));
      } else {
        finish(p);
      }
    } catch (e) {
      finish({ ok: false, err: String((e && e.message) || e) });
    }
    return true;
  }

  let schedBusy = false;
  function schedTick() {
    if (schedBusy) return 0;
    schedBusy = true;
    let n = 0;
    try {
      const now = Date.now();
      schedList().forEach(r => {
        if (!r.enabled) return;
        // v141 回归修复：后端慢响应时，下一次 20 秒扫描可能赶在上一轮回调之前到。
        // 用一个 in-flight 时间戳锁住这次执行，等回调落地再放；5 分钟后视为僵死可重来。
        if (r.inFlightAt && now - r.inFlightAt < 300000) return;
        if (r.retryAt && r.retryAt > now) return;
        // v140：重试沿用原来那把钥匙，不另起新钥匙。
        // 以前失败时删掉 lastKey，下一分钟 schedDue 又给出新钥匙，同一个任务
        // 会在两个分钟各跑一次、各记一次成功。现在重试期间只认 retryKey。
        let key, isRetry = false;
        if (r.retryPending && r.retryKey) {
          key = r.retryKey;
          isRetry = true;
          r.retryAt = 0;
        } else {
          key = schedDue(r, now);
          if (!key || r.lastKey === key) return;
          r.lastKey = key;
        }
        r.inFlightAt = Date.now();      // 先落锁，再发请求
        saveDB();
        schedFire(r, (ok, err) => {
          delete r.inFlightAt;
          if (ok) {
            r.count = (r.count || 0) + 1;
            r.lastAt = Date.now();
            delete r.retryPending;
            delete r.retryKey;
            delete r.retryAt;
            delete r.retryTries;
            delete r.lastErr;
            if (r.kind === 'once') { r.enabled = false; r.firedAt = Date.now(); }
            n++;
          } else {
            const tries = (r.retryTries || 0) + 1;
            r.failCount = (r.failCount || 0) + 1;
            r.lastErr = String(err || '没跑成').slice(0, 80);
            r.lastErrAt = Date.now();
            if (tries <= 3) {
              // 3 分钟后用同一把钥匙再试；这一段里不认新钥匙，避免重复计数
              r.retryPending = true;
              r.retryKey = key;
              r.retryTries = tries;
              r.retryAt = Date.now() + 180000;
            } else {
              // 连续 4 次都没成：放过这一轮，等下一次自然到点
              delete r.retryPending;
              delete r.retryKey;
              delete r.retryTries;
              delete r.retryAt;
              r.lastKey = key;
              catchAdd(r, key, err);       // v149：排进补跑队列，网回来再补
            }
          }
          saveDB();
          if (typeof renderTasks === 'function') renderTasks();
        }, { runId: 'rule:' + r.id + ':' + key, retry: isRetry });
      });
      /* v149：规则扫完，看队列里有没有该补的——一次只补一条，别跟正跑的任务抢 */
      const q = chatBusy ? null : catchNext(now);
      if (q) {
        const r = schedList().filter(x => x.id === q.rule)[0];
        if (!r || !r.enabled) {
          catchRemove(q.k);                   // 规则被删或被停用，这条补跑作废
        } else {
          q.tries = (q.tries || 0) + 1;
          q.nextAt = Date.now() + CATCH_GAP;  // 先排下一次，失败了按间隔再来
          saveDB();
          schedFire(r, (ok, err) => {
            if (ok) { catchRemove(q.k); n++; }
            else {
              q.lastErr = String(err || '没跑成').slice(0, 80);
              if (q.tries >= CATCH_TRIES) catchRemove(q.k);
              saveDB();
            }
            if (typeof renderTasks === 'function') renderTasks();
          }, { runId: 'rule:' + r.id + ':' + q.key + ':replay' + q.tries,
               retry: true, quiet: true, catchup: true, key: q.key });
        }
      }
      if (n) saveDB();
    } finally {
      schedBusy = false;
    }
    return n;
  }

  /* 老的三条写死提醒搬进规则表：只种一次，用户删了就不再回来。
     v121 又加了「一天一条建议」，用版本号补种，不重复。
     v280：删除「夜间功课」（#8），新增每天凌晨的「记忆整理」（#7）。 */
  /* 每天静默查一次新版：只比版本号，不下载包；有新版就冒个泡，点不点由人决定 */
  function updateCheckQuiet() {
    const a = api();
    if (!a || typeof a.update_probe !== 'function' || updBusy) return 0;
    const url = (DB.updUrl || UPD_DEFAULT || '').trim();
    if (!url) return 0;
    Promise.resolve(a.update_probe(url)).then(d => {
      if (!d || !d.ok) return;
      if (d.upToDate) { DB.updNew = {}; saveDB(); return; }
      const seen = DB.updNew && DB.updNew.version;
      DB.updNew = { version: d.version || '', at: Date.now(), notes: d.notes || '' };
      saveDB();
      if (seen === DB.updNew.version) return;    // 同一版只打扰一次
      showBubble('有新版 ' + (d.version || '') + ' 了，去「更多 › 更新」点一键更新', 9000);
      notify('糯米', '有新版 ' + (d.version || '') + '，打开「更多 › 更新」点一键更新');
    }).catch(() => 0);
    return 1;
  }
  window.__updProbeNow = function () { return updateCheckQuiet(); };

  function schedSeed() {
    const list = schedList();
    // v247：给旧数据里的空间巡检/好友动态补上「避开模型高峰」标记（不改已有时间和开关）
    let patched = 0;
    // v280：夜间功课工具已删除，把旧存档里这条规则一起清掉（用户自己建的其它规则不动）
    for (let i = list.length - 1; i >= 0; i--) {
      const r = list[i];
      if (r && (r.op === 'goalwork' || String(r.title || '') === '夜间功课')) {
        list.splice(i, 1);
        patched++;
      }
    }
    list.forEach(r => {
      if (r && !r.offPeakOnly && (r.op === 'qqzone' || r.op === 'idea' || /空间巡检|好友动态|一条建议/.test(String(r.title || '')))) {
        r.offPeakOnly = true;
        patched++;
      }
      // v275：仍保持旧默认值的「主动陪聊」迁移成更自由的 15 分钟/08:00–22:45；用户改过的不动
      if (r && r.op === 'proactive' && Number(r.every) === 30 &&
          Array.isArray(r.window) && r.window[0] === '08:00' && r.window[1] === '22:30') {
        r.every = 15;
        r.window = ['08:00', '22:45'];
        patched++;
      }
    });
    if ((DB.schedSeedV || 0) >= 8) {
      if (patched) saveDB();
      return patched;
    }
    const seeds = [
      { title: '久坐与熬夜', kind: 'interval', every: 1, action: 'local', op: 'rest' },
      { title: '上课前提醒', kind: 'interval', every: 1, action: 'local', op: 'course' },
      { title: '待办到点', kind: 'interval', every: 1, action: 'local', op: 'todo' },
      // v280：每天凌晨静默整理一次记忆和性格（不用任何工具，只喂聊天/学习记录）
      { title: '记忆整理', kind: 'daily', time: '03:30', catchUp: true, action: 'local', op: 'mindtidy', quiet: true },
      { title: '每日一条建议', kind: 'daily', time: '10:00', catchUp: true, action: 'local', op: 'idea', offPeakOnly: true },
      { title: '每天查新版', kind: 'daily', time: '11:30', catchUp: true, action: 'local', op: 'updcheck' },
      // v131：QQ 值守（信箱空着就不发请求）+ 空间巡检（插件没开就不惊动模型）
      { title: 'QQ 消息值守', kind: 'interval', every: 30, window: ['08:00', '23:30'],
        action: 'local', op: 'qqtri', quiet: true },
      { title: 'QQ 空间巡检', kind: 'interval', every: 180, window: ['09:00', '23:00'],
        action: 'local', op: 'qqzone', quiet: true, offPeakOnly: true },
      // v275：每 15 分钟看一眼，合适就主动陪聊/提醒学习（更自由、更重陪伴，专注/免打扰仍由 proactiveProbe 把关）
      { title: '主动陪聊', kind: 'interval', every: 15, window: ['08:00', '22:45'],
        action: 'local', op: 'proactive' },
      // v242：晚上主动问今天学了什么，回答自动写进当天 day_log / 学习周报；规则面板里可改可关
      { title: '晚间学习复盘', kind: 'daily', time: '21:30', catchUp: true,
        action: 'local', op: 'studyask' },
      // v246：每天 20:00 自动展示一次好友最近的空间动态；错过可在当天补跑一次，规则面板里可改可关
      { title: '每日好友动态', kind: 'daily', time: '20:00', catchUp: true, action: 'say',
        offPeakOnly: true,
        prompt: (PURE.friendDigestTaskPrompt ? PURE.friendDigestTaskPrompt()
          : '先调用 qq_qzone_friends 查看好友最近空间动态，再用自己的语气讲给主人听；没看到就如实说，不要编。') }
    ];
    let add = 0;
    seeds.forEach(s => {
      if (list.some(r => r.title === s.title)) return;
      list.push(schedNorm(s));
      add++;
    });
    DB.schedSeeded = 1;
    DB.schedSeedV = 8;
    saveDB();
    return add;
  }

  // v250：独立补种「复习提醒」任务（不碰 schedSeedV，避免与 v247 的 offPeak 补丁交织）
  function schedSeedReview() {
    const list = schedList();
    if (list.some(r => r && r.title === '复习提醒')) return 0;
    list.push(schedNorm({
      title: '复习提醒', kind: 'daily', time: '19:00', catchUp: true,
      action: 'say',
      prompt: (PURE.reviewRemindTaskPrompt ? PURE.reviewRemindTaskPrompt()
        : '先调用 review_list 查今天该过和逾期的复习计划，有就用两三句提醒主人，没有就别硬找话说。')
    }));
    saveDB();
    return 1;
  }

  window.__schedState = function () {
    return { rules: schedList().map(r => ({ id: r.id, title: r.title, kind: r.kind, action: r.action,
                                            op: r.op || '', time: r.time || '', days: r.days || [],
                                            every: r.every || 0, lastKey: r.lastKey || '',
                                            count: r.count || 0, enabled: !!r.enabled })) };
  };
  window.__schedAdd = function (r) {
    const x = schedNorm(r || {});
    schedList().push(x);
    saveDB();
    return x;
  };
  window.__schedFire = function (id) {
    const r = schedList().filter(x => x.id === id)[0];
    if (!r) return 0;
    return schedFire(r) ? 1 : 0;
  };
  window.__schedTick = function () { return schedTick(); };
  // v139 自检用：单次事件（onlyDate）在不在某天、周次怎么写、去重键
  window.__courseProbe = function (c, week, dateKey) {
    return { active: courseActive(c, week, dateKey), week: weekText(c || {}), key: weeksKey(c || {}) };
  };
  window.__probeCheck = function (h) { return proactiveProbe(h); };
  window.__ideaNow = function (h) { return ideaSuggest(h); };
  window.__proactiveNow = function (h) { return proactiveCompanion(h); };
  window.__proactiveFacts = function (h) { return proactiveFacts(h); };
  window.__proactivePlan = function (h) {
    const f = proactiveFacts(h);
    return PURE.proactivePick ? PURE.proactivePick(f, {
      said: proDay().said, idleCasualMin: proCasualIdleMin(companionCfg().mode)
    }) : null;
  };
  window.__mindTidyNow = function () { return mindTidy(true); };
  window.__mindTidyApply = function (text) { return mindTidyApply(String(text || '')); };
  window.__mindTidyState = function () { return Object.assign({}, mindTidyState()); };
  window.__mindTidyChanges = function () {
    const st = mindTidyState();
    return { status: st.status || '', at: st.at || 0, freq: mindTidyFreq(),
             changes: Array.isArray(st.changes) ? st.changes.slice() : [],
             canUndo: !!(st.undo && !st.undone), undone: !!st.undone };
  };
  window.__mindTidyUndo = function () { return mindTidyUndo(); };
  window.__mindTidyFreq = function (mode) { return mindTidySetFreq(mode); };
  window.__proState = function () {
    const p = proDay();
    const mode = companionCfg().mode;
    return { day: p.day, count: p.count, cap: proDayCap(mode), mode: mode,
             lastAt: p.lastAt || 0, said: (p.said || []).slice() };
  };
  window.__schedBoot = function () {
    const n = schedSeed() + schedSeedReview() + ensureMindTidyAuto();
    if (window.__mindBoot) window.__mindBoot();
    return schedTick() + n;
  };

  /* 后台任务的结果：不抢前台的流式气泡，直接落一条消息 + 冒个泡。
     v147：带 run_id/attempt 的，消息 id 固定成 bg:<运行ID>:<尝试号>——
     同一件事重发或迟到重投都只留一条，不会把同一句话说两遍。 */
  /* v234：Agent 的 chat_sticker 工具让桌宠在当前聊天里发一张表情包 */
  window.__petSticker = function (st) {
    if (!st || typeof st !== 'object' || !String(st.name || st.id || '').trim()) return false;
    const name = String(st.name || '表情包').slice(0, 40);
    const sticker = {
      id: String(st.id || '').slice(0, 80), name: name,
      mood: String(st.mood || '').slice(0, 20),
      tags: Array.isArray(st.tags) ? st.tags.map(x => String(x).slice(0, 20)).slice(0, 6) : [],
      thumb: String(st.thumb || '').slice(0, 180000)
    };
    pushMsg('pet', '[表情包：' + name + ']', { sticker: sticker });
    chatRender();
    try { if (!CHAT_ONLY) showBubble('（发来一张表情包：' + name + '）', 3600); } catch (e) {}
    try { petReact('happy'); } catch (e) {}
    try {
      if (/笑|哈哈|开心|happy|laugh|joy/i.test(name + ' ' + sticker.mood + ' ' + sticker.tags.join(' '))) setExp('happy', 3600);
    } catch (e) {}
    return true;
  };

  /* v235：看图工具把图直接发到聊天里；支持 dataUrl 与 http(s) 链接 */
  window.__petImage = function (im) {
    if (!im || typeof im !== 'object') return false;
    const src = String(im.src || im.url || '').slice(0, 180000);
    if (!/^(data:image\/|https?:\/\/)/i.test(src)) return false;
    const caption = String(im.caption || '').slice(0, 120);
    pushMsg('pet', caption || '[图片]', { image: { src: src, caption: caption } });
    chatRender();
    try { if (!CHAT_ONLY) showBubble('（发来一张图片）', 3000); } catch (e) {}
    return true;
  };

  window.__agentSay = function (text, meta) {
    // v280：定期记忆/性格整理是纯后台 JSON 补丁，不进聊天、不弹泡
    if (meta && meta.mindTidy) {
      if (meta.failed) mindTidyFail(String(meta.err || text || 'failed'));
      else mindTidyApply(String(text || ''), meta);
      return;
    }
    const raw = stripToolXml(String(text || '')).trim();
    if (!raw) return;
    const plain = stripEmoteTag(raw);
    const rid = meta && meta.run_id ? String(meta.run_id) : '';
    const att = Number((meta && meta.attempt) || 0) || 1;
    const mid = rid ? 'bg:' + rid + ':' + att : '';
    /* 模型没回话：换成本地的一句实话（还欠几件、下一节课、打卡进度），
       失败原因只写进 debug.log，不往聊天里丢 HTTP 码。也不涨好感、不弹系统通知。 */
    if (meta && meta.failed) {
      const line = localBrief();
      try { const a0 = api(); if (a0 && a0.log) a0.log('[offline] ' + raw.slice(0, 140)); } catch (e) { /* ignore */ }
      // v234：配置了模型（或已连通）时，失败只记日志，不再冒充离线回复。
      if (chatReady() || modelConfigured()) return;
      if (mid && getChat().some(m => m && m.id === mid)) return;
      // v149：重试的 4 次会各报一次同样的离线短句，同一句一天只说一次
      if (!sayOnce('offline:' + line)) return;
      pushMsg('sys', line, mid ? { id: mid } : null);
      chatRender();
      if (!(meta && meta.quiet)) showBubble(line, 7000);
      return;
    }
    // v234：主动陪聊的回复是提前发出的，途中若已经进入专注/免打扰时段就别在专注时冒出来
    if (meta && meta.proactive && (isFocusing() || inQuietHours())) return;
    const maxMsgs = meta && Number(meta.maxMsgs) > 1 ? Math.min(2, Number(meta.maxMsgs)) : 1;
    const parts = maxMsgs > 1
      ? raw.split(/\n\s*\n+/).map(s => s.trim()).filter(Boolean).slice(0, maxMsgs)
      : [raw];
    const send = parts.length ? parts : [raw];
    let added = false;
    send.forEach((part, i) => {
      const id = mid ? (i ? mid + ':' + (i + 1) : mid) : '';
      if (id && getChat().some(m => m && m.id === id)) return;
      pushMsg('pet', part, id ? { id: id } : null);
      added = true;
    });
    if (!added) return;
    chatRender();
    const em = emoteOf(raw);
    if (em) setExp(em, 4200);
    if (!(meta && meta.quiet)) {        // 夜里的功课不弹泡、不弹通知，早上翻聊天能看到
      showBubble(plain.replace(/\n{2,}/g, '\n'), 7000);
      const greetKind = meta && meta.greetKind;
      petReact(greetKind === 'morning' ? 'happy' : (greetKind === 'night' ? 'nod' : 'alert'));
      notify((meta && meta.notifyTitle) || (meta && meta.title) || '糯米', plain.slice(0, 60));
    }
    bumpAffinity(1, 'sched');
  };

  /* v148：模型不通的时候别只说「没跑成」——用手上已经有的状态说一句人话 */
  function localBrief() {
    const now = new Date();
    const tom = new Date(now); tom.setDate(tom.getDate() + 1);
    const today = ymd(now);
    const dow = (now.getDay() + 6) % 7 + 1;      // 课表里 1=周一
    const ctx = {
      now: { date: today, tomorrow: ymd(tom),
             hm: pad(now.getHours()) + ':' + pad(now.getMinutes()), dow: dow },
      todos: (DB.todos || []).map(t => ({ text: t.text, date: t.date, done: !!t.done })),
      courses: (DB.courses || []).map(c => ({ name: c.name, day: c.day, start: c.start })),
      dues: (DB.dues || []).map(d => ({ name: d.name, date: d.date })),
      focusMin: focusMinsOn(today),
      ckDone: ckDoneOn(today),
      ckTotal: getTasks().length
    };
    window.__lastBriefCtx = ctx;
    let body = '';
    try { body = (PURE.offlineBrief ? PURE.offlineBrief(ctx) : ''); } catch (e) { body = ''; }
    return body ? '网没通，我先自己看一眼：' + body : '网没通，手头也没查出什么要说的，你忙你的';
  }
  window.__offlineBrief = localBrief;

  /* v151：安排今晚。草案全在本地算（课表占位、过期优先），模型只负责把它讲成人话；
     确认之前一个字节都不写，确认后按稳定 id 落到待办上。 */
  function planCtx(a) {
    a = a || {};
    const now = new Date();
    const dow = (now.getDay() + 6) % 7 + 1;
    const today = ymd(now);
    const isToday = !a.date || a.date === today;
    const wk = currentWeek();
    return {
      now: { date: isToday ? today : String(a.date), dow: dow,
             hm: pad(now.getHours()) + ':' + pad(now.getMinutes()) },
      isToday: isToday,
      date: isToday ? today : String(a.date || ''),
      window: { from: a.from || '19:30', to: a.to || '22:30' },
      todos: (DB.todos || []).map(t => ({ id: t.id, text: t.text, date: t.date || '',
                                          at: t.at || '', done: !!t.done })),
      courses: (getCourses() || [])
        .filter(c => !c.tba && c.start && courseActive(c, wk, today))
        .map(c => ({ name: c.name, day: c.day, start: c.start, end: c.end || '' })),
      // v154：到期的错题排在今晚第一块
      mistakes: PURE.mistakeDue(DB.mistakes || [], String(a.date || today))
        .map(m => ({ id: m.id, subject: m.subject || '', text: m.text || '' })),
      goals: goalList().map(g => ({ id: g.id || '', title: g.title || '', status: g.status || 'active',
        steps: (g.steps || []).map(s => ({ text: s.text || '', done: !!s.done })) }))
    };
  }
  window.__planDraft = function (a) {
    const d = PURE.planEvening ? PURE.planEvening(planCtx(a)) : null;
    return d || { ok: false, reason: '这个版本没有排课函数', blocks: [], conflicts: [] };
  };

  /* v152：本周复盘。数字只从本地记录算，模型不许改；它只写进展和建议。 */
  function weekCtxData(off) {
    const mon = weekStartAt(Number(off) || 0);
    const end = new Date(mon); end.setDate(mon.getDate() + 6);
    const ds0 = ymd(mon), ds1 = ymd(end);
    const tasks = getTasks();
    const days = [];
    for (let i = 0; i < 7; i++) {
      const dt = new Date(mon); dt.setDate(mon.getDate() + i);
      const ds = ymd(dt);
      const live = tasks.filter(t => !t.since || ds >= t.since);
      days.push({ date: ds, dow: i + 1,
                  focusMin: focusMinsOn(ds), focusRounds: focusRoundsOn(ds),
                  done: todoDoneOn(ds),
                  ckDone: live.filter(t => taskDone(t, ds)).length,
                  ckTotal: live.length });
    }
    const todos = [];
    (DB.todos || []).forEach(t => {
      if (!t.done) return;
      const d = todoDoneDay(t) || '';
      if (d >= ds0 && d <= ds1) todos.push({ text: t.text, date: d });
    });
    const taskRows = tasks.map(t => {
      let hit = 0, all = 0;
      days.forEach(x => {
        if (t.since && x.date < t.since) return;
        all++;
        if (taskDone(t, x.date)) hit++;
      });
      return { name: t.name, hit: hit, all: all };
    });
    return { weekStart: ds0, weekEnd: ds1, days: days, todos: todos, tasks: taskRows,
             reviews: (DB.reviews || []).slice(-6),
             mistakes: weekMistakes(ds0, ds1) };
  }
  /* v154：这周过了几道错题（按最后过的那天落周内算），以及本周口径下还有几道到期 */
  function weekMistakes(ds0, ds1) {
    const all = DB.mistakes || [];
    let reviewed = 0;
    all.forEach(m => {
      if (!m || !m.lastAt) return;
      const d = new Date(m.lastAt);
      if (isNaN(d.getTime())) return;
      const ds = ymd(d);
      if (ds >= ds0 && ds <= ds1) reviewed++;
    });
    const today = todayKey();
    const due = (today >= ds0 && today <= ds1) ? PURE.mistakeDue(all, today).length : 0;
    return { reviewed: reviewed, due: due };
  }
  window.__weekCtx = weekCtxData;
  window.__wkDigest = function (off) {
    const c = weekCtxData(off);
    return PURE.weekDigest ? PURE.weekDigest(c) : { ok: false, days: c.days };
  };
  window.__wkReviewMd = function (off, progress, advice) {
    const d = window.__wkDigest(off);
    return PURE.weekMarkdown ? PURE.weekMarkdown(d, { progress: progress, advice: advice }) : '';
  };
  window.__wkReviewSave = function (off, progress, advice) {
    const d = window.__wkDigest(off);
    const md = window.__wkReviewMd(off, progress, advice);
    const ok = saveTextFile('糯米-周复盘-' + String(d.weekStart || todayKey()) + '.md', md, 'text/markdown');
    return { ok: ok, bytes: md.length, md: md };
  };

  /* v200 F2：月 / 学期复盘上下文。日字段与周报一致（focusMin/focusRounds/done/ckDone/
     ckTotal），数字全部本地算；学期起点取课表第 1 周周一，课表为空时退化到学期内第一条
     规定日期并由 digest 标注空态。 */
  function periodCtxData(kind, off) {
    const tasks = getTasks();
    const now = new Date();
    const offN = Number(off) || 0;
    let start, end;
    if (kind === 'term') {
      const wk1 = DB.week1 ? new Date(DB.week1 + 'T00:00:00') : null;
      if (wk1 && !isNaN(wk1.getTime())) start = wk1;
      else {
        const first = (DB.todos || []).map(t => t.date || '').filter(Boolean).sort()[0];
        start = first ? new Date(first + 'T00:00:00') : new Date(now.getFullYear(), now.getMonth(), 1);
      }
      end = now;
    } else {
      const m = new Date(now.getFullYear(), now.getMonth() - offN, 1);
      start = new Date(m.getFullYear(), m.getMonth(), 1);
      end = new Date(m.getFullYear(), m.getMonth() + 1, 0);
      if (end > now && offN === 0) end = now;
    }
    const days = [];
    const cur = new Date(start);
    const endDs = ymd(end);
    while (ymd(cur) <= endDs) {
      const ds = ymd(cur);
      const live = tasks.filter(t => !t.since || ds >= t.since);
      days.push({ date: ds, focusMin: focusMinsOn(ds), focusRounds: focusRoundsOn(ds),
        done: todoDoneOn(ds), ckDone: live.filter(t => taskDone(t, ds)).length, ckTotal: live.length });
      cur.setDate(cur.getDate() + 1);
    }
    // 学期口径：按周分组，便于挑「最稳的一周」
    const weekMap = new Map();
    days.forEach(x => {
      const w = weekOfDate(DB.week1, x.date);
      const mon = w ? '第' + w + '周' : (function () {
        const dt = new Date(x.date + 'T00:00:00'); const wd = (dt.getDay() + 6) % 7;
        dt.setDate(dt.getDate() - wd); return 'W' + ymd(dt);
      })();
      if (!weekMap.has(mon)) weekMap.set(mon, []);
      weekMap.get(mon).push(x);
    });
    const weeks = Array.from(weekMap.entries()).map(([label, ds]) => ({ label: label, days: ds }));
    const todos = [];
    (DB.todos || []).forEach(t => {
      if (!t.done) return;
      const d = todoDoneDay(t) || '';
      if (d >= ymd(start) && d <= endDs) todos.push({ text: t.text, date: d });
    });
    return { range: kind, start: ymd(start), end: endDs, days: days, weeks: weeks,
      todos: todos, mistakes: weekMistakes(ymd(start), endDs) };
  }
  window.__periodDigest = function (kind, off) {
    const c = periodCtxData(kind, off);
    return kind === 'term' ? PURE.termDigest(c) : PURE.monthDigest(c);
  };
  window.__periodMd = function (kind, off, advice) {
    const d = window.__periodDigest(kind, off);
    const first = (d.days || [])[0];
    return PURE.periodMarkdown(d, { advice: advice || '', start: first ? first.date : '', end: d.range === 'term' ? '' : (d.days || []).length ? d.days[d.days.length - 1].date : '' });
  };

  /* v147：开机看一眼台账——近期没跑完/没跑成的任务捞出来说一句。
     v215：过期任务由后端直接收口不再问；bg_boot_take 领取即落「已问」标记，
     同一中断只问一次；多条合并成一句，避免每次启动刷一屏重跑询问。 */
  function bgBoot() {
    const a = api();
    if (!a || typeof a.bg_boot_take !== 'function') return Promise.resolve(false);
    return Promise.resolve(a.bg_boot_take(3)).then(r => {
      const rows = ((r && r.rows) || []).filter(Boolean);
      if (!rows.length) return false;
      const seen = new Set(getChat().map(m => m && m.id));
      const latest = rows[0] || {};
      const when = latest.started ? new Date(latest.started).toTimeString().slice(0, 5) : '';
      let mid, text;
      if (rows.length === 1) {
        const x = rows[0];
        mid = 'bg:' + x.run_id + ':i';
        const why = x.status === 'error' ? '没跑成' : '没跑完就退出了';
        text = '上次「' + (x.title || '定时任务') + '」'
          + (when ? when + ' ' : '') + why + '，要我重跑一遍吗';
      } else {
        mid = 'bg:boot:' + rows.map(x => x.run_id).slice().sort().join('+');
        const names = rows.slice(0, 3)
          .map(x => '「' + (x.title || '定时任务') + '」').join('、');
        text = '上次有 ' + rows.length + ' 个后台任务没跑完（' + names
          + '），要我重跑一遍吗';
      }
      if (seen.has(mid)) return false;
      pushMsg('sys', text, { id: mid });
      chatRender();
      showBubble(text, 6000);
      return true;
    }).catch(() => false);
  }

  /* ================= 记忆文件 / 目标（v120） =================
     以前「记忆」只活在 data.json 的字段里，用户看不见也改不了。
     现在主副本是 %APPDATA%\WhalePet\memory.md 和 goals.json：
     人能直接用记事本打开、加一行、删一行，下次启动它读回来接着用。 */
  function memHead() {
    return ['# 糯米的记事本', '',
            '> 这个文件它自己会读也会写。想让它记住什么，直接加一行「- 内容」就行。', '',
            '## 记住的事', ''].join('\n');  }
  function memKey(text) {
    return String(text || '').replace(/\s+/g, ' ').trim();
  }
  function memAllItems() {
    DB.mem = DB.mem && typeof DB.mem === 'object' ? DB.mem : { items: [] };
    DB.mem.items = Array.isArray(DB.mem.items) ? DB.mem.items : [];
    return DB.mem.items;
  }
  function memActiveItems() {
    return memAllItems().filter(x => x && !x.deleted);
  }
  function memDeletedKeys() {
    const out = {};
    memAllItems().forEach(x => { if (x && x.deleted && x.text) out[memKey(x.text)] = 1; });
    return out;
  }
  function memStripDeleted(text) {
    const dead = memDeletedKeys();
    return String(text || '').split('\n').filter(line => {
      const m = /^\s*-\s+(.+?)\s*$/.exec(line);
      return !(m && dead[memKey(m[1])]);
    }).join('\n');
  }
  function memNormText(text) {
    let t = String(text || '').replace(/\r\n/g, '\n').trim();
    if (!t) t = memHead();
    if (t.indexOf('## 记住的事') < 0) t += '\n\n## 记住的事\n';
    t = t.replace(/## 记住的事[ \t]*(?=-)/g, '## 记住的事\n');   // 修掉「## 记住的事- 条目」粘在一起的老格式
    return t.replace(/\s+$/, '') + '\n';
  }
  function memLines(text) {
    return String(text || '').split('\n')
      .filter(l => /^\s*-\s+\S/.test(l))
      .map(l => l.replace(/^\s*-\s+/, '').trim())
      .filter(Boolean);
  }
  let memWriteChain = Promise.resolve();
  function memWriteFile() {
    DB.memFile = memNormText(DB.memFile);
    const text = DB.memFile;
    const a = api();
    if (a && typeof a.mem_write === 'function') {
      memWriteChain = memWriteChain.catch(() => {}).then(() => a.mem_write(text)).catch(() => {});
    }
  }
  let memSyncSeq = 0;
  function memSyncFromFile() {
    const seq = memSyncSeq;
    const a = api();
    if (!a || typeof a.mem_read !== 'function') return;
    Promise.resolve(a.mem_read()).then(r => {
      if (seq !== memSyncSeq) return;   // 用户已经在面板里改过，别让迟到的读文件回写盖掉
      if (!r || !r.ok) return;
      // memory.md 是导入/导出视图；文件还没建好时，先用已迁移的 memFile 或结构化条目生成。
      let raw = memNormText(r.text);
      if (!String(r.text || '').trim()) {
        if (memLines(DB.memFile).length) raw = memNormText(DB.memFile);
        else {
          const active = memActiveItems();
          if (active.length) raw = memNormText(memHead() + active.map(x => '- ' + x.text).join('\n') + '\n');
        }
      }
      const items = memAllItems();
      const have = {};
      items.forEach(it => { if (it && !it.deleted && it.text) have[memKey(it.text)] = 1; });
      const dead = memDeletedKeys();
      let add = 0;
      memLines(raw).forEach(t => {
        const key = memKey(t);
        if (!key || dead[key] || have[key]) return;
        items.push({ id: 'mf' + (add++) + Date.now().toString(36), text: t, at: Date.now(),
                     createdAt: new Date().toISOString(), source: 'file', weight: 3, kind: 'fact',
                     confidence: 0.6, tags: [], aliases: [], uses: 0,
                     lastUsedAt: null, expiresAt: null, deleted: false, deletedAt: null });
        have[key] = 1;
      });
      const cleaned = memNormText(memStripDeleted(raw));
      DB.memFile = cleaned;
      if (add || cleaned !== raw) saveDB();
      if (!String(r.text || '').trim() || cleaned !== raw) memWriteFile(); // 首启或清掉墓碑行时落盘
      renderMind();
    }).catch(() => {});
  }
  function memFindItem(keyword, id) {
    const kw = memKey(keyword), slim = s => memKey(s).replace(/\s+/g, ''), want = String(id || '');
    const list = memActiveItems();
    if (want) return { item: list.filter(x => x.id === want)[0] || null, many: 0, cands: [] };
    if (!kw) return { item: null, many: 0, cands: [] };
    const exact = list.filter(x => memKey(x.text) === kw);
    if (exact.length === 1) return { item: exact[0], many: 1, cands: [] };
    const part = list.filter(x => slim(x.text).indexOf(slim(kw)) >= 0);
    if (part.length === 1) return { item: part[0], many: 1, cands: [] };
    return { item: null, many: part.length, cands: part.slice(0, 4).map(x => x.text) };
  }
  function memAddItem(text, source) {
    const line = memKey(String(text || '').slice(0, 200));
    if (!line) return null;
    const items = memAllItems();
    // 用户明确重新加同一条，撤掉墓碑，允许它重新生效。
    items.forEach(it => { if (it && it.deleted && memKey(it.text) === line) it.deleted = false; });
    const old = items.filter(it => it && !it.deleted && memKey(it.text) === line)[0];
    if (old) return old;
    const it = { id: 'm' + Date.now().toString(36) + Math.random().toString(36).slice(2, 4),
      text: line, kind: 'fact', tags: [], aliases: [], confidence: 0.6, weight: 3,
      createdAt: new Date().toISOString(), lastUsedAt: null, uses: 0,
      source: source || 'chat', expiresAt: null, deleted: false, deletedAt: null };
    items.push(it);
    return it;
  }
  function memDeleteItem(item) {
    if (!item) return false;
    memSyncSeq++;
    item.deleted = true;
    item.deletedAt = new Date().toISOString();
    DB.memFile = memNormText(memStripDeleted(DB.memFile));
    memWriteFile(); saveDB(); renderMind();
    return true;
  }
  function memUpdateItem(from, to) {
    const hit = memFindItem(from, '');
    if (!hit.item) {
      return { ok: false, err: hit.many > 1 ? '记忆里有好几条都能对上，换一个更准的说法' : '记事本里没找到「' + (from || '') + '」' };
    }
    const newText0 = memKey(String(to || ''));
    if (!newText0) return { ok: false, err: '要改成什么？' };
    const oldText = hit.item.text;
    const needle = Array.from(String(from || '')).map(ch => ch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s*');
    let newText = oldText.replace(new RegExp(needle, 'i'), newText0);
    if (newText === oldText) newText = newText0;
    hit.item.text = newText;
    const lines = memLines(DB.memFile).map(t => memKey(t) === memKey(oldText) ? newText : t);
    DB.memFile = memNormText(memHead() + lines.map(t => '- ' + t).join('\n') + '\n');
    memWriteFile(); saveDB(); renderMind();
    return { ok: true, id: hit.item.id, old: oldText, text: newText,
             summary: '已把「' + oldText.slice(0, 16) + '」改成「' + newText.slice(0, 16) + '」' };
  }
  function memApplyText(text, authoritative) {
    memSyncSeq++;
    const raw = memNormText(text);
    const lines = memLines(raw);
    const lineKeys = {};
    lines.forEach(t => { lineKeys[memKey(t)] = 1; });
    const items = memAllItems();
    if (authoritative) {
      items.forEach(it => {
        if (it && !it.deleted && !lineKeys[memKey(it.text)]) {
          it.deleted = true;
          it.deletedAt = new Date().toISOString();
        }
      });
    }
    lines.forEach(t => {
      const key = memKey(t);
      if (!key) return;
      const dead = items.filter(it => it && it.deleted && memKey(it.text) === key)[0];
      if (dead) dead.deleted = false;
      if (!items.filter(it => it && !it.deleted && memKey(it.text) === key).length) memAddItem(t, 'file');
    });
    DB.memFile = memNormText(memStripDeleted(raw));
    memWriteFile(); saveDB(); renderMind();
    return true;
  }
  function memAppend(text) {
    memSyncSeq++;
    const it = memAddItem(text, 'chat');
    if (!it) return false;
    const line = memKey(it.text);
    if (memLines(DB.memFile).indexOf(line) < 0) {
      DB.memFile = memNormText(DB.memFile).replace(/\s+$/, '') + '\n- ' + line + '\n';
    }
    memWriteFile(); saveDB(); renderMind();
    return true;
  }
  function goalList() { DB.goals = Array.isArray(DB.goals) ? DB.goals : []; return DB.goals; }
  function goalSave() {
    const a = api();
    if (a && typeof a.goals_write === 'function') {
      try { a.goals_write(JSON.stringify(goalList())); } catch (e) { /* ignore */ }
    }
  }
  function goalSyncFromFile() {
    const a = api();
    if (!a || typeof a.goals_read !== 'function') return;
    Promise.resolve(a.goals_read()).then(r => {
      if (!r || !r.ok) return;
      if (Array.isArray(r.goals) && r.goals.length) DB.goals = r.goals;
      else goalSave();
      renderMind();
    }).catch(() => {});
  }
  function goalNew(title, why, steps) {
    return { id: 'g' + Date.now().toString(36) + Math.random().toString(36).slice(2, 4),
             title: String(title || '').trim().slice(0, 60), why: String(why || '').slice(0, 200),
             status: 'active', createdAt: Date.now(), updatedAt: Date.now(),
             steps: (Array.isArray(steps) ? steps : []).filter(Boolean).slice(0, 12)
               .map(s => ({ text: String(s).slice(0, 80), done: false })) };
  }
  function goalProgress(g) {
    const steps = g.steps || [];
    if (!steps.length) return g.status === 'done' ? '完成' : '进行中';
    return steps.filter(s => s.done).length + '/' + steps.length + ' 步';
  }
  function goalFind(kw) {
    const k = String(kw || '').trim();
    const list = goalList();
    if (!k) return { hit: null, many: 0, cands: [] };
    const exact = list.filter(g => g.title === k);
    if (exact.length === 1) return { hit: exact[0], many: 1, cands: [] };
    const part = list.filter(g => g.title.indexOf(k) >= 0);
    if (part.length === 1) return { hit: part[0], many: 1, cands: [] };
    return { hit: null, many: part.length, cands: part.slice(0, 4).map(g => g.title) };
  }

  function renderMind() {
    const ta = $('mindMem'), box = $('mindGoals'), cnt = $('mindMemN');
    if (ta && document.activeElement !== ta) ta.value = memNormText(DB.memFile);
    if (cnt) cnt.textContent = memLines(DB.memFile).length + ' 条';
    renderMindTidy();
    const em0 = $('moreMindS');
    if (em0) em0.textContent = goalList().filter(g => g.status !== 'done').length + ' 个目标';
    if (!box) return;
    const list = goalList().filter(g => g.status !== 'done');
    if (!list.length) {
      box.innerHTML = '<div class="mind-empty">还没有目标。跟它说「我想在月底前把真题刷完」，它会记在这儿。</div>';
      return;
    }
    box.innerHTML = list.map(g => {
      const steps = (g.steps || []).map(s =>
        '<li class="' + (s.done ? 'done' : '') + '"><s></s>' + esc(s.text) + '</li>').join('');
      return '<div class="goal" data-gid="' + esc(g.id) + '">'
        + '<div class="goal-h"><b>' + esc(g.title) + '</b><em>' + esc(goalProgress(g)) + '</em></div>'
        + (g.why ? '<div class="goal-why">' + esc(g.why) + '</div>' : '')
        + (steps ? '<ul class="goal-steps">' + steps + '</ul>' : '') + '</div>';
    }).join('');
  }

  window.__mindState = function () {
    return { memPath: '', memLines: memLines(DB.memFile), memText: memNormText(DB.memFile),
             memItems: memAllItems().map(x => ({ id: x.id, text: x.text, deleted: !!x.deleted })),
             goals: goalList().map(g => ({ id: g.id, title: g.title, status: g.status,
                                           steps: (g.steps || []).map(s => s.text + (s.done ? '✓' : '')) })) };
  };
  window.__mindBoot = function () { memSyncFromFile(); goalSyncFromFile(); };

  /* ---- 文件与搜索设置（v122） ---- */
  function fillFilesCfg() {
    const a = api();
    if (!a || typeof a.files_get !== 'function') return;
    Promise.resolve(a.files_get()).then(r => {
      if (!r || !r.ok) return;
      const c = r.cfg || {};
      if ($('setSearx')) $('setSearx').value = c.searx || '';
      if ($('setDeepSeekSearch')) $('setDeepSeekSearch').checked = c.deepseekSearch !== false;
      if ($('setRoots')) $('setRoots').value = (c.roots || []).join('\n');
      if ($('setVault')) $('setVault').value = c.vault || '';
      if ($('setAutoWrite')) $('setAutoWrite').checked = !!c.autoApprove;
      const em = $('moreFilesS');
      if (em) em.textContent = (c.roots || []).length + ' 个目录';
    }).catch(() => {});
  }
  function saveFilesCfgUI() {
    const a = api();
    if (!a || typeof a.files_save !== 'function') { showBubble('这个版本存不了配置', 1800); return; }
    const roots = ($('setRoots') ? $('setRoots').value : '').split('\n').map(s => s.trim()).filter(Boolean);
    if (!roots.length) { showBubble('至少留一个目录', 1800); return; }
    const patch = { searx: (($('setSearx') ? $('setSearx').value : '').trim() || 'http://127.0.0.1:8080'),
                    deepseekSearch: !!($('setDeepSeekSearch') && $('setDeepSeekSearch').checked),
                    roots: roots,
                    vault: ($('setVault') ? $('setVault').value : '').trim(),
                    autoApprove: !!($('setAutoWrite') && $('setAutoWrite').checked) };
    Promise.resolve(a.files_save(patch)).then(r => {
      showBubble(r && r.ok ? '存好了，下一句就按这个来' : ('没存成：' + ((r && r.err) || '')), 2200);
      fillFilesCfg();
    }).catch(() => showBubble('没存成', 1600));
  }

  /* ---- v226：对话内分级免确认 / 全部放行 ---- */
  let approvalAllowAll = false;
  function approvalSetMode(mode, confirm) {
    const a = api();
    if (!a || typeof a.approval_policy_set_mode !== 'function') {
      showBubble('这个版本不支持权限切换', 1800);
      return;
    }
    return Promise.resolve(a.approval_policy_set_mode({ mode, confirm: !!confirm })).then(r => {
      if (r && r.ok) {
        showBubble(mode === 'all' ? '已开启全部放行，可随时在这里关闭' : '已恢复分级确认', 2200);
      } else {
        showBubble((r && r.err) || '切换失败', 2200);
      }
      renderApprovalPerms();
      return r;
    }).catch(() => {
      showBubble('切换失败', 1800);
      renderApprovalPerms();
    });
  }
  function bindApprovalPermsOnce() {
    const root = $('approvalBox');
    if (!root || root.dataset.bound === '1') return;
    root.dataset.bound = '1';
    const all = $('approvalAll');
    const arm = $('approvalArm');
    if (all) all.addEventListener('change', () => {
      if (approvalAllowAll) {
        approvalSetMode('safe', false);
      } else {
        all.checked = false;
        if (arm) arm.hidden = false;
      }
    });
    const yes = $('approvalAllConfirm');
    if (yes) yes.addEventListener('click', () => approvalSetMode('all', true));
    const cancel = $('approvalAllCancel');
    if (cancel) cancel.addEventListener('click', () => {
      if (arm) arm.hidden = true;
      if (all) all.checked = approvalAllowAll;
    });
  }
  function renderApprovalPerms() {
    const box = $('approvalList');
    const cnt = $('approvalCount');
    const all = $('approvalAll');
    const arm = $('approvalArm');
    const root = $('approvalBox');
    const a = api();
    if (!box) return;
    bindApprovalPermsOnce();
    if (!a || typeof a.approval_policy_get !== 'function') {
      box.innerHTML = '<div class="hint">当前版本不支持分级权限。</div>';
      return;
    }
    Promise.resolve(a.approval_policy_get()).then(r => {
      if (!r || r.ok === false) {
        box.innerHTML = '<div class="hint">权限配置读取失败。</div>';
        return;
      }
      const items = r.items || [];
      approvalAllowAll = !!r.allowAll;
      if (root) root.classList.toggle('is-all', approvalAllowAll);
      if (all) all.checked = approvalAllowAll;
      if (arm) arm.hidden = true;
      if (cnt) {
        cnt.textContent = approvalAllowAll ? '全部放行'
          : (items.length ? items.length + ' 类免确认' : '每次询问');
      }
      if (approvalAllowAll) {
        box.innerHTML = '<div class="approval-warn">总开关已开启：Agent 发起的命令、文件、删除、外发消息和插件动作都会直接执行。</div>';
        return;
      }
      if (!items.length) {
        box.innerHTML = '<div class="approval-empty">还没有单项免确认。点确认卡上的“以后直接执行”后会出现在这里。</div>';
        return;
      }
      box.innerHTML = items.map(it =>
        '<div class="approval-row"><span>' + esc(it.label || it.key) + '</span>'
        + '<button type="button" data-approval-revoke="' + esc(it.key) + '">恢复询问</button></div>'
      ).join('');
      box.onclick = e => {
        const btn = e.target.closest('[data-approval-revoke]');
        if (!btn) return;
        const key = btn.dataset.approvalRevoke;
        btn.disabled = true;
        Promise.resolve(a.approval_policy_revoke({ key })).then(res => {
          if (res && res.ok) {
            showBubble('已恢复为每次询问', 1600);
            renderApprovalPerms();
          } else {
            btn.disabled = false;
            showBubble((res && res.err) || '撤销失败', 1800);
          }
        }).catch(() => { btn.disabled = false; });
      };
    }).catch(() => {
      box.innerHTML = '<div class="hint">权限配置读取失败。</div>';
    });
  }
  window.renderApprovalPerms = renderApprovalPerms;

  /* ---- 插件（v128） ----
     宿主在 Python 那边扫描 plugins/ 目录，这里只负责把清单画出来，
     勾一下 = 加载/停掉，改完配置立刻生效。 */
  function plugMsg(text, bad) {
    const el = $('plugMsg');
    if (el) { el.textContent = text; el.style.color = bad ? '#B4574B' : ''; }
  }
  let plugCache = null;
  function renderPlugins() {
    const box = $('plugList');
    if (!box) return;
    const a = api();
    if (!a || typeof a.plugins_list !== 'function') {
      box.innerHTML = '<div class="hint">这个版本没带插件层</div>';
      return;
    }
    Promise.resolve(a.plugins_list()).then(r => {
      if (!r || r.ok === false) { box.innerHTML = '<div class="hint">读不到插件清单</div>'; return; }
      plugCache = r;
      const items = r.items || [];
      const cnt = $('plugCount');
      if (cnt) cnt.textContent = (r.loadedCount || 0) + ' / ' + items.length + ' 在跑';
      const em = $('morePlugS');
      if (em) em.textContent = (r.onCount || 0) + ' 个启用';
      if (!items.length) {
        box.innerHTML = '<div class="hint">plugins 目录里还没有插件</div>';
        return;
      }
      const card = p => {
        const cfg = p.config || [];
        // 没开的包不铺配置行，十个包才排得下；打开后再露出参数
        const rows = (cfg.length && p.on) ? (
          '<div class="plug-cfg">' + cfg.map(cf => {
            const v = p.cfg && p.cfg[cf.key] != null ? p.cfg[cf.key] : (cf.default != null ? cf.default : '');
            if (cf.type === 'bool') {
              return '<label class="plugline"><span>' + esc(cf.label || cf.key) + '</span>'
                + '<input type="checkbox" data-pcfg="' + p.id + '" data-key="' + cf.key + '"'
                + (v ? ' checked' : '') + '></label>';
            }
            const inputType = cf.type === 'password' || cf.secret ? 'password' : 'text';
            return '<label class="plugline"><span>' + esc(cf.label || cf.key) + '</span>'
              + '<input class="setin" type="' + inputType + '" data-pcfg="' + p.id + '" data-key="' + cf.key + '"'
              + ' value="' + esc(String(v == null ? '' : v)) + '" spellcheck="false" autocomplete="off"></label>'
              + (cf.hint ? '<div class="plug-hint">' + esc(cf.hint) + '</div>' : '');
          }).join('') + '</div>'
        ) : '';
        const state = p.loaded
          ? ('在跑' + (p.ports && p.ports.length ? '：监听 ' + p.ports.join('、') : '')
             + (p.tools && p.tools.length
                ? ' · ' + p.tools.length + ' 个工具 ' + p.tools.slice(0, 3).join(' ')
                  + (p.tools.length > 3 ? ' …' : '')
                : ''))
          : (p.on ? '勾了但没起来（看日志）' : '没开');
        return '<div class="task plug" data-pid="' + p.id + '">'
          + '<div class="plug-top"><b>' + esc(p.name) + '</b>'
          + '<em>' + esc(p.version || '') + '</em>'
          + '<label class="plugsw"><input type="checkbox" data-plug="' + p.id + '"'
          + (p.on ? ' checked' : '') + '></label></div>'
          + '<div class="plug-desc">' + esc(p.desc || '') + '</div>'
          + rows
          + '<div class="plug-state">' + esc(state) + '</div>'
          + (p.id === 'qq' ? '<div class="task-b plug-actions">'
              + '<button type="button" data-llbot="open">打开 LLBot / 登录 QQ</button>'
              + '<button type="button" data-llbot="status">检查登录状态</button>'
              + '</div>' : '')
          + '</div>';
      };

      // 按类分组：消息桥 / 电脑 / 工具，免得十个包摊成一长条
      const KIND = { im: '消息桥', system: '电脑', tool: '工具' };
      const order = ['im', 'system', 'tool'];
      const kinds = order.concat(items.map(p => p.kind || 'tool').filter(k => order.indexOf(k) < 0)
        .filter((k, i, arr) => arr.indexOf(k) === i));
      box.innerHTML = kinds.map(k => {
        const list = items.filter(p => (p.kind || 'tool') === k);
        if (!list.length) return '';
        return '<div class="plug-group">' + esc(KIND[k] || k)
          + ' <em>' + list.filter(x => x.on).length + ' / ' + list.length + '</em></div>'
          + list.map(card).join('');
      }).join('');
      plugMsg('改完配置立刻生效；插件文件改了要点「重扫插件目录」。');
    }).catch(e => {
      box.innerHTML = '<div class="hint">插件清单读取出错</div>';
      plugMsg('出错：' + String(e), true);
    });
  }
  function plugToggle(pid, on) {
    const a = api();
    if (!a || typeof a.plugin_toggle !== 'function') { plugMsg('这个版本不能开关插件', true); return; }
    Promise.resolve(a.plugin_toggle(pid, !!on)).then(r => {
      renderPlugins();
      const one = (r.items || []).filter(x => x.id === pid)[0];
      if (one && on && !one.loaded) plugMsg(one.name + ' 没起来，多半是端口被占或插件报错', true);
    }).catch(e => plugMsg('切换失败：' + String(e), true));
  }
  function plugCfg(pid, key, val) {
    const a = api();
    if (!a || typeof a.plugin_cfg !== 'function') return;
    const patch = {};
    patch[key] = val;
    Promise.resolve(a.plugin_cfg(pid, patch)).then(() => {
      const one = ((plugCache || {}).items || []).filter(x => x.id === pid)[0];
      plugMsg((one ? one.name : pid) + ' 的 ' + key + ' 存好了；端口/地址这类要关掉再打开才生效');
    }).catch(e => plugMsg('保存失败：' + String(e), true));
  }
  /* v238：LLBot 登录助手——启动（可选）、打开 WebUI、查登录态。
     扫码/风控必须由用户本人在 LLBot 里完成；已登录会直接复用。 */
  function llbotAction(kind) {
    const a = api();
    if (!a || typeof a.llbot_open !== 'function' || typeof a.llbot_login_status !== 'function') {
      plugMsg('这个版本没带 LLBot 登录助手', true);
      return;
    }
    plugMsg(kind === 'open' ? '正在打开 LLBot WebUI…' : '正在检查 QQ 登录状态…');
    const p = kind === 'open' ? a.llbot_open() : a.llbot_login_status();
    Promise.resolve(p).then(r => {
      plugMsg((r && r.msg) || '没拿到结果', !r || r.ok === false);
    }).catch(e => plugMsg('出错：' + String(e), true));
  }

  /* ---- 外部消息入口（v128，v131 起分两条路）----
     QQ / 微信插件把消息转进来：先记一条进聊天、同时塞进「信箱」。
       · p.reply !== false  —— 老路：直接跑一轮聊天，回完把话交回插件发出去
       · p.reply === false  —— 值守：不回话，攒着，等模型自己判断要不要叫醒人
     判断逻辑不在代码里写死，只给它 notify_user / inbox_read / inbox_ack 三个工具。 */
  let bridgePend = null;
  /* v200：msg_id 指纹 24 小时内去重，重复投递不再进聊天/信箱/提醒 */
  function qqSeenFp(p) {
    if (String(p.src || '') !== 'qq') return false;
    const fp = PURE.qqFingerprint ? PURE.qqFingerprint(p) : '';
    if (!fp) return false;
    DB.notify = DB.notify || {};
    DB.notify.qqSeen = DB.notify.qqSeen || {};
    const seen = DB.notify.qqSeen;
    const now = Date.now();
    if (seen[fp] && now - seen[fp] < 24 * 3600000) return true;
    seen[fp] = now;
    // v205 水位：推进到本条消息时间（OneBot time 为秒级），丢失时由 qqWatermark 退化为 24h
    try {
      const rawTs = Number(p.time || p.timestamp || p.at || 0);
      const msgAt = rawTs ? (rawTs < 1e12 ? rawTs * 1000 : rawTs) : now;
      DB.notify.qqScanAt = Math.max(Number(DB.notify.qqScanAt || 0), msgAt);
    } catch (e) { /* 时间戳异常不影响去重 */ }
    const keys = Object.keys(seen);
    if (keys.length > 200) keys.slice(0, keys.length - 200).forEach(k => { delete seen[k]; });
    saveDB();
    return false;
  }
  window.__bridgeIn = function (p) {
    if (!p) return 0;
    // v241：插件主动通知（如每日 AI 签到结果）——当作桌宠说的话，进聊天 + 气泡 + 系统通知
    if (p.kind === 'notice') {
      const text = stripToolXml(String(p.text || '')).trim();
      if (!text) return 0;
      pushMsg('pet', text);
      chatRender();
      const bubble = String(p.bubble || p.toast || text);
      showBubble(bubble, Number(p.ms) > 0 ? Number(p.ms) : Math.max(7000, Math.min(30000, 2200 + text.length * 55)));
      try { notify(String(p.title || '糯米'), String(p.toast || text).slice(0, 120)); } catch (e) { /* ignore */ }
      return 1;
    }
    if (p.kind === 'sticker' && p.sticker) {
      const s = p.sticker || {};
      const label = '[表情包' + (s.name ? '：' + s.name : '') + ']';
      pushMsg(p.role === 'user' ? 'user' : 'pet', label, { sticker: s });
      chatRender();
      if (p.role !== 'user') showBubble(label.replace(/^\[|\]$/g, ''), 4000);
      return 1;
    }
    if (!p.text) return 0;
    if (qqSeenFp(p)) return 0;
    const tag = p.src === 'qq' ? 'QQ' : (p.src === 'wx' ? '微信' : String(p.src || '插件'));
    // v214：优先用插件给的完整来源（群名/群号·名片，或私聊昵称/QQ号）
    const who = p.sourceLabel || (p.name || p.from || '');
    pushMsg('in', '[' + tag + '] ' + (who ? who + '：' : '') + p.text);
    chatRender();
    const item = inboxAdd(p);
    localArrive(p, item);
    if (p.reply === false) {
      bridgePend = null;
      qqTriage();
      return 1;
    }
    bridgePend = { src: p.src, to: p.to, reply: true };
    if (!chatSend(p.text, true)) { bridgePend = null; return 0; }
    return 1;
  };
  window.__plugPend = () => bridgePend;

  /* ---- 信箱（v131）----
     同一个人同一句话 5 分钟内只记一条（连发数累加），不然群里刷屏会把信箱撑满。 */
  function inboxAdd(p) {
    const text = String(p.text || '').trim();
    if (!text) return null;
    const now = Date.now();
    const list = DB.inbox || [];
    const dup = list.filter(m => m.src === p.src && m.text === text).slice(-1)[0];
    if (dup && now - dup.at < 5 * 60000) {
      dup.at = now; dup.unread = (dup.unread || 1) + 1; saveDB();
      return null;
    }
    const item = { id: 'ib' + now.toString(36) + Math.random().toString(36).slice(2, 4),
                   src: String(p.src || ''), name: String(p.name || p.from || '').slice(0, 40),
                   text: text.slice(0, 300), at: now, unread: 1, acked: false,
                   message_type: p.message_type || ((p.to && p.to.type) || ''),
                   mentionMe: !!p.mentionMe, atMe: !!p.atMe, tier: '',
                   sourceLabel: String(p.sourceLabel || '').slice(0, 160),
                   groupName: String(p.groupName || '').slice(0, 80),
                   groupId: String(p.groupId || ''), userId: String(p.userId || '') };
    DB.inbox = list.concat([item]).slice(-40);
    saveDB();
    return item;
  }
  window.__inboxState = function () {
    return { items: (DB.inbox || []).map(m => ({ id: m.id, src: m.src, name: m.name,
                                                 text: m.text, at: m.at, unread: m.unread || 1,
                                                 acked: !!m.acked,
                                                 sourceLabel: m.sourceLabel || '',
                                                 groupName: m.groupName || '',
                                                 groupId: m.groupId || '',
                                                 message_type: m.message_type || '' })) };
  };
  window.__inboxAdd = p => (inboxAdd(p || {}) ? 1 : 0);

  /* ---- v198：消息到达本地提醒（不经模型，无 Key 也生效）----
     普通消息：气泡 4 秒 + 托盘未读计数，不发 Windows 系统通知；系统通知走开关（默认关）。
     免打扰时段 / 安静档：不弹泡、不通知，只累加未读；解除后补一句汇总。 */
  function notifyCfg() {
    DB.notify = DB.notify || {};
    if (typeof DB.notify.sysNotify !== 'boolean') DB.notify.sysNotify = false;
    if (!Number(DB.notify.qqScanAt)) DB.notify.qqScanAt = 0;
    DB.notify.last = DB.notify.last || {};
    DB.notify.reminded = DB.notify.reminded || {};
    return DB.notify;
  }
  function quietBlocked() { return inQuietHours() || companionCfg().mode === 'quiet'; }
  function inboxUnread() {
    if (PURE.notifyUnread) return PURE.notifyUnread(DB.inbox || []);
    const acc = {};
    (DB.inbox || []).forEach(m => {
      if (m.acked) return;
      const k = String(m.src || '?');
      acc[k] = (acc[k] || 0) + (m.unread || 1);
    });
    return acc;
  }
  function srcTag(k) { return PURE.notifySrcTag ? PURE.notifySrcTag(k) : (k === 'qq' ? 'QQ' : (k === 'wx' ? '微信' : String(k || '插件'))); }
  function missedSummary() {
    const acc = inboxUnread();
    return PURE.notifyMissedSummary ? PURE.notifyMissedSummary(acc) :
      (Object.keys(acc).length ? '你不在的时候 ' + Object.keys(acc).map(k => srcTag(k) + ' ' + acc[k] + ' 条').join('、') : '');
  }
  function trayUnread(acc) {
    const a = api();
    if (a && typeof a.tray_unread === 'function') {
      try { Promise.resolve(a.tray_unread(acc || inboxUnread())).catch(() => {}); } catch (e) { /* ignore */ }
    }
  }
  function localArrive(p, item) {
    const src = String(p.src || '');
    const tag = srcTag(src);
    const name = String(p.name || p.from || '').slice(0, 20);
    const text = String(p.text || '').trim().slice(0, 20);
    const now = Date.now();
    const nc = notifyCfg();
    /* v200 分级：私聊 / 群@ / 紧急问句 才弹泡；群闲聊只累加未读，不打扰。 */
    const tri = PURE.qqTriage ? PURE.qqTriage({
      message_type: (p.to && p.to.type) || p.message_type,
      mentionMe: p.mentionMe, atMe: p.atMe, text: p.text
    }) : null;
    const ignore = !!(tri && tri.tier === 'ignore');
    if (item && item.id) {
      nc.reminded[item.id] = now;
      item.tier = tri ? tri.tier : '';
      saveDB();
    }

    trayUnread(inboxUnread());

    const blocked = quietBlocked();
    if (blocked) { nc.wasBlocked = true; return; }
    if (ignore) { nc.wasBlocked = false; return; }
    // 从免打扰/安静里解除：先补一句离开期间的汇总，只补一次
    if (nc.wasBlocked) {
      const s = missedSummary();
      if (s) showBubble(s, 4000);
      nc.wasBlocked = false;
    }
    // 同一来源 60 秒内合并；单人连刷只计数，不叠多条气泡
    const mg = PURE.notifyMerge ? PURE.notifyMerge(nc.last, src, now, 60000) :
      { merged: (now - Number(nc.last[src] || 0)) < 60000,
        n: ((now - Number(nc.last[src] || 0)) < 60000) ? (Number(nc.last[src + ':n'] || 1) + 1) : 1 };
    const n = mg.n;
    nc.last[src] = now; nc.last[src + ':n'] = n;
    const bubble = PURE.notifyBubble ? PURE.notifyBubble(tag, name, text, n) :
      (n > 1 ? tag + ' ' + n + ' 条新消息（最新：' + (name ? name + '：' + text : text) + '）'
             : tag + ' · ' + (name ? name + '：' + text : text));
    showBubble(bubble, 4000);
    // 系统通知受开关控制，默认关；普通消息不进 Windows 通知
    if (nc.sysNotify) { try { notify('糯米', name ? name + '：' + text : text); } catch (e) { /* ignore */ } }
  }
  window.__missedSummary = missedSummary;
  window.__notifyState = function () {
    const nc = notifyCfg();
    return { sysNotify: nc.sysNotify, unread: inboxUnread(), blocked: quietBlocked(),
             qqScanAt: Number(nc.qqScanAt || 0),
             qqWatermark: PURE.qqWatermark ? PURE.qqWatermark(nc.qqScanAt, Date.now()) : 0 };
  };
  window.__setSysNotify = function (on) {
    notifyCfg().sysNotify = !!on; saveDB();
    return { sysNotify: notifyCfg().sysNotify };
  };

  /* ---- F7-3 · IM 事实回写钩子 ----
     值守/插件侧把「稳定事实」经此写进记忆；同句 5 分钟去重 + 已有记忆关键词比对，
     写入统一走 Python learn_apply 事务（MEMORY_WRITE_LOCK），不叠确认卡、不进聊天流。 */
  function imMemDup(text) {
    const key = memKey(text).slice(0, 200);
    if (!key) return true;
    const now = Date.now();
    DB.imMem = DB.imMem || {};
    const last = Number(DB.imMem[key] || 0);
    if (last && now - last < 5 * 60000) return true;
    return memActiveItems().some(it => {
      const t = memKey(it.text || '');
      if (!t) return false;
      if (t === key) return true;
      for (let i = 0; i + 6 <= key.length; i++) {
        if (t.indexOf(key.slice(i, i + 6)) >= 0) return true;
      }
      return false;
    });
  }
  function imMemoryAdd(text, source) {
    text = String(text || '').trim();
    if (!text || imMemDup(text)) return Promise.resolve({ ok: false, reason: 'dup' });
    const a = api();
    const op = { kind: 'memory_add', text: text.slice(0, 200), source: source || 'im',
      op_id: 'im:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6) };
    const mark = () => {
      DB.imMem = DB.imMem || {};
      DB.imMem[memKey(text)] = Date.now();
      const ks = Object.keys(DB.imMem);
      if (ks.length > 200) ks.slice(0, ks.length - 200).forEach(k => { delete DB.imMem[k]; });
      saveDB();
    };
    if (a && typeof a.learn_apply === 'function') {
      return Promise.resolve(a.learn_apply(op)).then(r => {
        if (r && r.ok !== false) mark();
        return r || { ok: false };
      }).catch(() => ({ ok: false, reason: 'err' }));
    }
    const r = TOOL_IMPL.memory_add ? TOOL_IMPL.memory_add({ text: text.slice(0, 200) }) : { ok: false };
    if (r && r.ok !== false) mark();
    return Promise.resolve(r);
  }
  window.__imMemoryAdd = imMemoryAdd;

  /* 插件开着才去惊动模型；QQ 或微信任一加载即视为就绪（v198 修复：只开微信时旧逻辑永远不跑） */
  function qqWatchReady(cb) {
    const a = api();
    if (!a || typeof a.plugins_list !== 'function') { cb(false); return; }
    Promise.resolve(a.plugins_list()).then(r => {
      const items = ((r && r.items) || []);
      const ok = ['qq', 'wx'].some(pid => {
        const one = items.filter(x => x.id === pid)[0];
        return !!(one && one.loaded);
      });
      cb(!!ok);
    }).catch(() => cb(false));
  }

  const TRIAGE_GAP = 40 * 1000;      // 攒 40 秒没有新消息再判断，别一句话叫一次模型

  /* v214：值守判断发起后由系统自动标已读收尾，不再让模型调 inbox_ack、
     也不弹确认卡。免打扰时段保留未读，留给解除免打扰后的汇总。 */
  function autoAckInbox(rows) {
    if (quietBlocked()) return 0;
    let n = 0;
    (rows || []).forEach(m => {
      if (m && !m.acked) { m.acked = true; m.ackedAt = Date.now(); n++; }
    });
    if (n) {
      saveDB();
      try { trayUnread(inboxUnread()); } catch (e) { /* ignore */ }
    }
    return n;
  }
  const TRIAGE_POLICY = [
    '',
    '[守信箱] 没人跟你说话，这是你自己巡信箱的时间。下面是从 QQ 等外部账号进来、你还没回的消息。',
    '先判断有没有真正要立刻让主人知道的事：老师/辅导员改通知、约的时间快到了、有人明确在等他回话、',
    '涉及钱、截止日期、急事找人。只有这类才调 notify_user，说清是谁、什么事、要他做什么，level="urgent"。',
    'notify_user 的文案必须写明来源（QQ 群名/私聊对象、谁发的）；标注「本地已提醒」的消息不要再 notify_user。',
    '不紧急的（闲聊、群里的水、广告、别人之间的事）就别打扰他，也别自己用 px_qq_send 代回。',
    '不要调用 inbox_ack、inbox_read 这类已读/翻信箱工具，也不要要求主人点确认：消息由系统自动收尾，你只负责判断要不要提醒。',
    '最后写一句给自己看的处理记录，20 字以内，比如「3 条，1 条要紧」。'
  ].join('\n');

  function triageRun() {
    const a = api();
    if (!a || typeof a.agent_bg !== 'function' || !chatReady()) return 0;
    const items = (DB.inbox || []).filter(m => !m.acked);
    if (!items.length) return 0;
    const fresh = items.filter(m => !m.tried || Date.now() - m.tried > 6 * 3600000);
    if (!fresh.length) { autoAckInbox(items); return 0; }  // 都判断过：自动收尾，别再挂未读
    if (chatBusy) {                                    // 前台正聊着：等会儿
      if (triageTimer) clearTimeout(triageTimer);
      triageTimer = setTimeout(() => { triageTimer = null; triageRun(); }, 90 * 1000);
      return 0;
    }
    fresh.forEach(m => { m.tried = Date.now(); });
    saveDB();
    const nc = notifyCfg();
    const tierTag = m => {
      const t = PURE.qqTriage ? PURE.qqTriage({
        message_type: (m.to && m.to.type) || m.message_type,
        mentionMe: m.mentionMe, atMe: m.atMe, text: m.text
      }) : null;
      m.tier = t ? t.tier : 'ignore';
      return m.tier === 'reply' ? '要回' : m.tier === 'group-mention' ? '群@' : '不用管';
    };
    const lines = fresh.slice(-8).map((m, i) => {
      const locally = nc.reminded[m.id] && (Date.now() - nc.reminded[m.id] < 60000);
      return (i + 1) + '. [' + String(m.src || '').toUpperCase() + '] [' + tierTag(m) + '] ' + (m.sourceLabel || m.name || '?') + '：' + m.text
        + (m.unread > 1 ? '（连发 ' + m.unread + ' 条）' : '') + (m.at ? '（' + new Date(m.at).toTimeString().slice(0, 5) + '）' : '')
        + (locally ? '（本地已提醒，别再 notify_user）' : '')
        + '  id=' + m.id;
    }).join('\n');
    const memSection = memoryPromptSection('QQ 值守 群消息 好友消息 摘要 ' + lines.slice(0, 1200), { fallback: true });
    const sys = personaBundleText('守信箱')
      + memSection
      + '\n\n[能力] 你只有一个主动工具 notify_user（弹泡+通知）。不要调用 inbox_read/inbox_ack，'
      + '消息由系统自动收尾，也不要在回复里要求主人点确认。'
      + TRIAGE_POLICY + '\n\n信箱现在有 ' + fresh.length + ' 条：\n' + lines;
    try {
      a.agent_bg([{ role: 'system', content: sys }], chatCfg(),
                 { title: 'QQ 值守', quiet: true, triage: true,
                   tools: ['notify_user'], discover: false });
    } catch (e) { return 0; }
    // 已把本批交给模型判断：自动标已读并清托盘未读（免打扰时保留，等解除汇总）
    autoAckInbox(items);
    return 1;
  }
  let triageTimer = null;
  /* 来消息就去抖一次；定时值守规则也会调它（空信箱直接返回，不发请求） */
  function qqTriage() {
    if (triageTimer) return 0;
    if (!(DB.inbox || []).some(m => !m.acked)) return 0;
    triageTimer = setTimeout(() => {
      triageTimer = null;
      qqWatchReady(ok => { if (ok) triageRun(); });
    }, TRIAGE_GAP);
    return 1;
  }
  window.__triageNow = function () {
    if (triageTimer) { clearTimeout(triageTimer); triageTimer = null; }
    return triageRun();
  };
  window.triageRun = triageRun;

  /* ---- QQ 空间巡检（v131）----
     每隔几小时自己去翻一下空间，有值得说的才喊人。翻哪些、说什么，全交给模型。 */
  const ZONE_POLICY = [
    '',
    '[巡空间] 没人跟你说话，你自己去看看 QQ 空间最近的动静：好友动态用 qq_qzone_friends，主人自己或指定人的空间用 qq_qzone（可选 uin、pos 翻页）。',
    '挑 1–2 条值得知道的：熟人近况、有人提到他、重要的事，用 notify_user 汇报，level="info"，口气像随口提一句。',
    '没什么值得说就什么都别发，别硬编、别把每条都念一遍；如果最近已经分享过好友动态（比如今天的「每日好友动态」），就别重复，只写自用记录。',
    '最后写一句给自己看的记录，20 字以内。'
  ].join('\n');
  function qqZonePatrol() {
    qqWatchReady(ok => {
      if (!ok) return;
      const a = api();
      if (!a || typeof a.agent_bg !== 'function' || !chatReady() || chatBusy) return;
      const memSection = memoryPromptSection('QQ 空间 好友动态 熟人近况', { fallback: true });
      const sys = personaBundleText('巡空间')
        + memSection
        + '\n\n[能力] 你有工具权限：qq_qzone_friends 能看好友最近的空间动态，qq_qzone 能读指定人或自己空间的说说；notify_user 能喊他。'
        + ZONE_POLICY;
      try { a.agent_bg([{ role: 'system', content: sys }], chatCfg(),
                       { title: '空间巡检', quiet: true, zone: true,
                         tools: ['px_qq_qzone_friends', 'px_qq_qzone', 'notify_user'],
                         discover: true }); } catch (e) { /* ignore */ }
    });
    return 1;
  }
  window.__qqPatrolNow = function () { return qqZonePatrol(); };

  /* ---- 任务与审批面板（v123） ---- */
  function renderTasks() {
    const box = $('taskList');
    if (!box) return;
    const list = schedList();
    const cnt = $('taskCount');
    if (cnt) cnt.textContent = list.filter(r => r.enabled).length + ' 条在用';
    const em = $('moreTaskS');
    if (em) em.textContent = list.filter(r => r.enabled).length + ' 条';
    const qn = catchList().filter(x => Date.now() - (x.at || 0) < CATCH_TTL);
    box.innerHTML = (qn.length
      ? '<div class="hint">还有 ' + qn.length + ' 条没跑成，排着队，网一通就按顺序补上</div>'
        + qn.map(q => '<div class="task"><div class="task-h"><b>' + esc(q.title || q.rule) + '</b>'
          + '<em>补了 ' + (q.tries || 0) + ' 次</em></div>'
          + '<div class="task-m">' + esc(String(q.why || '没跑成').slice(0, 46)) + '</div>'
          + '<div class="task-b"><button data-crun="' + esc(q.k) + '">现在就补</button></div></div>').join('')
      : '')
      + (list.length ? list.map(r =>
      '<div class="task' + (r.enabled ? '' : ' off') + '">'
      + '<div class="task-h"><b>' + esc(r.title) + '</b><em>' + esc(schedWhen(r)) + '</em></div>'
      + '<div class="task-m">' + esc(r.action === 'local'
        ? ('本地检查：' + (SCHED_OP_LABEL[r.op] || r.op || ''))
        : ('到点自己做：' + String(r.prompt || '').slice(0, 40))) + '</div>'
      + (r.lastErr ? '<div class="task-e">上次没跑成：' + esc(r.lastErr)
        + (r.failCount ? '（已经失败 ' + r.failCount + ' 次）' : '') + '</div>' : '')
      + '<div class="task-b">'
      + '<button data-stog="' + esc(r.id) + '">' + (r.enabled ? '停用' : '启用') + '</button>'
      + '<button data-srun="' + esc(r.id) + '">跑一次</button>'
      + '<button data-sdel="' + esc(r.id) + '" class="ghostb">删掉</button>'
      + '</div></div>').join('')
      : '<div class="mind-empty">还没有定时任务。跟它说「每天晚上九点提醒我复盘」就行。</div>');

    const ap = $('apList');
    if (!ap) return;
    const a = api();
    if (!a || typeof a.pending_list !== 'function') { ap.innerHTML = ''; return; }
    Promise.resolve(a.pending_list()).then(r => {
      const items = (r && r.items) || [];
      ap.innerHTML = items.length ? items.map(x =>
        '<div class="task"><div class="task-h"><b>' + esc(x.desc || x.name || '') + '</b></div>'
        + '<div class="task-b">'
        + '<button data-ap="' + esc(x.token) + '" class="ap-yes">允许</button>'
        + '<button data-ap="' + esc(x.token) + '" class="ap-no ghostb">不了</button>'
        + '</div></div>').join('')
        : '<div class="mind-empty">没有等你点头的事。</div>';
    }).catch(() => {});
  }
  window.__tasksState = function () {
    return { rules: schedList().map(r => ({ id: r.id, title: r.title, enabled: !!r.enabled })),
             panel: !!$('taskList') };
  };
  window.__tasksRender = function () { renderTasks(); return 1; };

  /* v142：聊天原文可查、可导出。窗口里仍只渲染最近 60 条，旧的在 chatOld 里按需翻。 */
  function chatAll() {
    const reset = DB.chatResetAt || '';
    return keepAfterReset((DB.chatOld || []).concat(getChat()), reset).filter(m => m && m.text);
  }
  function chatRoleLabel(m) {
    return m.role === 'user' ? '我' : (m.role === 'err' ? '系统' : '糯米');
  }
  function chatHistRows(q) {
    const key = String(q || '').trim().toLowerCase();
    const all = chatAll();
    if (!key) return all.slice(-24).reverse();
    return all.filter(m => String(m.text || '').toLowerCase().indexOf(key) >= 0).slice(-40).reverse();
  }
  /* ---- v145：面板改成向库按页要数据 ----
     原来面板一次把 chatOld + chat 全并起来（上限 5000）再截 24 条，聊得久了就得整份读。
     现在只读一页（24 条），点「更早」或滚到底再取下一页；搜索走库的全文检索。
     库没起来（网页版/接口缺失）就退回本地合并的老路，界面不空。 */
  const HIST_PAGE = 24;
  let histRows = [], histMore = false, histCursor = '', histKey = '', histSeq = 0;

  function histRowHtml(m) {
    const at = String(m.at || '').replace('T', ' ').slice(5, 16);
    const t = String(m.text || '').replace(/\s+/g, ' ').trim().slice(0, 90);
    return '<div class="hist-row"><em>' + at + ' · ' + chatRoleLabel(m) + '</em><span>' + esc(t) + '</span></div>';
  }
  function paintChatHist(box, rows, total, more) {
    const n = $('chatHistN'), mb = $('chatHistMore');
    if (n) n.textContent = total ? '共 ' + total + ' 条' : '还没有记录';
    if (mb) { mb.hidden = !more; mb.textContent = more ? '更早' : '到头了'; }
    if (!rows.length) {
      box.innerHTML = '<div class="hint" style="font-size:10px">' +
        (histKey ? '没找到。换个词试试，或者直接导出来看。' : '还没有记录') + '</div>';
      return;
    }
    box.innerHTML = rows.map(histRowHtml).join('');
  }
  function renderChatHist() {
    const box = $('chatHistList'), q = $('chatHistQ');
    if (!box) return false;
    const key = q ? String(q.value || '').trim() : '';
    const seq = ++histSeq;
    histKey = key;
    histMore = false;
    if (!chatStoreOn) {
      histRows = chatHistRows(key);
      paintChatHist(box, histRows, chatAll().length, false);
      return true;
    }
    if (key) {
      chatStoreSearch(key, 40).then(hit => {
        if (seq !== histSeq) return;
        histRows = (hit || []).slice().reverse();      // 新的在上，跟原来的排法一致
        paintChatHist(box, histRows, chatStoreN, false);
      });
      return true;
    }
    histRows = []; histCursor = '';
    chatStorePage(HIST_PAGE, '').then(r => {
      if (seq !== histSeq || !r) return;
      histRows = r.rows.slice().reverse();
      histMore = !!r.hasMore;
      histCursor = r.oldest || '';
      paintChatHist(box, histRows, chatStoreN, histMore);
    });
    return true;
  }
  function histLoadMore() {
    if (!chatStoreOn || !histMore || !histCursor) return Promise.resolve(false);
    const seq = histSeq;
    return chatStorePage(HIST_PAGE, histCursor).then(r => {
      if (!r || seq !== histSeq) return false;
      histRows = histRows.concat(r.rows.slice().reverse());
      histMore = !!r.hasMore;
      histCursor = r.oldest || histCursor;
      paintChatHist($('chatHistList'), histRows, chatStoreN, histMore);
      return true;
    }).catch(() => false);
  }
  /* 全库一次读完：只在导出时用，平时绝不整份读 */
  function chatStoreAll() {
    const a = chatNative();
    if (!a || typeof a.chat_page !== 'function') return Promise.resolve(null);
    const out = [];
    const step = before => chatStorePage(500, before).then(r => {
      if (!r || !r.rows) return out.length ? out : null;
      out.unshift.apply(out, r.rows);
      if (!r.hasMore || !r.oldest || out.length >= 40000) return out;
      return step(r.oldest);
    });
    return Promise.resolve(step('')).catch(() => (out.length ? out : null));
  }
  function chatMdFrom(all) {
    const list = (all || []).slice().sort((a, b) => String(a.at || '') < String(b.at || '') ? -1 : 1);
    const now = new Date();
    const stamp = now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate());
    const lines = ['---', 'title: 糯米聊天记录', 'date: ' + stamp, 'tags: [糯米, 聊天记录]', '---', '',
      '# 糯米 · 聊天记录', '', '导出时间：' + stamp, ''];
    let day = '';
    list.forEach(m => {
      const at = String(m.at || '');
      const d = at.slice(0, 10);
      if (d && d !== day) { day = d; lines.push('', '## ' + d, ''); }
      const hm = at.slice(11, 16);
      lines.push('**' + chatRoleLabel(m) + '**' + (hm ? ' `' + hm + '`' : ''), '', String(m.text || '').trim(), '');
      if (m.think) lines.push('<details><summary>想过一会儿</summary>', '', String(m.think).trim(), '', '</details>', '');
    });
    return lines.join('\n').replace(/\n{3,}/g, '\n\n');
  }
  function chatHistoryMarkdown() {
    return chatMdFrom(chatAll());
  }
  function saveTextFile(name, text, mime) {
    try {
      const blob = new Blob([text], { type: (mime || 'text/markdown') + ';charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => { try { URL.revokeObjectURL(url); } catch (e) { /* ignore */ } }, 4000);
      return true;
    } catch (e) { return false; }
  }
  function exportChatHistory() {
    const stamp = todayKey();
    /* 导出给全库：屏幕上只摆了一页，导出的不该只有一页 */
    const go = all => {
      const ok = saveTextFile('糯米-聊天记录-' + stamp + '.md', chatMdFrom(all || chatAll()), 'text/markdown');
      showBubble(ok ? '导出好了，放到 Obsidian 库里就能看' : '导出没成功，稍后再试', 2400);
      return ok;
    };
    if (!chatStoreOn) return go(null);
    chatStoreAll().then(all => go(all || chatAll()));
    return true;
  }
  window.__chatHist = function (q) { return chatHistRows(q).map(m => ({ role: m.role, at: m.at, text: m.text })); };
  window.__chatHistRender = renderChatHist;
  window.__chatHistMd = chatHistoryMarkdown;
  window.__chatHistExport = exportChatHistory;
  window.__clearChat = clearChat;            // v143：验收要能清空，看看两窗合并会不会把旧话捞回来
  window.__mergeChatHist = mergeChatHist;
  window.__chatStore = {                     // v144：库的调试口（追加 / 翻页 / 搜索 / 清空）
    boot: chatStoreBoot, push: chatStorePush, reset: chatStoreReset,
    hide: chatStoreHide, hideAfter: chatStoreHideAfter,
    editBranch: chatStoreEditBranch, unhide: chatStoreUnhide,
    search: chatStoreSearch, page: chatStorePage,
    state: () => ({ on: chatStoreOn, n: chatStoreN })
  };
  window.__chatHistMore = histLoadMore;      // v145：面板翻下一屏
  window.__chatStoreAll = chatStoreAll;      // v145：导出用的全库读法
  window.__bgBoot = bgBoot;                  // v147：后台任务台账
  window.__bgRuns = function (n) {
    const a = api();
    if (!a || typeof a.bg_runs !== 'function') return Promise.resolve(null);
    return Promise.resolve(a.bg_runs(n || 12)).then(r => (r && r.rows) || []).catch(() => null);
  };
  window.__bgRun = function (rid) {
    const a = api();
    if (!a || typeof a.bg_run !== 'function') return Promise.resolve(null);
    return Promise.resolve(a.bg_run(rid)).then(r => (r && r.run) || null).catch(() => null);
  };

  /* 清空聊天记录（两步确认，防手滑） */

  let clearArmAt = 0;
  function clearChat() {
    const n = getChat().length + (DB.chatOld || []).length;
    DB.chat = [];
    DB.chatOld = [];
    DB.chatCut = [];
    DB.chatResetAt = new Date().toISOString();   // v143：两边合并时不再把清掉的话捞回来
    saveDB();
    chatStoreReset(DB.chatResetAt);              // v144：库里也切一刀，不然搜旧话还能翻出来
    chatRender();
    renderChatHist();
    showBubble(n ? '清空了 ' + n + ' 条对话' : '本来就是空的', 1800);
  }

  /* ---- 流式渲染：原生侧边读 SSE 边调下面三个回调 ----
     v197：旧 DOM 回退已删除，流式进度只走 Vue 聊天视图（__chatView.setProgress）。 */
  let streamText = '', streamCtx = null;

  function streamBegin() {
    streamText = '';
    const v = chatVue();
    if (v) v.setProgress('typing', '');
  }

  function streamClear() {
    streamText = '';
    const v = chatVue();
    if (v) v.setProgress('');
  }

  window.__chatChunk = function (t, reqId) {
    if (reqId && (!streamCtx || String(reqId) !== String(streamCtx.req))) return;
    streamText += String(t || '');
    /* v245：桌宠的消息像真实聊天一样，等整条生成完再一次性出现；
       chunk 只在这里攒全文（派发时已显示 typing），不把半截字挂进气泡。 */
  };

  window.__chatDone = function (full, think, secs, reqId) {
    if (reqId && (!streamCtx || String(reqId) !== String(streamCtx.req))) return;
    const c = streamCtx;
    streamCtx = null;
    streamClear();
    if (!c) return;
    const rawText = String(full || streamText || '');
    if (c.mode === 'stream' && typeof c.shouldEscalate === 'function'
        && c.shouldEscalate(rawText) && typeof c.escalate === 'function') {
      // 不落这条“我发不了”的流式回复，直接转 Agent 带工具重试；忙碌态由 agent 接管。
      chatRender();
      c.escalate(rawText);
      return;
    }
    const text = stripToolXml(rawText).trim();
    if (!text) { c.done(); return; }
    pushMsg('pet', text, think ? { think: think, secs: secs } : null);
    c.finish(text);
    chatRender();
    c.done();
  };

  window.__chatErr = function (msg, reqId) {
    if (reqId && (!streamCtx || String(reqId) !== String(streamCtx.req))) return;
    const c = streamCtx;
    streamCtx = null;
    streamClear();
    if (!c) return;
    pushMsg('err', '没连上：' + friendlyNetError(msg || '未知错误'));
    setExp('哭', 3200);
    chatRender();
    c.done();
  };

  /* 停止：原生那边可能还在读流，但这一句不再往界面里写；
     把 streamCtx 摘掉，随后到达的 __chatDone/__chatErr 会因为拿不到上下文直接返回。 */
  function chatAbort() {
    if (!chatBusy) return false;
    const c = streamCtx;
    const reqId = c && c.req;
    const mode = c && c.mode;
    streamCtx = null;
    streamClear();
    const a = api();
    try {
      if (mode === 'agent' && a && typeof a.agent_cancel === 'function') a.agent_cancel(reqId);
      else if (a && typeof a.chat_cancel === 'function') a.chat_cancel(reqId);
    } catch (e) { /* ignore */ }
    if (c && typeof c.done === 'function') c.done();
    else {
      chatBusy = false;
      chatUiBusy(false, false);
    }
    const l = $('chatLog');
    const t = l && l.querySelector('.typing');
    if (t) t.remove();
    pushMsg('act', '这一句先停在这儿，没说完的下次接着说');
    chatRender();
    return true;
  }

  /* 返回 true = 已经受理（调用方可以清空输入框）；false = 没受理，别清 */
  /* ===== v161：本地确定动作 =====
     查今天 / 下一节 / 待办 / 周复盘 / 安排今晚 / 一起专注，不依赖模型；
     写入仍然只出确认卡，点了才走 learn_apply。 */
  const LOCAL_CARDS = {};
  const LOCAL_KINDS = { today: 1, next: 1, todos: 1, week: 1, plan: 1, focus: 1 };
  function localSnap() {
    const a = api();
    if (a && typeof a.learn_snapshot === 'function') {
      return Promise.resolve(a.learn_snapshot()).catch(() => null);
    }
    try { return Promise.resolve(learnSnapshot()); } catch (e) { return Promise.resolve(null); }
  }
  function localWhen(t) {
    const w = String(t.when || '').trim();
    if (w) return w;
    if (t.at) return String(t.at).slice(5, 16).replace('T', ' ');
    if (t.date) return String(t.date).slice(5);
    return '';
  }
  function localTaskLine(t) {
    const w = localWhen(t);
    return String(t.text || '') + (w ? '（' + w + '）' : '');
  }
  function localCard(desc, op, runInfo) {
    const token = 'lp' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    const a = api();
    if (a && typeof a.action_propose === 'function') {
      const payload = { kind: String(op && op.kind || ''), args: op || {}, desc: desc, emit: 0 };
      if (runInfo) {
        if (runInfo.run_id) payload.run_id = runInfo.run_id;
        if (runInfo.step !== undefined) payload.step = runInfo.step;
        if (runInfo.guard) payload.guard = runInfo.guard;
      }
      return Promise.resolve(a.action_propose(payload, WIN_TAG)).then(r => {
        if (!r || !r.ok) {
          pushMsg('err', (r && (r.err || r.summary)) || '这个动作没排上');
          chatRender();
          return r;
        }
        LOCAL_CARDS[token] = op;
        pushMsg('approve', JSON.stringify({ token: token, action_id: r.action_id || r.token,
                                            run_id: r.run_id || '', step: r.step || 0,
                                            desc: desc, local: 1 }));
        chatRender();
        return r;
      }).catch(() => null);
    }
    LOCAL_CARDS[token] = op;
    pushMsg('approve', JSON.stringify({ token: token, desc: desc, local: 1 }));
  }
  /* ===== v163：今晚计划卡 =====
     一张卡从草案、编辑、确认走到结果；状态存在 DB.planCards，按消息 id 关联。 */
  function planData() {
    const a = api();
    const ask = (a && typeof a.plan_draft === 'function')
      ? Promise.resolve(a.plan_draft({})).catch(() => null)
      : Promise.resolve(window.__planDraft ? window.__planDraft({}) : null);
    return ask;
  }
  function planStore() { DB.planCards = DB.planCards || {}; return DB.planCards; }
  function planSave(id, patch) {
    const s = planStore(), c = planGet(id);
    if (!c) return null;
    s[id] = c;
    Object.assign(c, patch || {});
    let hit = null;
    (DB.chat || []).forEach(m => {
      if (!m || m.role !== 'plan') return;
      try { if (JSON.parse(m.text).id === id) hit = m; } catch (e) { /* 旧格式只存 id */ }
    });
    if (hit) { hit.text = JSON.stringify(c); hit.at = new Date().toISOString(); }
    saveDB();
    chatRender();
    return c;
  }
  function planShow(card) {
    planStore()[card.id] = card;
    pushMsg('plan', JSON.stringify(card), { id: 'pm' + card.id });
    saveDB();
    chatRender();
    const lg = $('chatLog');
    if (lg) {
      const top = () => {
        const el = lg.querySelector('.msg.plan[data-pl-id="' + card.id + '"]');
        if (!el) return;
        lg.scrollTop += el.getBoundingClientRect().top - lg.getBoundingClientRect().top - 6;
      };
      top();
      setTimeout(top, 100);
      setTimeout(top, 320);
    }
  }
  function planGet(id) {
    const s = planStore();
    if (s[id]) return s[id];
    let card = null;
    (DB.chat || []).forEach(m => {
      if (!m || m.role !== 'plan') return;
      try { const c = JSON.parse(m.text); if (c.id === id) card = c; } catch (e) { /* 旧格式 */ }
    });
    if (card) s[id] = card;
    return card;
  }
  function planReadRows(id) {
    const log = $('chatLog');
    if (!log) return null;
    const box = log.querySelector('.pl-card[data-pl-id="' + id + '"], .msg.plan[data-pl-id="' + id + '"]');
    if (!box) return null;
    return [...box.querySelectorAll('.pl-row.pl-edit')].map(r => ({
      start: (r.querySelector('.pl-t') || {}).value || '',
      end: (r.querySelectorAll('.pl-t')[1] || {}).value || '',
      text: (r.querySelector('.pl-name') || {}).value || ''
    }));
  }
  function planToMin(s) {
    const p = String(s || '').split(':');
    if (p.length < 2) return -1;
    const h = parseInt(p[0], 10), m = parseInt(p[1], 10);
    return (isNaN(h) || isNaN(m)) ? -1 : h * 60 + m;
  }
  function planValidate(card, rows, snap) {
    if (!rows.length) return '至少留一项，或者点取消。';
    const ds = String((card && card.date) || todayKey());
    if (!/^\d{4}-\d{2}-\d{2}$/.test(ds)) return '计划的日期不对，重新生成一次。';
    const dt = new Date(ds + 'T00:00:00');
    if (isNaN(dt.getTime()) || ymd(dt) !== ds) return '计划的日期无效，重新生成一次。';
    const now = new Date();
    const nowMin = now.getHours() * 60 + now.getMinutes();
    const today = todayKey();
    if (ds < today) return '计划的日期已经过去了，重新生成一次。';
    const isToday = ds === today;
    const todoList = (snap && snap.todos)
      || (typeof learnSnapshot === 'function' ? (learnSnapshot().todos || []) : []);
    const list = [];
    for (let i = 0; i < rows.length; i++) {
      const b = rows[i], a = planToMin(b.start), z = planToMin(b.end);
      if (a < 0 || z < 0) return '第 ' + (i + 1) + ' 项的时间没填完整。';
      if (z > 1440) return '第 ' + (i + 1) + ' 项跨过了午夜，拆成两天再排。';
      if (z <= a) return '第 ' + (i + 1) + ' 项的结束时间要晚于开始；跨午夜请拆成两天。';
      if (!String(b.text || '').trim()) return '第 ' + (i + 1) + ' 项还没写做什么。';
      if (b.todo_id && !todoList.some(t => t && t.id === b.todo_id)) {
        return '第 ' + (i + 1) + ' 项对应的待办已经不在了，重新生成一次再写。';
      }
      if (isToday && a < nowMin) {
        return '第 ' + (i + 1) + ' 项 ' + b.start + ' 已经过去了，改成 ' + pad(now.getHours()) + ':' + pad(now.getMinutes()) + ' 之后的时间。';
      }
      list.push({ a: a, z: z, b: b, i: i });
    }
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        if (list[i].a < list[j].z && list[j].a < list[i].z) return '第 ' + (i + 1) + ' 项和第 ' + (j + 1) + ' 项时间重叠了。';
      }
    }
    const courses = isToday
      ? ((snap && snap.coursesToday)
        || (typeof learnSnapshot === 'function' ? (learnSnapshot().coursesToday || []) : []))
      : (typeof coursesOnDate === 'function' ? coursesOnDate(ds) : []);
    for (const x of list) {
      for (const c of courses) {
        const ca = planToMin(c.start), cz = planToMin(c.end || '');
        if (ca < 0 || cz <= ca) continue;
        if (x.a < cz && ca < x.z) return '「' + x.b.text + '」和 ' + c.name + ' ' + c.start + '–' + (c.end || '') + ' 冲突了。';
      }
    }
    return '';
  }
  function planEndBy(start, mins) {
    const a = planToMin(start);
    if (a < 0) return '';
    const z = a + (Number(mins) || 45);
    return pad(Math.floor(z / 60)) + ':' + pad(z % 60);
  }
  function planApply(id) {
    const card = planGet(id);
    if (!card || card.busy || card.status === 'applied' || card.status === 'partial') return Promise.resolve(false);
    if (!(card.blocks || []).length) {
      planSave(id, { status: 'empty', editing: false, err: '', emptyText: '没有可写入的时段，先重新生成或调整。' });
      return Promise.resolve(false);
    }
    let rows = card.blocks || [];
    if (card.editing) {
      rows = planReadRows(id) || rows;
    }
    rows = rows.map((b, i) => Object.assign({}, (card.blocks || [])[i] || {}, {
      start: b.start, end: b.end, text: String(b.text || '').trim()
    }));
    const bad = planValidate(card, rows, cwSnap || {});
    if (bad) {
      planSave(id, { blocks: rows, err: bad, status: 'error', editing: true });
      return Promise.resolve(false);
    }
    planSave(id, { blocks: rows, editing: false, status: 'draft', err: '' });
    const a = api();
    if (!a || (typeof a.action_execute !== 'function' && typeof a.learn_apply !== 'function')) {
      planSave(id, { status: 'error', err: '这个窗口现在写不进去，回桌宠面板再试一次。' });
      return Promise.resolve(false);
    }
    card.busy = true; card.err = ''; saveDB(); chatRender();
    const payload = {
      op_id: 'local:plan:' + id, kind: 'plan_apply', date: card.date || '',
      blocks: rows.map(b => ({
        start: b.start, end: b.end, text: b.text,
        todo_id: b.todo_id || '', mistake_ids: b.mistake_ids || null
      }))
    };
    const call = typeof a.action_execute === 'function' ? a.action_execute(payload) : a.learn_apply(payload);
    return Promise.resolve(call).then(raw => {
      const r = (raw && raw.result && typeof raw.result === 'object') ? raw.result : raw;
      card.busy = false;
      if (!r || !r.ok) {
        const msg = (r && (r.err || r.reason)) || (raw && (raw.err || raw.summary)) || '没写进去，稍后再试。';
        planSave(id, { status: 'error', err: msg });
        return false;
      }
      const data = r.data || {};
      const skipped = data.skipped || [];
      const applied = (data.applied || []).length || rows.length;
      planSave(id, {
        status: skipped.length ? 'partial' : 'applied',
        summary: (r.summary || ('已写入 ' + applied + ' 项')) + '。',
        applied: applied, skipped: skipped
      });
      if (typeof cwSnapRefresh === 'function') cwSnapRefresh();
      return true;
    }).catch(e => {
      card.busy = false;
      planSave(id, { status: 'error', err: '写入失败：' + ((e && e.message) || e) });
      return false;
    });
  }
  function planRegen(id) {
    const card = planGet(id);
    if (!card || card.busy) return Promise.resolve(false);
    card.busy = true; saveDB(); chatRender();
    return planData().then(d => {
      card.busy = false;
      if (!d) { planSave(id, { status: 'error', err: '现在读不到课表和待办，稍后再试。', emptyText: '' }); return false; }
      if (d.ok === false) { planSave(id, { status: 'error', err: d.reason || d.err || '今晚排不出来', editing: false, emptyText: '' }); return false; }
      const blocks = d.blocks || [];
      planSave(id, {
        blocks: blocks, conflicts: d.conflicts || [], date: d.date || card.date,
        status: blocks.length ? 'draft' : 'empty', editing: false, err: '',
        emptyText: d.reason || '今晚没有要补的事，留点空也好。'
      });
      return true;
    }).catch(e => {
      card.busy = false;
      planSave(id, { status: 'error', err: '生成失败：' + ((e && e.message) || e) });
      return false;
    });
  }
  function localPlanReply(s) {
    return planData().then(d => {
      const date = (d && d.date) || (s && s.now && s.now.date) || todayKey();
      const id = 'pl' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
      const card = {
        id: id, date: date, blocks: [], conflicts: [], status: 'draft', editing: false,
        window: (d && d.window) || null, applied: 0, skipped: []
      };
      if (!d) {
        card.status = 'error'; card.err = '现在读不到课表和待办，稍后再试。'; card.emptyText = '';
      } else if (d.ok === false) {
        card.status = 'error'; card.err = d.reason || d.err || '今晚排不出来'; card.emptyText = '';
      } else {
        card.blocks = d.blocks || [];
        card.conflicts = d.conflicts || [];
        card.status = card.blocks.length ? 'draft' : 'empty';
        card.emptyText = d.reason || '今晚没有要补的事，留点空也好。';
      }
      planShow(card);
    });
  }
  function localFocusReply(s, raw) {
    const open = (s.todos || []).filter(t => !t.done);
    const m = String(raw).match(/(\d{1,2})\s*分钟/);
    const minutes = m ? Math.max(1, Math.min(120, +m[1])) : 25;
    let hit = null;
    if (window.__localFocusId) hit = open.filter(t => t.id === window.__localFocusId)[0] || null;
    if (!hit) {
      const q = String(raw).replace(/^.*?(写|做|学)/, '').replace(/(吧|呢|啊|，.*|,.*)/g, '').trim();
      if (q) {
        const part = open.filter(t => String(t.text || '').indexOf(q) >= 0);
        if (part.length === 1) hit = part[0];
        if (part.length > 1) {
          pushMsg('pet', '有两条都像「' + q + '」：' + part.map(t => t.text + '（' + (t.date || '无日期') + ' · ' + t.id + '）').join('、') + '。你要哪一条？');
          return;
        }
      }
    }
    if (!hit && open.length === 1) hit = open[0];
    if (!hit) { pushMsg('pet', '还没对上要一起做的那条待办，说个名字，或者先在待办里点「开始」。'); return; }
    window.__localFocusId = hit.id;
    pushMsg('pet', '先做「' + hit.text + '」，' + minutes + ' 分钟。要现在开始吗？');
    localCard('开始一轮专注：' + hit.text + ' · ' + minutes + ' 分钟',
      { kind: 'focus_start', id: hit.id, minutes: minutes });
  }
  function localRescheduleFind(s, raw) {
    const open = (s.todos || []).filter(t => !t.done);
    const txt = String(raw || '');
    const wm = txt.match(/(?:放|改|移|推|挪)到(今天|明天|后天|大后天|下周[一二三四五六日天]|周[一二三四五六日天])/);
    const target = wm ? wm[1] : '明天';
    let hit = window.__localFocusId ? (open.filter(t => t.id === window.__localFocusId)[0] || null) : null;
    if (!hit) {
      const m = txt.match(/把(.{1,28}?)(?:放|改|移|推|挪)到/);
      let q = m ? m[1] : '';
      q = q.replace(/^(今天|明天|后天|大后天|下周[一二三四五六日天]|周[一二三四五六日天])的?/, '')
        .replace(/的?待办$/, '')
        .replace(/^(刚才那(个|项)|它)/, '').trim();
      const part = q ? open.filter(t => String(t.text || '').indexOf(q) >= 0) : [];
      if (part.length === 1) hit = part[0];
      if (part.length > 1) {
        return { err: '有两条都像「' + q + '」：' + part.map(t => t.text + '（' + (t.date || '无日期') + ' · ' + t.id + '）').join('、') + '。你要改哪一条？' };
      }
    }
    if (!hit) return { err: '要改哪一条？把待办名字带上，或者先在待办里点一下它。' };
    const day = new Date();
    let add = 1;
    if (target === '今天') add = 0;
    else if (target === '后天') add = 2;
    else if (target === '大后天') add = 3;
    else if (/^周[一二三四五六日天]$/.test(target)) {
      const map = { '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '日': 0, '天': 0 };
      add = (map[target.slice(1)] - day.getDay() + 7) % 7;
      if (!add) add = 7;
    } else if (/^下周[一二三四五六日天]$/.test(target)) {
      const map = { '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '日': 0, '天': 0 };
      add = (map[target.slice(2)] - day.getDay() + 7) % 7 + 7;
    }
    day.setDate(day.getDate() + add);
    const ds = day.getFullYear() + '-' + String(day.getMonth() + 1).padStart(2, '0') + '-' + String(day.getDate()).padStart(2, '0');
    return { hit: hit, target: target, ds: ds, label: target === '今天' ? '今天' : (target === '明天' ? '明天' : target) };
  }
  function localRescheduleReply(s, raw) {
    const r = localRescheduleFind(s, raw);
    if (!r || r.err) { pushMsg('pet', (r && r.err) || '没找到要改的待办。'); return; }
    const op = { kind: 'todo_update', id: r.hit.id, date: r.ds };
    if (r.hit.at) op.at = r.ds + String(r.hit.at).slice(10);
    pushMsg('pet', '把「' + r.hit.text + '」改到' + r.label + '（' + r.ds + '）？');
    localCard('把「' + r.hit.text + '」改到' + r.label, op,
      { guard: { todos: [localGuard(r.hit)] } });
  }
  function localGuard(t, fields) {
    const out = { id: t.id, text: t.text, done: !!t.done };
    (fields || ['date', 'at']).forEach(k => { out[k] = t[k] || ''; });
    return out;
  }
  function localFocusQuery(raw) {
    let thanks = String(raw || '').replace(/^.*?(?:然后|再|接着|顺便|并|，|,|。|；|;)/, '').trim();
    thanks = thanks.replace(/^[，,。；;]\s*/, '').replace(/^(?:然后|再|接着|顺便|并)\s*/, '').trim();
    const m = thanks.match(/^(?:陪|和|跟)?\s*我?\s*(?:一起)?\s*(?:开始|来|搞|做|学|专注|看|读)?\s*(?:(\d{1,2})\s*分钟)?\s*(?:的)?\s*(.+)$/);
    if (!m) return { q: '', minutes: 25 };
    const minutes = m[1] ? Math.max(1, Math.min(120, +m[1])) : 25;
    const q = String(m[2] || '').replace(/(吧|呢|啊|，.*|,.*)$/g, '').trim();
    return { q: q, minutes: minutes };
  }
  function localCompoundReply(s, raw) {
    const r = localRescheduleFind(s, raw);
    if (!r || r.err) { pushMsg('pet', (r && r.err) || '没找到要改的待办。'); return; }
    const f = localFocusQuery(raw);
    if (!f.q) { pushMsg('pet', '改期之后要一起做哪一条？把待办名字带上。'); return; }
    const open = (s.todos || []).filter(t => !t.done);
    const part = open.filter(t => String(t.text || '').indexOf(f.q) >= 0);
    if (part.length > 1) {
      pushMsg('pet', '有两条都像「' + f.q + '」：' + part.map(t => t.text + '（' + t.date + ' · ' + t.id + '）').join('、') + '。你要哪一条？');
      return;
    }
    if (!part.length) { pushMsg('pet', '待办里没有叫「' + f.q + '」的，先加一条再开始。'); return; }
    const focus = part[0];
    if (focus.done) { pushMsg('pet', '「' + focus.text + '」已经完成了，换一条吧。'); return; }
    const runId = 'run' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    const op1 = { kind: 'todo_update', id: r.hit.id, date: r.ds };
    if (r.hit.at) op1.at = r.ds + String(r.hit.at).slice(10);
    const steps = [
      { kind: 'todo_update', args: op1, desc: '改「' + r.hit.text + '」到' + r.label,
        guard: { todos: [localGuard(r.hit)] } },
      { kind: 'focus_start', args: { id: focus.id, minutes: f.minutes },
        desc: '开始「' + focus.text + '」' + f.minutes + ' 分钟',
        guard: { todos: [localGuard(focus, focus.id === r.hit.id ? [] : ['date', 'at'])] } }
    ];
    pushMsg('pet', '先把「' + r.hit.text + '」改到' + r.label + '，再为「' + focus.text + '」开 '
      + f.minutes + ' 分钟专注。两步分开确认，做完第一步再点第二步。');
    const a = api();
    if (a && typeof a.action_flow === 'function') {
      const send = steps.map(x => Object.assign({ emit: 0 }, x));
      return Promise.resolve(a.action_flow({ run_id: runId, steps: send }, WIN_TAG)).then(res => {
        const acts = (res && res.actions) || [];
        if (!res || !res.ok || acts.length !== steps.length) {
          pushMsg('err', (res && (res.err || res.summary)) || '这两步没排上，稍后再试。');
          return;
        }
        acts.forEach((act, i) => {
          if (!act || !act.ok) return;
          const token = 'lp' + Date.now().toString(36) + i + Math.random().toString(36).slice(2, 5);
          LOCAL_CARDS[token] = steps[i].args;
          pushMsg('approve', JSON.stringify({ token: token, action_id: act.action_id || act.token,
                                              run_id: act.run_id || runId, step: i, desc: steps[i].desc }));
        });
        chatRender();
      });
    }
    steps.forEach((x, i) => localCard(x.desc, x.args, { run_id: runId, step: i, guard: x.guard }));
  }

  function chatLocal(raw, kind, inMini, userMeta) {
    chatBusy = true;
    if (inMini) miniBusy(true);
    pushMsg('user', raw, userMeta);
    chatRender();
    const btn = $('chatSend');
    if (btn) btn.disabled = true;
    return localSnap().then(s => {
      if (!s || s.ok === false) {
        pushMsg('pet', '现在读不到本地学习记录，稍后再试，或者先打开桌宠面板。');
        return;
      }
      if (kind === 'today') {
        const ids = s.today || [];
        const list = (s.todos || []).filter(t => ids.indexOf(t.id) >= 0 && !t.done);
        const lines = [];
        if (s.next) lines.push('下一节 ' + s.next.name + (s.next.meta ? ' · ' + s.next.meta : ''));
        if (s.due) lines.push((s.due.diff === 0 ? '今晚截止' : '还有 ' + s.due.diff + ' 天') + '：' + s.due.name);
        if (list.length) lines.push('今天要做：' + list.slice(0, 3).map(localTaskLine).join('；'));
        else lines.push('今天没有待办，想加一件也可以。');
        pushMsg('act', '已读取今日待办和课表');
        pushMsg('pet', lines.join('\n'));
      } else if (kind === 'next') {
        pushMsg('act', '已读取课表');
        pushMsg('pet', s.next ? ('下一节是 ' + s.next.name + (s.next.meta ? '，' + s.next.meta : '') + '。')
          : '接下来 7 天没有课。');
      } else if (kind === 'todos') {
        const open = (s.todos || []).filter(t => !t.done);
        pushMsg('act', '已读取待办 ' + open.length + ' 条');
        pushMsg('pet', open.length
          ? '现在没做完的有：\n' + open.slice(0, 6).map(t => '· ' + localTaskLine(t)).join('\n')
            + (open.length > 6 ? '\n还有 ' + (open.length - 6) + ' 条，去待办里看。' : '')
          : '待办都清空了。');
      } else if (kind === 'week') {
        const ft = s.focusToday || {};
        pushMsg('act', '已读取本周记录');
        pushMsg('pet', '本周专注 ' + (Number(ft.week) || 0) + ' 分钟；今天 '
          + (Number(ft.mins) || 0) + ' 分钟 / ' + (Number(ft.rounds) || 0) + ' 轮。'
          + ((s.focusRounds || []).length ? '\n最近一轮：' + ((s.focusRounds[0] || {}).todo || '自由专注')
            + ' ' + ((s.focusRounds[0] || {}).min || 0) + ' 分钟' : ''));
      } else if (kind === 'plan') {
        return localPlanReply(s);
      } else if (kind === 'focus') {
        return localFocusReply(s, raw);
      } else if (kind === 'resched') {
        return localRescheduleReply(s, raw);
      } else if (kind === 'compound') {
        return localCompoundReply(s, raw);
      }
    }).catch(e => {
      pushMsg('err', '本地读取失败：' + ((e && e.message) || e));
    }).then(() => {
      chatBusy = false;
      if (inMini) miniBusy(false);
      const b = $('chatSend'); if (b) b.disabled = false;
      saveDB(); chatRender();
    });
  }

  function chatAccepts(raw) {
    if (chatBusy) return false;
    let lk = '';
    try { lk = PURE.intentOf ? PURE.intentOf(raw, { selectedId: window.__localFocusId || '' }) : ''; } catch (e) { lk = ''; }
    if (['read_today', 'read_todos', 'read_week', 'read_next_course', 'plan_draft',
      'select_then_propose_focus', 'propose_focus', 'propose_reschedule',
      'read_unavailable', 'clarify_candidate'].indexOf(lk) >= 0) return true;
    return chatReady();
  }
  /* v179：删除记忆先停在确认态；不确认就不动记事本。 */
  let memPendingDelete = null;
  /* v178：明确「记住/改掉/忘掉」在模型配置检查之前处理，没 Key 也能落本地记事本。 */
  function chatMemory(raw, intent, inMini, userMeta) {
    chatBusy = true;
    if (inMini) miniBusy(true);
    chatUiBusy(true, false);
    pushMsg('user', raw, userMeta);
    chatRender();
    const done = (text, bad, quiet) => {
      chatBusy = false;
      if (inMini) miniBusy(false);
      chatUiBusy(false, false);
      if (bad) {
        pushMsg('err', text);
        const v = chatVue();
        if (v && typeof v.setDraft === 'function') v.setDraft(raw);
        else { const i = $('chatInput'); if (i) i.value = raw; }
      } else {
        if (!quiet) pushMsg('act', '已写入本地记事本');
        pushMsg('pet', text);
      }
      chatRender();
    };
    if (intent.action === 'ignore') { done('好，这条不记。', false, true); return true; }
    if (intent.action === 'delete' && !intent.confirmed) {
      memPendingDelete = { keyword: String(intent.keyword || '') };
      done('要删掉「' + String(intent.keyword || '这条记忆') + '」吗？回「确认删除」我再删；回「取消」就留着。', false, true);
      return true;
    }
    const op = intent.action === 'add'
      ? { kind: 'memory_add', text: intent.text }
      : intent.action === 'update'
        ? { kind: 'memory_update', from: intent.from, to: intent.to }
        : { kind: 'memory_delete', keyword: intent.keyword };
    const local = () => {
      if (op.kind === 'memory_add') return TOOL_IMPL.memory_add({ text: op.text });
      if (op.kind === 'memory_update') return TOOL_IMPL.memory_update({ from: op.from, to: op.to });
      return TOOL_IMPL.memory_delete({ keyword: op.keyword });
    };
    const accept = r => {
      if (!r || r.ok === false) {
        done('没写进记事本：' + ((r && (r.summary || r.err)) || '存储暂时不可用') + '。这句话留在输入框里。', true);
        return false;
      }
      done(r.summary || '记下了');
      return true;
    };
    const memOp = Object.assign({ op_id: 'mem:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6) }, op);
    if (CHAT_ONLY && typeof cwApply === 'function') {
      cwApply(memOp).then(r => { if (!accept(r) && r) { /* keep input */ } });
    } else {
      /* v188：主窗也走 Python（learn_apply），不再在网页侧算记忆写入；local 仅作极旧版本兜底 */
      const a = api();
      if (a && typeof a.learn_apply === 'function') {
        Promise.resolve(a.learn_apply(memOp)).then(accept)
          .catch(e => done('没写进记事本：' + ((e && e.message) || e), true));
      } else {
        Promise.resolve().then(local).then(accept).catch(e => done('没写进记事本：' + ((e && e.message) || e), true));
      }
    }
    return true;
  }

  /* v199 F5：读类问句先跑本地读工具，把权威摘要塞进上下文（不依赖模型猜）。 */
  function localReadBlock(tag) {
    const fn = TOOL_IMPL[tag];
    if (typeof fn !== 'function') return '';
    let r = null;
    try { r = fn.call(TOOL_IMPL, {}); } catch (e) { return ''; }
    if (!r || r.ok === false || !r.summary) return '';
    return '[本地读取·权威数据] ' + String(r.summary);
  }

  function chatSend(text, mini, userMeta, startCbArg, attach, sticker) {
    const pick = Array.isArray(attach) ? attach.filter(f => f && f.path).slice(0, 6) : [];
    const rawIn = String(text || '').trim();
    const stLabel = sticker ? '[表情包' + (sticker.name ? '：' + String(sticker.name).slice(0, 40) : '') + ']' : '';
    const raw = rawIn || stLabel || (pick.length ? '发来 ' + pick.length + ' 个文件' : '');
    const inMini = !!mini;
    if (!raw) return false;
    // 对方开口了：重置关心计时，顺手抽一次情绪关键词
    markInteract();
    careTouch();
    careUserChat();
    userAffectKeyword(raw);
    const cfgEl = $('chatCfg');
    if (chatBusy) { showBubble('等我回完这句…', 1200); return false; }
    // v242：如果刚才问过「今天学了什么」，这条回答先自动落进 day_log（学习周报）
    const studyAuto = (function () { try { return recordStudyAnswer(rawIn); } catch (e) { return null; } })();
    const studyAutoNote = studyAuto
      ? '\n\n[已自动记录] 主人这条回答已经自动写入今天的学习记录/学习周报（' +
        ((studyAuto.op && studyAuto.op.topics && studyAuto.op.topics.join('、')) || '已记下') +
        '，' + (studyAuto.day || '') + '），本轮不要再用 day_log 重复记同一条学习内容，只自然回应他。'
      : '';
    /* v179：删除记忆的确认回合先于普通意图处理，避免「确认删除」又被模型接走。 */
    if (memPendingDelete) {
      const confirm = String(raw || '').replace(/[\s。！!，,、]/g, '');
      if (/^(确认删除|确定删除|确认|确定|删掉|删除|是|对|好)$/.test(confirm)) {
        const pending = memPendingDelete;
        memPendingDelete = null;
        return chatMemory(raw, { action: 'delete', keyword: pending.keyword, confirmed: true }, inMini, userMeta);
      }
      if (/^(取消|不删|算了|先不|不要|留着)$/.test(confirm)) {
        memPendingDelete = null;
        pushMsg('user', raw, userMeta);
        pushMsg('pet', '好，这条记忆留着。');
        chatRender();
        return true;
      }
      memPendingDelete = null;
    }
    if (/(?:写|来篇|生成|补一篇).{0,4}(?:睡前)?日记|睡前日记|今日日记|今天的日记/.test(raw)) {
      return chatDiary(raw, inMini, userMeta);
    }
    /* v178：明确记忆请求在模型配置检查之前走本地，没 Key 也能记住 */
    const memIntent = PURE.memoryIntentOf ? PURE.memoryIntentOf(raw) : null;
    if (memIntent) return chatMemory(raw, memIntent, inMini, userMeta);
    /* v161：确定的本地动作先走，不依赖模型配置和网络 */
    const lk = PURE.intentOf ? PURE.intentOf(raw, { selectedId: window.__localFocusId || '' }) : '';
    // v170：改期 + 专注是一条复合请求，先按两步动作排，不要只命中改期
    if (/把.+?(?:放|改|移|推|挪)到.+?(?:然后|再|接着|顺便|并|，|,).+(?:分钟|专注|陪|一起)/.test(raw)) {
      chatLocal(raw, 'compound', inMini, userMeta);
      return true;
    }
    const LMAP = {
      read_today: 'today', read_todos: 'todos', read_week: 'week',
      read_next_course: 'next', plan_draft: 'plan',
      select_then_propose_focus: 'focus', propose_focus: 'focus',
      propose_reschedule: 'resched'
    };
    if (LMAP[lk]) { chatLocal(raw, LMAP[lk], inMini, userMeta); return true; }
    if (lk === 'read_unavailable') {
      pushMsg('user', raw, userMeta); pushMsg('act', '本地课表暂时读不到');
      pushMsg('pet', '现在读不到课表和待办，过一会儿再问我一次；已经记下的东西不会丢。');
      chatRender(); return true;
    }
    if (lk === 'clarify_candidate') {
      pushMsg('user', raw, userMeta);
      pushMsg('pet', '你说的是哪一条？把待办的名字带上，或者先在待办里点一下它。');
      chatRender(); return true;
    }
    if (!chatReady()) {
      // 情绪已经很糟的时候，先接住人，别急着推销「去填接口」
      if (userAffectLevel() === 'severe') { showBubble(careText('severe'), 9000); return false; }
      showBubble(inMini ? '先展开面板，右上角 ⚙ 填一下接口' : '先点右上角 ⚙ 填一下接口', 2600);
      if (cfgEl) cfgEl.hidden = false;
      return false;
    }
    chatBusy = true;
    if (inMini) miniBusy(true);
    chatUiBusy(true, true);

    const userMsgId = (userMeta && userMeta.id) || newMsgId();
    pushMsg('user', raw, Object.assign({}, userMeta || {}, { id: userMsgId, files: pick,
      sticker: sticker && typeof sticker === 'object' ? sticker : undefined }));
    chatRender();
    const btn = $('chatSend');
    if (btn && !chatVue()) btn.disabled = true;
    const sb = $('chatStop');
    if (sb && !chatVue()) sb.hidden = false;
    const log = $('chatLog');
    if (!chatVue()) {
      const tip = document.createElement('div');
      tip.className = 'msg pet typing';
      tip.innerHTML = '<span></span><span></span><span></span>';
      if (log) { log.appendChild(tip); log.scrollTop = log.scrollHeight; }
    }

    const aNow = api();
    const canAct = !!(aNow && typeof aNow.agent_chat === 'function');
    const tg = toolTag(raw);
    // v216：QQ/微信代发、空间/群记录等插件动作必须进 Agent 循环；
    // “帮我发个消息”这种省略对象的说法结合最近 QQ 上下文也认。
    const recentPluginText = getChat().slice(-8)
      .map(m => (m && m.text) || '').join(' ');
    const pIntent = pluginIntent(raw, { recent: recentPluginText });
    // v218：学习/娱乐时长、学了什么、课表与学习汇总同样必须进带工具的 Agent，
    // 否则纯流式轮看不到 day_log/day_report/day_brief，会误回“没工具、先存着”。
    const sIntent = studyIntent(raw, { recent: recentPluginText });
    const aIntent = actionFollowIntent(raw, { recent: recentPluginText });
    // v234：发表情包/存表情包（聊天里以及 QQ 上的）要进带工具的 Agent，才能真的调表情包库
    const stIntent = /(?:表情包|斗图|贴纸|来张表情|发.{0,6}表情|换.{0,4}表情|存.{0,8}表情)/.test(raw);
    // v277：统一只走带工具的一种 Agent。闲聊和工具轮共用同一套 system+tools，避免
    // 两种路由各自维护一份前缀、来回切换时把缓存打断；只有老后端没有 agent_chat 时才退回流式闲聊。
    const useAgent = canAct;
    const rq = readTag(raw);
    const readBlock = rq ? localReadBlock(rq) : '';
    const sumText = ctxState().text;
    const authorityBlock = authorityContextBlock();
    const agentCap = '\n\n[能力] 你有工具权限，能真的改待办、加倒数日、打卡、开专注、查文件、搜网页、通过插件发 QQ/微信。'
      + '要动数据或代发消息就直接发起对应工具调用，别只嘴上答应；'
      + '绝对不要只回一句“我去查一下 / 让我看看 / 稍等”就结束——先在当前轮调用工具，拿到结果后再回答；'
      + '工具返回 need_approve 后，才告诉用户确认卡已出现并等待授权。'
      + '聊天里发表情包用 chat_sticker（从本机 LLBot 表情包库挑一张，别连发；库空或搜不到就如实说；'
      + '气氛合适时也可以主动发一张，一次最多一张）；'
      + '要看图片/表情包/QQ 空间图片时用 image_see（传图片链接、dataUrl 或本地路径；show=true 会把图也发到聊天里）；'
      + '在 QQ 上发 QQ 表情包用 qq_sticker_send、把 QQ 里刚看到的图存进表情包库用 qq_sticker_add；'
      + '把本地/链接图片存成表情包用 sticker_save（会弹确认卡）。'
      + '看 QQ 空间好友最近动态用 qq_qzone_friends（看指定人/自己用 qq_qzone）；'
      + '给 QQ 群开/关免打扰用 qq_mute（group=群号或群名、enable=true/false，或 all=true 全群；会弹确认卡）。'
      + '没有真实工具调用和返回，不得声称“已递出、已发送、确认卡已弹出”；参数不足时先调用查询工具或明确询问缺的信息。'
      + '承接上一轮的“发你好、再试试、确认允许”等短句时，结合对话历史补全对象与内容，不要要求用户必须说固定关键词。'
      + '学习计划只能查看和提醒（review_list），不能新增、修改、标记完成、改期或拆小阶段；具体计划由外部 AI 写入或主人自己在学习平台编辑。'
      + '做完用你自己的语气说结果，不要复述参数；拿不准指的是哪一条时先查再问，不要自己编。';
    const chatCap = '\n\n[本轮为快速闲聊] 这一路不直接执行写入；当对方要记事、报学习时长、查课表或明确要求 QQ/微信代发时，'
      + '系统会自动切到带工具和确认卡的执行模式。你可以自然回应或说明即将处理，'
      + '但不要输出 <tool name="..."> 这类文本伪工具调用，不要假装已经调用工具、已经发送或确认卡已经弹出；'
      + '也不要说自己没有工具、加不进去，或让用户稍后手动补。';
    const toolBlock = recentToolBlock(3);
    /* v272：稳定前缀只放人格 + 能力规则；易变上下文全部挂到本轮用户消息尾部，
       避免每轮从头破坏上下文前缀缓存。 */
    const stableSys = personaText() + (useAgent ? agentCap : chatCap);
    const turnParts = ['[当前情况] ' + chatContext(raw)];
    if (sumText) turnParts.push('[前情摘要·可能过期] ' + sumText);
    if (authorityBlock) turnParts.push(authorityBlock);
    if (readBlock) turnParts.push(readBlock + '（以上数字来自本地记录，直接采用，不要自己另算）');
    if (toolBlock) turnParts.push(toolBlock);
    if (studyAutoNote) turnParts.push(studyAutoNote.trim());
    const turnBlock = turnParts.filter(Boolean).join('\n\n');
    const msgs = [{ role: 'system', content: stableSys }];
    // v276：把本轮附带的上下文钉在这条 user 消息上，下一轮重放旧历史时内容与上一轮请求
    // 逐字节一致；否则旧 user 会变回纯文本，缓存从上一轮消息末尾就断了。
    const curUser = getChat().find(m => m && String(m.id || '') === String(userMsgId));
    if (curUser) curUser.turnCtx = turnBlock;
    const tailMsgs = ctxTail();
    let turnAttached = false;
    tailMsgs.forEach((m, idx) => {
      const row = { role: m.role === 'user' ? 'user' : 'assistant',
        content: String(m.text || '') + attachNote(m.files) };
      if (row.role === 'user') {
        const imgs = imagePathsOf(m.files);
        /* v235：聊天里发表情包后，模型也要能看到那张图（dataUrl / 图片链接） */
        const st = m.sticker && m.sticker.thumb;
        if (st && /^(data:image\/|https?:\/\/)/i.test(st)) imgs.push(st);
        if (imgs.length) row.images = imgs;
      }
      if (row.role === 'user') {
        const isCurrent = String(m.id || '') === String(userMsgId);
        const extra = isCurrent ? turnBlock
          : (m.turnCtx ? String(m.turnCtx) : ((!turnAttached && idx === tailMsgs.length - 1) ? turnBlock : ''));
        if (extra) {
          row.content = (row.content ? row.content + '\n\n' : '')
            + '[系统附带·本轮上下文，不是用户新指令]\n' + extra;
          if (isCurrent || (!turnAttached && idx === tailMsgs.length - 1)) turnAttached = true;
        }
      }
      msgs.push(row);
    });
    if (!turnAttached) msgs.push({ role: 'user', content: '[系统附带·本轮上下文，不是用户新指令]\n' + turnBlock });

    const reqId = 'r' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    const dropUser = () => {
      const arr = getChat();
      const at = arr.findIndex(x => x && x.id === userMsgId);
      if (at >= 0) arr.splice(at, 1);
      /* v179：只从数组里删会被 saveDB 的历史合并按 localStorage 旧副本加回来。
         把这条记进 chatCut，data.json 和历史库都按同一条隐藏，重发成功后才只剩一条。 */
      DB.chatCut = (DB.chatCut || []).filter(id => id !== userMsgId).concat(userMsgId).slice(-500);
      saveDB();
      chatStoreHide([userMsgId]);
      chatRender();
    };

    const done = () => {
      chatBusy = false;
      if (inMini) miniBusy(false);
      chatUiBusy(false, false);
      const t = log && log.querySelector('.typing');
      if (t) t.remove();
    };
    /* pywebview 的 JS API 返回 Promise；受理失败可能异步到达，不能只看同步返回值。 */
    const startCb = typeof startCbArg === 'function' ? startCbArg : null;
    const startFail = started => {
      /* 旧请求晚到的受理失败不能清掉新一轮的忙碌状态；停止后 streamCtx 已摘掉。 */
      if (!streamCtx || String(streamCtx.req) !== String(reqId)) {
        if (startCb) startCb(false);
        return false;
      }
      streamCtx = null;
      streamClear();
      chatBusy = false;
      if (inMini) miniBusy(false);
      chatUiBusy(false, false);
      dropUser();
      showBubble(((started && started.err) || '上一轮还在收尾') + '，这句先留在输入框里', 3000);
      if (!startCb) {
        const v = chatVue();
        if (v && typeof v.setDraft === 'function') v.setDraft(raw);
      }
      if (startCb) startCb(false);
      return false;
    };
    const startOk = started => {
      if (started && started.ok === false) return startFail(started);
      if (startCb) startCb(true);
      return true;
    };
    const startCall = ret => {
      if (ret && typeof ret.then === 'function') {
        ret.then(r => startOk(r), e => startFail({ ok: false, err: (e && e.message) || String(e) }));
        return true;
      }
      return startOk(ret);
    };

    // 收到回复后统一处理：表情、气泡、好感、记忆整理
    const finish = text => {
      const em = emoteOf(text);
      if (em) {
        setExp(em, 4200);
        const actName = EMOTE_ACT[em];
        if (actName) playMotion(actName, { onEnd: backToIdle });
      }
      // 小窗不回面板，气泡就是唯一的回复，多留一会儿让人读完
      showBubble(stripEmoteTag(text), inMini ? 9000 : 4200);
      bumpAffinity(1, 'chat');
      chatTurns++;
      // 这条是 QQ/微信转进来的：把话原路交给插件发出去（v128）
      if (bridgePend) {
        const bp = bridgePend;
        bridgePend = null;
        const aa = api();
        if (bp.reply !== false && aa && typeof aa.bridge_reply === 'function') {
          try {
            Promise.resolve(aa.bridge_reply(bp.src, bp.to, stripEmoteTag(text))).then(r => {
              if (!r || !r.ok) showBubble('回话没发出去，检查插件的接口地址', 2200);
            }).catch(() => {});
          } catch (e) { /* ignore */ }
        }
      }
      // 每 6 轮整理一次；用户明说「记住」就立刻整理，不用等
      if (chatTurns % 6 === 0 || /记住|别忘|记一下/.test(raw)) refreshMemo();
      maybeCompress();   // 聊长了顺手压一次，不等面板（v138）
    };

    const a = api();
    if (!a || (typeof a.chat !== 'function' && typeof a.chat_stream !== 'function')) {
      pushMsg('err', '这个版本没带聊天接口');
      chatRender(); done();
      return true;
    }
    // 思考模式跟着这次请求走，不改动已保存的接口配置（v138）
    const callCfg = Object.assign({}, chatCfg(), { think: ctxCfg().think ? 1 : 0, tool_tag: tg });

    // 要动手就走 Agent 循环；只是闲聊就走纯流式，首字快、省一轮 token
    let escalated = false;
    const agentRun = () => {
      streamCtx = { finish: finish, done: done, raw: raw, req: reqId, mode: 'agent' };
      streamBegin();
      let started = null;
      try { started = a.agent_chat(msgs, callCfg, WIN_TAG, reqId); }
      catch (e) { started = { ok: false, err: (e && e.message) || String(e) }; }
      return startCall(started);
    };
    if (useAgent) return agentRun();

    // 其次流式：字一个个出来；原生侧没这个方法就退回一次性请求
    if (typeof a.chat_stream === 'function') {
      // 先铺好承载块再发请求，否则头几个 chunk 会因为没地方写被丢掉
      streamCtx = {
        finish: finish, done: done, raw: raw, req: reqId, mode: 'stream',
        // v216：流式轮没有插件工具，若模型用“发不了/只能看”把代发推回去，
        // 在落库前截下这一轮，带 Agent 工具循环重跑一次（全程只升一次）。
        shouldEscalate: text => !escalated && canAct &&
          (escalatedReply(text) || unsupportedActionClaim(text) || !!leakedToolName(text)),
        escalate: () => {
          escalated = true;
          msgs[0].content = personaText() + agentCap;
          agentRun();
        }
      };
      streamBegin();
      let started = null;
      try { started = a.chat_stream(msgs, callCfg, WIN_TAG, reqId); }
      catch (e) { started = { ok: false, err: (e && e.message) || String(e) }; }
      return startCall(started);
    }

    let req = null;
    try { req = a.chat(msgs, callCfg); }
    catch (e) {                                  // 同步抛错：不兜住会一直显示「正在回复」
      pushMsg('err', '调用失败：' + ((e && e.message) || e));
      chatRender(); done();
      return true;
    }

    Promise.resolve(req).then(res => {
      if (!res || !res.ok) {
        pushMsg('err', '没连上：' + friendlyNetError((res && res.err) || '未知错误'));
        setExp('流汗', 2200);
        return;
      }
      const text = String(res.text || '');
      // v199 F5：纯聊天被「手上没工具」堵回去时，带工具重试一轮（替换原回复，不追加第二条，一轮只升一次）
      if (!escalated && canAct && (escalatedReply(text) || unsupportedActionClaim(text) || !!leakedToolName(text))) {
        escalated = true;
        const arr = getChat();
        const at = arr.findIndex(x => x && x.role === 'pet' && String(x.text) === text);
        if (at >= 0) arr.splice(at, 1);
        msgs[0].content = personaText() + agentCap;
        agentRun();
        return;
      }
      pushMsg('pet', text);
      finish(text);
    }).catch(err => {
      pushMsg('err', '出错了：' + ((err && err.message) || err));
    }).then(() => {
      if (escalated) return;   // 已转 agent，忙碌态由 agent 收尾接管
      done();
      chatRender();
    });
    return true;
  }

  /* ---- 独立聊天窗口：字号缩放 ----
     Windows 上窗口能拉大，但截图/录屏时小字还是糊；A- / A+ 直接改 --cz，
     字号、气泡内边距、输入框高度都跟着走（缩放值记在 localStorage，下次还是这么大）。 */
  let chatZoom = 1;
  function applyChatZoom(z) {
    z = Math.round(Math.max(0.85, Math.min(1.65, Number(z) || 1)) * 100) / 100;
    chatZoom = z;
    document.body.style.setProperty('--cz', String(z));
    const lab = $('chatZoomVal');
    if (lab) lab.textContent = Math.round(z * 100) + '%';
    const lab2 = $('chatZoomVal2');
    if (lab2) lab2.textContent = Math.round(z * 100) + '%';
    try { localStorage.setItem('whalepet.chatzoom', String(z)); } catch (e) { /* ignore */ }
    return z;
  }
  function bindChatWindowChrome() {
    const pop = $('chatPop');
    if (pop) pop.addEventListener('click', () => {
      const a = api();
      if (!a || typeof a.open_chat !== 'function') { showBubble('这个版本还不能开单独窗口', 2200); return; }
      Promise.resolve(a.open_chat()).then(r => {
        if (r && r.ok === false) showBubble('没开起来：' + (r.err || '未知原因'), 2600);
      }).catch(e => showBubble('没开起来：' + ((e && e.message) || e), 2600));
    });
    const zIn = $('chatZoomIn'), zOut = $('chatZoomOut');
    if (zIn) zIn.addEventListener('click', () => applyChatZoom(chatZoom + 0.1));
    if (zOut) zOut.addEventListener('click', () => applyChatZoom(chatZoom - 0.1));
    const zIn2 = $('chatZoomIn2'), zOut2 = $('chatZoomOut2');
    if (zIn2) zIn2.addEventListener('click', () => applyChatZoom(chatZoom + 0.1));
    if (zOut2) zOut2.addEventListener('click', () => applyChatZoom(chatZoom - 0.1));
    const back = $('chatBackPet');
    if (back) back.addEventListener('click', () => {
      cwClosing = true;
      const a = api();
      if (a && typeof a.close_chat === 'function') {
        Promise.resolve(a.close_chat('back')).then(() => { try { window.close(); } catch (e) {} })
          .catch(() => { try { window.close(); } catch (e) { /* ignore */ } });
        return;
      }
      try { window.close(); } catch (e) { /* ignore */ }
    });
  }

  const editReqCache = new Map();
  function chatEditRequest(text, mid) {
    const t = String(text || '').trim();
    /* v179：缓存键必须带原消息 ID。不同旧消息改成同一正文是两次独立操作；
       同一条消息同正文重试才复用第一次的替换 ID。 */
    const key = String(mid || '') + '\u0000' + t;
    const cached = editReqCache.get(key);
    if (cached) return cached;
    const req = { id: newMsgId(), role: 'user', text: t, at: new Date().toISOString() };
    editReqCache.set(key, req);
    if (editReqCache.size > 40) editReqCache.delete(editReqCache.keys().next().value);
    return req;
  }

  /* Vue MessageEditor 的保存入口：与旧 DOM 编辑共用同一套 chat_store 事务和请求标识。
     返回 {err} 时保留编辑框；调用方按同一 request 重试会拿到第一次的回执。 */
  function chatEditSubmit(mid, request) {
    const text = String(request && request.text || '').trim();
    if (!text) return Promise.resolve({ err: '内容不能为空。' });
    if (!chatAccepts(text)) {
      return Promise.resolve({ err: chatBusy ? '还在回上一条，等它说完再发。' : '模型还没接上，先到 ⚙ → 模型与连接填 Key；这条没有改动。' });
    }
    const req = Object.assign({}, request, { text: text });
    /* v184：改文字不该把这条消息挂的附件弄丢 */
    const origFiles = ((DB.chat || []).find(x => x && x.id === mid) || {}).files;
    if (origFiles && origFiles.length) req.files = origFiles;
    window.__chatEditReqIds = (window.__chatEditReqIds || []).concat(req.id).slice(-20);
    return Promise.resolve(chatStoreEditBranch(mid, req)).then(r => {
      if (r && r.ok === false) {
        return { err: '历史库没撤下来：' + (r.err || '稍后再试') + '。旧对话保持不变。' };
      }
      const at = (DB.chat || []).findIndex(x => x && x.id === mid);
      if (at < 0) return { err: '这条消息已经不在了，重新打开聊天再试。', retryWithNewId: true };
      const oldChat = DB.chat.slice(), oldCut = (DB.chatCut || []).slice();
      const removed = DB.chat.slice(at);
      DB.chat = DB.chat.slice(0, at);
      DB.chatCut = (DB.chatCut || []).concat(removed.map(x => x.id)).slice(-500);
      saveDB();
      /* 上一次失败回滚把替换 ID 记成了隐藏；这次重试要先放出来，否则 saveDB 合并会吃掉新消息。 */
      DB.chatCut = (DB.chatCut || []).filter(id => id !== req.id);
      try {
        const cur = JSON.parse(localStorage.getItem(KEY) || 'null');
        if (cur) cur.chatCut = (cur.chatCut || []).filter(id => id !== req.id);
      } catch (e) { /* ignore */ }
      chatStoreUnhide([req.id]);
      return new Promise(resolve => {
        let settled = false;
        const finishStart = ok => {
          if (settled) return;
          settled = true;
          if (ok) { resolve({}); return; }
          DB.chat = oldChat;
          const oldIds = new Set(oldChat.map(x => x && x.id).filter(Boolean));
          DB.chatCut = (oldCut || []).filter(id => !oldIds.has(id)).slice(-500);
          /* 分支撤下时 chatCut 已经把旧 id 记进了 localStorage；回滚时先摘掉，
             否则 saveDB 合并会把旧分支滤掉。替换消息由 dropUser 从聊天数组移除，
             不再额外写进 chatCut，免得下一次重试的新消息被当成隐藏项。 */
          try {
            const cur = JSON.parse(localStorage.getItem(KEY) || 'null');
            if (cur) {
              const hid = new Set(r.hidden_ids || []);
              cur.chatCut = (cur.chatCut || []).filter(id => !hid.has(id) && !oldIds.has(id));
              cur.chatCut = cur.chatCut.slice(-500);
            }
          } catch (e) { /* ignore */ }
          /* 回滚不能走 saveDB 的历史合并：合并会拿撤分支时写下的 chatCut 再把旧分支滤掉。
             这里直接把已恢复的聊天快照写回，界面和磁盘都以这次快照为准。 */
          const snap = dbText();
          try { localStorage.setItem(KEY, snap); } catch (e) { /* ignore */ }
          try { enqueueSave(snap); } catch (e) { /* ignore */ }
          chatRender();
          if ((r.hidden_ids || []).length) chatStoreUnhide(r.hidden_ids);
          if (r.added) chatStoreHide([req.id]);
          resolve({ err: '这条没有发出去，草稿还在。' });
        };
        const ok = chatSend(text, false, { id: req.id, at: req.at }, finishStart);
        if (!ok) finishStart(false);
      });
    }).catch(e => ({ err: '历史库暂时不可用，请重试。' }));
  }

  function bindChat() {
    const vChat = chatVue();
    if (vChat) {
      vChat.bind({
        send: (text, files, sticker) => chatSend(text, false, null, null, files, sticker),
        stop: () => chatAbort(),
        editRequest: chatEditRequest,
        edit: (mid, request) => chatEditSubmit(mid, request)
      });
      /* 回归探针用：和 MessageEditor 走同一条编辑事务，不另开路径。 */
      window.__chatEditProbe = chatEditSubmit;
    }
    /* 旧消息 HTML、编辑表单和发送监听已撤掉；Vue 聊天接管，下面只留计划卡和审批卡的业务分发。 */
    const chatLogEl = $('chatLog');
    if (chatLogEl) chatLogEl.addEventListener('click', e => {
      const jw = e.target.closest('[data-jwgl-act]');
      if (jw) {
        const act = jw.dataset.jwglAct;
        if (act === 'open') jwglCardOpen();
        else if (act === 'retry') jwglCardRetry();
        else if (act === 'merge') jwglCardMerge();
        else if (act === 'replace') jwglCardReplace();
        else if (act === 'cancel') jwglCardCancel();
        return;
      }
      const pb = e.target.closest('[data-pl-act]');
      if (pb) {
        const id = pb.dataset.pl, act = pb.dataset.plAct;
        if (act === 'apply') planApply(id);
        else if (act === 'edit') planSave(id, { editing: true, status: 'draft', err: '' });
        else if (act === 'fold') planSave(id, { editing: false, status: 'draft' });
        else if (act === 'cancel') planSave(id, { status: 'cancelled', editing: false });
        else if (act === 'regen') planRegen(id);
        else if (act === 'today') cwShow('todo');
        else if (act === 'del') {
          const c = planGet(id);
          if (c) {
            const cur = planReadRows(id) || c.blocks || [];
            const i = Number(pb.dataset.i) || 0;
            const rows = (c.blocks || []).map((b, j) => Object.assign({}, b, cur[j] || {})).filter((_, j) => j !== i);
            if (!rows.length) {
              planSave(id, { blocks: [], status: 'empty', editing: false, err: '', emptyText: '计划里已经一项不剩，重新生成或取消。' });
            } else {
              planSave(id, { blocks: rows });
            }
          }
        }
        return;
      }
      const b = e.target.closest('[data-ap]');
      if (!b) return;
      const yes = b.classList.contains('ap-yes');
      doApprove(b.dataset.ap, yes);
    });
    const nm = $('chatNewMsg');
    if (nm) nm.addEventListener('click', () => {
      const lg = $('chatLog');
      if (lg) lg.scrollTop = lg.scrollHeight;
      chatNewMsgShow(false);
    });

    // 状态栏：两个开关 + 心情展开 + 思考过程折起（v138）
    // 开关只靠 chip 自己亮/灭反馈，不弹气泡（气泡会写进聊天记录，把对话弄脏）
    const th = $('stThink'), cp = $('stComp');
    if (th) th.addEventListener('click', () => { window.__ctxSet({ think: !ctxCfg().think }); });
    if (cp) cp.addEventListener('click', () => { window.__ctxSet({ comp: !ctxCfg().comp }); });
    const mb = $('stMoodBox');
    if (mb) mb.addEventListener('click', () => mb.classList.toggle('open'));
    const chatLogEl2 = $('chatLog');
    if (chatLogEl2) chatLogEl2.addEventListener('click', e => {
      const b = e.target.closest('.think > b');
      if (!b) return;
      b.parentElement.classList.toggle('open');
    });

    const cfgBtn = $('chatCfgBtn'), panel = $('chatCfg');
    function fillCfg() {
      const c = chatCfg();
      if ($('cfgBase')) $('cfgBase').value = c.base || '';
      if ($('cfgKey')) {
        // 密钥不进页面：已保存就只显示占位，留空表示不改
        $('cfgKey').value = c.key || '';
        $('cfgKey').placeholder = keySaved ? '已保存（留空不改）' : 'sk-...';
      }
      if ($('cfgModel')) $('cfgModel').value = c.model || '';
      refreshKeyState().then(() => {
        if ($('cfgKey')) $('cfgKey').placeholder = keySaved ? '已保存（留空不改）' : 'sk-...';
      });
    }
    window.__fillCfg = fillCfg;
    function readCfg() {
      return {
        base: (($('cfgBase') || {}).value || '').trim(),
        key: (($('cfgKey') || {}).value || '').trim(),
        model: (($('cfgModel') || {}).value || '').trim()
      };
    }
    if (cfgBtn && panel) cfgBtn.addEventListener('click', () => {
      panel.hidden = !panel.hidden;
      if (!panel.hidden) { fillCfg(); renderMemo(); fillPerso(); applyUiTheme(); setCfgGroup('look'); }
      setTimeout(refreshHitRects, 40);
    });
    function setCfgGroup(g) {
      if (!panel) return;
      panel.querySelectorAll('.cfg-nav [data-cg]').forEach(b => b.classList.toggle('on', b.dataset.cg === g));
      panel.querySelectorAll('.cfg-g').forEach(s => s.classList.toggle('on', s.dataset.g === g));
      const body = panel.querySelector('.cfg-body');
      if (body) body.scrollTop = 0;
      if (g === 'tool') {
        renderChatHist();
        renderApprovalPerms();
      }
    }
    if (panel) {
      const nav = panel.querySelector('.cfg-nav');
      if (nav) nav.addEventListener('click', e => {
        const b = e.target.closest('[data-cg]');
        if (b) setCfgGroup(b.dataset.cg);
      });
    }
    if ($('cfgClose') && panel) $('cfgClose').addEventListener('click', () => {
      panel.hidden = true;
      setTimeout(refreshHitRects, 40);
    });
    if ($('cfgSave')) $('cfgSave').addEventListener('click', () => {
      const c = chatCfg(), v = readCfg();
      c.base = v.base; c.model = v.model;
      const a = api();
      const putKey = (v.key && a && typeof a.set_key === 'function')
        ? Promise.resolve(a.set_key(v.key)).catch(() => ({ ok: false }))
        : Promise.resolve({ ok: true, skipped: true });
      putKey.then(r => {
        if (r && r.ok) {
          c.key = '';          // 明文不再留在 data.json 里
        } else if (v.key) {
          c.key = v.key;       // 原生侧存不了才退回明文，免得功能不可用
        }
        saveDB();
        return refreshKeyState();
      }).then(() => {
        const ok = chatReady();
        showBubble(ok ? '存好啦，可以聊了' : '还差几项没填', 2000);
        if (ok && panel) panel.hidden = true;
        fillCfg();
      });
    });

    // v136 性格：面板上手动改；也可以跟她说一句，她自己用 persona_set 改
    bindPersona();

    if ($('cfgKeyClear')) $('cfgKeyClear').addEventListener('click', () => {
      const c = chatCfg(), a = api();
      c.key = '';
      const p = (a && typeof a.set_key === 'function')
        ? Promise.resolve(a.set_key('')).catch(() => null) : Promise.resolve(null);
      p.then(() => { saveDB(); return refreshKeyState(); }).then(() => {
        if ($('cfgKey')) $('cfgKey').value = '';
        showBubble(keySaved ? '密钥没清掉' : '密钥清掉了', 1800);
        fillCfg();
      });
    });
    if ($('cfgClear')) $('cfgClear').addEventListener('click', () => {
      const now = performance.now();
      if (now - clearArmAt > 3000) {
        clearArmAt = now;
        $('cfgClear').classList.add('arm');
        $('cfgClear').textContent = '再点一次';
        showBubble('再点一次就清空对话', 2000);
        setTimeout(() => {
          const b = $('cfgClear');
          if (b && performance.now() - clearArmAt >= 2900) {
            b.classList.remove('arm'); b.textContent = '清空对话';
          }
        }, 3100);
        return;
      }
      clearArmAt = 0;
      $('cfgClear').classList.remove('arm');
      $('cfgClear').textContent = '清空对话';
      clearChat();
    });
    if ($('chatHistQ')) $('chatHistQ').addEventListener('input', renderChatHist);
    if ($('chatHistExp')) $('chatHistExp').addEventListener('click', exportChatHistory);
    if ($('chatHistMore')) $('chatHistMore').addEventListener('click', histLoadMore);
    if ($('chatHistList')) {
      // 滚到底自动续一屏：面板只有 150px 高，点按钮不如直接往下滑
      $('chatHistList').addEventListener('scroll', e => {
        const el = e.currentTarget;
        if (histMore && el.scrollTop + el.clientHeight >= el.scrollHeight - 24) histLoadMore();
      });
    }
    if ($('cfgForget')) $('cfgForget').addEventListener('click', () => {
      DB.mem = memNorm({ core: {}, items: [], legacyMigrated: true }, '');
      DB.chatMemo = '';
      memMark(true, 'forgot');
      showBubble('忘掉了', 1600);
    });
    if ($('memAddBtn')) $('memAddBtn').addEventListener('click', () => {
      const row = $('memAddRow');
      if (!row) return;
      row.hidden = !row.hidden;
      setTimeout(refreshHitRects, 30);
      if (!row.hidden && $('memAddInput')) $('memAddInput').focus();
    });
    if ($('memAddCancel')) $('memAddCancel').addEventListener('click', () => {
      if ($('memAddRow')) $('memAddRow').hidden = true;
      if ($('memAddInput')) $('memAddInput').value = '';
      setTimeout(refreshHitRects, 30);
    });
    if ($('memAddSave')) $('memAddSave').addEventListener('click', () => {
      const inp = $('memAddInput');
      const v = ((inp && inp.value) || '').trim();
      if (v.length < 2) { showBubble('再多写两个字', 1500); return; }
      const dup = memFindSimilar(v);
      if (dup) {
        dup.weight = 5; dup.confidence = 1;
        saveDB(); renderMemo();
        showBubble('这条已经记着了', 1600);
      } else {
        memAdd(v, 'fact', [], 4, 'manual', false, [], 1);
        showBubble('记住了', 1200);
      }
      if (inp) inp.value = '';
      if ($('memAddRow')) $('memAddRow').hidden = true;
      setTimeout(refreshHitRects, 30);
    });
    if ($('memAddInput')) $('memAddInput').addEventListener('keydown', e => {
      if (e.key === 'Enter' && $('memAddSave')) $('memAddSave').click();
    });
    if ($('memList')) $('memList').addEventListener('click', e => {
      const b = e.target.closest('[data-memdel]');
      if (!b) return;
      if (memDel(b.dataset.memdel)) showBubble('忘掉这条了', 1200);
    });
    if ($('cfgTest')) $('cfgTest').addEventListener('click', () => {
      const v = readCfg();
      if (!v.base || !v.model || !(v.key || keySaved)) { showBubble('三项都填了才能测', 2000); return; }
      const a = api();
      if (!a || typeof a.chat !== 'function') { showBubble('这个版本没带聊天接口', 2400); return; }
      showBubble('测一下…', 1400);
      Promise.resolve(a.chat([{ role: 'user', content: '只回两个字：你好' }], v))
        .then(r => {
          if (r && r.ok) showBubble('通了：' + String(r.text).slice(0, 24), 3200);
          else showBubble('没通：' + ((r && r.err) || '未知'), 3600);
        })
        .catch(e => showBubble('没通：' + e, 3000));
    });

    chatRender();
  }

  /* ================= 面板交互 ================= */
  function bindUI() {
    bindDeskTools();
    document.querySelectorAll('.tab').forEach(t => {
      t.addEventListener('click', () => {
        const a0 = api();
        if (a0 && a0.log) a0.log('tab-click ' + t.dataset.tab);
        goView(t.dataset.tab);
      });
    });

    $('calGrid').addEventListener('click', e => {
      const cell = e.target.closest('.day[data-d]');
      if (cell) { selectDay(cell.dataset.d); return; }
    });
    // 悬停信息浮层（原生轮询的穿透只认面板矩形，浮层 pointer-events:none 不影响）
    $('calGrid').addEventListener('mousemove', e => {
      const cell = e.target.closest('.day[data-d]');
      if (cell) showDayTip(cell.dataset.d, e.clientX, e.clientY);
      else hideDayTip();
    });
    $('calGrid').addEventListener('mouseleave', hideDayTip);

    $('ckToday').addEventListener('click', () => {
      const tasks = getTasks();
      const undone = tasks.filter(t => !taskDone(t, todayKey()));
      if (!undone.length) { showBubble('今天都打完了'); return; }
      snapshot();
      undone.forEach(t => { t.days = t.days || {}; t.days[todayKey()] = true; });
      DB.checkins = {};
      getTasks().forEach(x => Object.assign(DB.checkins, x.days));
      saveDB(); renderCheckin(); renderCalendar();
      petReact('done'); showBubble('今日 ' + undone.length + ' 项全部打卡');
    });
    $('ckNew').addEventListener('keydown', e => { if (e.key === 'Enter') addTask(); });
    $('ckNewBtn').addEventListener('click', addTask);
    $('ckTasks').addEventListener('click', e => {
      const del = e.target.closest('[data-delck]');
      if (del) { delTask(del.dataset.delck); return; }
      const b = e.target.closest('[data-cktask]');
      if (b) toggleCheckin(todayKey(), b.dataset.cktask);
    });

    $('diAdd').addEventListener('click', addDayTodo);
    $('diText').addEventListener('keydown', e => { if (e.key === 'Enter') addDayTodo(); });
    $('calDayInfo').addEventListener('click', e => {
      const dck = e.target.closest('[data-dick]');
      if (dck) { toggleCheckin(selectedDate, dck.dataset.dick); return; }
      // 日历里也能直接勾完成：以前这里只有「×」，等于只能删、不能做完
      const tck = e.target.closest('[data-ditck]');
      if (tck) {
        const t = DB.todos.find(x => x.id === tck.dataset.ditck);
        if (t) {
          snapshot();
          t.done = !t.done;
          if (t.done) { t.doneAt = Date.now(); mkApplyTodo(t); } else delete t.doneAt;
          saveDB(); renderCalendar(); renderTodo();
          if (t.done) {
            petReact('done');
            bumpAffinity(3, 'todo');
            setExp('开心兴奋', 1600);
            const allDone = DB.todos.filter(x => x.date === selectedDate).every(x => x.done);
            showBubble(allDone ? '这天的事都做完啦' : '完成一件', 1800);
          } else {
            showBubble('又标回没做完了', 1600);
          }
          renderSelectedDay();
          refreshHitRects();
        }
        return;
      }
      const b = e.target.closest('[data-dit]');
      if (!b) return;
      snapshot();
      DB.todos = DB.todos.filter(t => t.id !== b.dataset.dit);
      saveDB(); renderCalendar(); renderTodo();
      renderSelectedDay();
      refreshHitRects();
    });
    $('prevM').addEventListener('click', () => { calM--; if (calM < 0) { calM = 11; calY--; } renderCalendar(); });
    $('nextM').addEventListener('click', () => { calM++; if (calM > 11) { calM = 0; calY++; } renderCalendar(); });

    $('dueAdd').addEventListener('click', () => {
      const name = $('dueName').value.trim();
      const date = $('dueDate').value;
      if (!name || !date) { showBubble('名称和日期都要填'); return; }
      DB.dues.push({ id: uid(), name, date });
      $('dueName').value = ''; $('dueDate').value = '';
      saveDB(); renderDue(); renderCalendar();
    });

    $('dueList').addEventListener('click', e => {
      const b = e.target.closest('[data-del]');
      if (!b) return;
      DB.dues = DB.dues.filter(d => d.id !== b.dataset.del);
      saveDB(); renderDue(); renderCalendar();
    });

    $('dueChips').addEventListener('click', e => {
      const c = e.target.closest('[data-preset]');
      if (!c) return;
      DB.dues.push({ id: uid(), name: c.dataset.name, date: c.dataset.preset });
      saveDB(); renderDue(); renderCalendar();
    });

    /* v153：错题本——记一道、过一遍、删掉 */
    const mkAdd = $('mkAdd');
    if (mkAdd) mkAdd.addEventListener('click', () => {
      const text = $('mkText').value.trim();
      if (!text) { showBubble('先说错在哪'); return; }
      DB.mistakes.push({ id: uid(), subject: $('mkSubject').value.trim().slice(0, 12) || '未分类',
                         text: text.slice(0, 200), why: '', stage: 0, hits: 0,
                         at: new Date().toISOString(), next: PURE.mistakeNext(0, todayKey()) });
      $('mkText').value = ''; $('mkSubject').value = '';
      saveDB(); renderMistake();
      showBubble('记进错题本了');
    });
    const mkList = $('mkList');
    if (mkList) mkList.addEventListener('click', e => {
      const rv = e.target.closest('[data-mkrev]');
      if (rv) {
        const m = DB.mistakes.find(x => x.id === rv.dataset.mkrev);
        if (!m) return;
        const r = PURE.mistakeReview(m, todayKey());
        m.stage = r.stage; m.hits = (m.hits || 0) + 1; m.lastAt = new Date().toISOString();
        if (r.done) { m.archived = true; m.next = ''; } else { m.next = r.next; }
        saveDB(); renderMistake();
        showBubble(r.done ? '这道记住了' : (r.gap + ' 天后再过一遍'));
        return;
      }
      const del = e.target.closest('[data-mkdel]');
      if (!del) return;
      DB.mistakes = DB.mistakes.filter(x => x.id !== del.dataset.mkdel);
      saveDB(); renderMistake();
    });

    bindTodoForms();

    const tdc = $('tdClearDone');
    if (tdc) tdc.addEventListener('click', () => clearDone());

    $('todoList').addEventListener('submit', e => {
      const form = e.target.closest('[data-entry-form]');
      if (!form) return;
      e.preventDefault();
      const input = form.querySelector('[data-entry-input]');
      const text = String((input && input.value) || '').trim().slice(0, 120);
      const t = DB.todos.find(x => x.id === form.dataset.entryForm);
      if (!text || !t) return;
      if (!Array.isArray(t.entries)) t.entries = [];
      const d = new Date();
      const at = pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' '
        + pad(d.getHours()) + ':' + pad(d.getMinutes());
      snapshot();
      t.entries.push({ id: 'te-' + uid(), text, done: false, at,
                       createdAt: Date.now() });
      t.rev = Number(t.rev || 0) + 1;
      expandedTodoIds.add(t.id);
      saveDB();
      renderTodo();
    });

    $('todoList').addEventListener('click', e => {
      const expand = e.target.closest('[data-expand]');
      if (expand) {
        const id = expand.dataset.expand;
        if (expandedTodoIds.has(id)) expandedTodoIds.delete(id);
        else expandedTodoIds.add(id);
        renderTodo();
        return;
      }
      const entryDel = e.target.closest('[data-entry-del]');
      if (entryDel) {
        const panel = entryDel.closest('[data-entry-panel]');
        const t = panel && DB.todos.find(x => x.id === panel.dataset.entryPanel);
        if (t && Array.isArray(t.entries)) {
          snapshot();
          t.entries = t.entries.filter(x => x.id !== entryDel.dataset.entryDel);
          t.rev = Number(t.rev || 0) + 1;
          saveDB();
          renderTodo();
        }
        return;
      }
      const entryToggle = e.target.closest('[data-entry-toggle]');
      if (entryToggle) {
        const panel = entryToggle.closest('[data-entry-panel]');
        const t = panel && DB.todos.find(x => x.id === panel.dataset.entryPanel);
        const entry = t && Array.isArray(t.entries)
          && t.entries.find(x => x.id === entryToggle.dataset.entryToggle);
        if (entry) {
          snapshot();
          entry.done = !entry.done;
          entry.doneAt = entry.done ? Date.now() : 0;
          t.rev = Number(t.rev || 0) + 1;
          saveDB();
          renderTodo();
        }
        return;
      }
      const schedule = e.target.closest('[data-todo-schedule]');
      if (schedule) {
        editTodoSchedule($('mainTodoForm'), DB.todos.find(t => t.id === schedule.dataset.todoSchedule));
        return;
      }
      const ck = e.target.closest('[data-ck]');
      if (ck) {
        const t = DB.todos.find(x => x.id === ck.dataset.ck);
        if (t) {
          snapshot();
          t.done = !t.done;
          if (t.done) mkApplyTodo(t);
          saveDB(); renderTodo(); renderCalendar();
          if (t.done) {
            petReact('done');
            bumpAffinity(3, 'todo');
            const all = DB.todos.length && DB.todos.every(x => x.done);
            showBubble(all ? '全部做完啦，厉害！' : '完成一件');
          }
        }
        return;
      }
      const del = e.target.closest('[data-tdel]');
      if (del) {
        snapshot();
      DB.todos = DB.todos.filter(x => x.id !== del.dataset.tdel);
        saveDB(); renderTodo(); renderCalendar();
      }
    });

    $('btnFold').addEventListener('click', () => toggleCollapse(true));
    $('miniClock').addEventListener('click', () => toggleCollapse(false));
    $('btnQuit').addEventListener('click', () => {
      const a = api();
      if (a && a.quit) a.quit(); else window.close();
    });
    $('btnPin').addEventListener('click', () => {
      DB.pin = !DB.pin; saveDB();
      applyPinUI();
      const a = api();
      if (a && a.set_top) a.set_top(DB.pin);
    });
    applyPinUI();

    // 角色大小：＋ / －（透明模式下靠原生层代点，见 main.py）
    const zi = $('btnZoomIn'), zo = $('btnZoomOut');
    if (zi) zi.addEventListener('click', () => window.__zoom(1));
    if (zo) zo.addEventListener('click', () => window.__zoom(-1));

    // 一次性把各控件的坐标写进日志，方便原生层/排查时核对
    setTimeout(() => {
      const a = api();
      if (!a || !a.log) return;
      const list = [];
      document.querySelectorAll('#panel, .wb, .tab, #miniClock').forEach(el => {
        const r = el.getBoundingClientRect();
        list.push((el.id || el.className) + ':' + Math.round(r.left) + ',' + Math.round(r.top)
          + ',' + Math.round(r.width) + 'x' + Math.round(r.height));
      });
      a.log('layout ' + list.join(' | '));
    }, 1500);

    // 双击角色已取消（鱼汤要求）：展开/收起只用窗口上的 ‹ 和小胶囊按钮。

    // Esc 收起面板
    window.addEventListener('keydown', e => {
      if (e.key === 'Escape' && !collapsed) toggleCollapse(true);
    });
  }

  let collapsed = false;
  function toggleCollapse(force) {
    const wasCollapsed = collapsed;
    collapsed = (typeof force === 'boolean') ? force : !collapsed;
    DB.collapsed = collapsed;
    saveDB();
    applyCollapse();
    // 点时间从小窗展开后，如果当前就在聊天页，立即清未读红点并刷新聊天内容
    if (wasCollapsed && !collapsed && chatViewingNow()) {
      chatMarkRead(true);
      chatRender();
    }
  }
  function applyCollapse() {
    document.body.classList.toggle('collapsed', collapsed);
    const dt = $('deskTools');
    if (dt) { dt.hidden = collapsed; setTimeout(placeDeskTools, 120); }
    $('miniClock').hidden = !collapsed;
    const tbtn = $('todayBtn');
    if (tbtn) tbtn.hidden = !collapsed;
    const wbtn = $('weekBtn');
    if (wbtn) wbtn.hidden = !collapsed;
    if (!collapsed) {
      const pop = $('todayPop');
      if (pop) pop.hidden = true;
      const wp = $('weekPop');
      if (wp) wp.hidden = true;
      const rc = $('miniRecall');
      if (rc) rc.hidden = true;
    }
    const up = $('usagePop');
    if (up) up.hidden = true;          // v235：切模式时收起消费记录浮层，避免位置错乱
    const bar = $('miniBar');
    if (bar) { bar.hidden = !collapsed; bar.classList.toggle('on', collapsed); }
    setTimeout(syncMiniBarH, 30);
    const mc = $('miniChat');
    if (mc) {                                          // 小窗才有那颗气泡
      mc.classList.toggle('on', collapsed);
      mc.classList.remove('open');                     // 每次收起都回到气泡态
    }
    $('btnFold').title = collapsed ? '展开面板' : '收起面板';
    const a = api();
    if (a && a.set_mode) a.set_mode(collapsed ? 'mini' : 'full');
    // 窗口尺寸变化后重新贴合角色
    [40, 140, 320, 600].forEach(ms => setTimeout(fitPet, ms));
    // v235：切模式那一瞬间的矩形是中间态，别拿它重建窗口区域（角色会被裁掉，看起来像消失）
    setTimeout(refreshHitRects, 180);
    setTimeout(refreshHitRects, 650);
    renderFxFloat();
    if (typeof renderFxEnd === 'function') renderFxEnd();
  }

  /* ================= 启动 ================= */
  /* ---- v130：独立聊天窗口的启动 ----
     不载 Live2D、不跑时钟/调度/天气轮询：这个窗口只负责聊天，数据跟桌宠共用一份。
     DOM 全部保留（很多函数会顺手摸一下按钮），只是 CSS 把桌宠那半收起来。 */
  function loadNativeForChat() {
    const a = api();
    if (!a || typeof a.load_data !== 'function') { nativeDataReady = true; chatRender(); chatStoreBoot(); return; }
    Promise.resolve(a.load_data()).then(s => {
      // v196：与主窗同一规则——解析并应用成功才开放领域写入。
      if (s) {
        try { DB = normalizeDB(JSON.parse(s)); nativeDataReady = true; }
        catch (e) { nativeDataReady = false; }
        } else { nativeDataReady = false; }
        applyUiTheme();
        chatRender();
        chatStoreBoot();
      if (typeof cwBadges === 'function') { cwBadges(); if (cwAt && cwAt !== 'chat') cwShow(cwAt); }
      /* 桌宠那边启动时会把明文 key 搬进凭据并清空 cfg.key，这里必须问一次
         「密钥是不是已经存好了」，否则明明配好了还会被判成没配。 */
      return refreshKeyState().then(() => chatRender());
    }).catch(() => { nativeDataReady = false; chatRender(); chatStoreBoot(); });
  }

  /* ---- 放大聊天窗：把「更多」那套设置也接过来（v131）----
     桌宠那边照旧留着，两处都能进；这边借抽屉里的 .sub 面板，铺满整个窗口再点。 */
  const CHAT_MORE_STAT = {
    mind: 'moreMindS', tasks: 'moreTaskS', files: 'moreFilesS',
    plugins: 'morePlugS', startup: 'moreAutoS', update: 'moreUpdS',
  };
  function chatMoreStats() {
    const list = $('cfgMoreList');
    if (!list) return;
    Object.keys(CHAT_MORE_STAT).forEach(k => {
      const src = $(CHAT_MORE_STAT[k]), dst = list.querySelector('[data-stat="' + k + '"]');
      const v = src ? String(src.textContent || '').trim() : '';
      if (dst && v) dst.textContent = v;
    });
  }
  function bindChatMore() {
    const body = $('moreBody'), app = $('app'), list = $('cfgMoreList');
    if (!body || !app) return;
    // .view 带 transform（切页动画），放在里面 fixed 只算那一小块 → 挪到 #app 底下才铺满窗口
    if (body.parentElement !== app) app.appendChild(body);
    body.hidden = true;
    if (list) list.addEventListener('click', e => {
      const b = e.target.closest('[data-sub]');
      if (!b) return;
      body.classList.add('host');
      subShow(b.getAttribute('data-sub'));
      chatMoreStats();
    });
    body.addEventListener('click', e => {
      if (!e.target.closest('[data-back]')) return;
      body.classList.remove('host');
      body.hidden = true;
      setTimeout(refreshHitRects, 30);
    });
    const cfgBtn = $('chatCfgBtn');
    if (cfgBtn) cfgBtn.addEventListener('click', () => setTimeout(chatMoreStats, 80));
  }

  /* ================= v156：独立聊天窗侧栏（B 批） =================
     宽窗常驻 208px 导航，窄窗（≤759px）收成抽屉；聊天页始终保留在原 DOM 里，
     只切可见性，所以草稿、滚动位置和正在生成的回复都不会被重建。
     学习三页（今天/待办/专注）在本窗只读，数据来自同一份 DB；
     课表/错题本/周复盘/记忆/任务/文件/插件复用「更多」里的 .sub 面板。 */
  let cwAt = 'chat', cwChatScroll = 0, cwSnap = null, cwToastTimer = 0;

  function cwApi() {
    const a = api();
    return a && typeof a.learn_snapshot === 'function' ? a : null;
  }
  /* 读永远走主窗的快照：两扇窗看到的是同一份已提交状态 */
  function cwFetch() {
    const a = cwApi();
    if (!a) { cwSnap = null; return Promise.resolve(null); }
    return Promise.resolve(a.learn_snapshot()).then(r => {
      if (r && r.ok !== false) {
        cwSnap = r;
        // 独立窗的 DB 只是只读镜像；同步过来，安排/开始这类本地定位才能找到刚在聊天窗新建的条目。
        if (CHAT_ONLY && Array.isArray(r.todos)) DB.todos = r.todos.map(t => Object.assign({}, t));
      }
      return r;
    }).catch(() => null);
  }
  /* 周复盘画在「更多」的 .sub 里，用的是 DB.focus / DB.todos 那套老函数；
     这边只借快照临时铺一下，画完马上还原，绝不让本窗把镜像写回存档 */
  function cwWeeklyPaint() {
    if (typeof renderWeekly !== 'function' || !cwSnap) return false;
    const of = DB.focus, ot = DB.todos;
    if (Array.isArray(cwSnap.weekRounds)) DB.focus = cwSnap.weekRounds.slice();
    if (Array.isArray(cwSnap.todos)) {
      DB.todos = cwSnap.todos.map(t => ({ id: t.id, text: t.text, done: !!t.done, date: t.date, at: t.at }));
    }
    try { renderWeekly(); } catch (e) { /* ignore */ } finally { DB.focus = of; DB.todos = ot; }
    return true;
  }
  function cwToast(msg, bad) {
    const el = $('cwToast');
    if (!el) return;
    el.textContent = String(msg || '');
    el.classList.toggle('bad', !!bad);
    el.hidden = false;
    clearTimeout(cwToastTimer);
    cwToastTimer = setTimeout(() => { el.hidden = true; }, bad ? 4200 : 2400);
  }
  /* 一次写入 = 一个操作 ID。重复点（双击、断网重试）带同一个 ID 就不会落两次 */
  let cwClosing = false;
  function cwApply(op) {
    const a = cwApi();
    if (!a || typeof a.learn_apply !== 'function') { cwToast('这个版本没带写入接口', true); return Promise.resolve(null); }
    if (cwClosing) { cwToast('窗口正在关闭，这次没有写入', true); return Promise.resolve(null); }
    op.win = 'chat';
    if (!op.op_id) op.op_id = 'cw:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    return Promise.resolve(a.learn_apply(op)).then(r => {
      if (r && r.ok) {
        cwToast(r.summary || '已保存');
        return cwFetch().then(() => { cwRenderAll(); return r; });
      }
      cwToast((r && (r.err || r.summary)) || '没保存成功', true);
      return r;
    }).catch(e => { cwToast('没保存成功：' + ((e && e.message) || e), true); return null; });
  }
  /* v182：今天 / 待办两页的渲染已交给 Vue（ChatPages.vue），这里只把
     快照整理成组件要的形状；按钮仍带 data-done / data-start / data-todo-schedule，
     点击走同一处业务分发。没有 Vue 时只提示，不再拼旧 HTML。 */
  function cwPageData(kind) {
    const s = cwSnap || {}, ds = (s.now && s.now.date) || todayKey();
    if (kind === 'today') {
      const ids = s.today || [];
      const list = (s.todos || []).filter(t => ids.indexOf(t.id) >= 0);
      // v211 / 总表 13.3：今天页只放今天待办与打卡；下一节课/截止由聊天气泡与
      // 专门的课表卡承载，不再作为今天列表头部数据下发。
      return {
        items: list.map(t => ({ id: t.id, text: t.text, when: t.when || '',
          od: (s.overdue || []).indexOf(t.id) >= 0 })),
        cks: (s.cks || []).map(x => ({ name: x.name, done: !!x.done })),
        sprints: (s.sprints || []).map(x => ({
          id: x.id, title: x.title, dayIndex: Number(x.dayIndex) || 0,
          totalDays: Number(x.totalDays) || 0, doneDays: Number(x.doneDays) || 0,
          streak: Number(x.streak) || 0, remainingDays: Number(x.remainingDays) || 0
        }))
      };
    }
    const all = (s.todos || []).filter(t => !t.done);
    const items = all.map(t => {
      const d = t.date || (t.at ? t.at.slice(0, 10) : '');
      const group = d && d < ds ? 'od' : (!d || d === ds ? 'td' : 'later');
      const when = [todoScheduleLabel(t.date || ''), t.at ? ('提醒 · ' + todoScheduleLabel(String(t.at).slice(0, 10))
        + ' ' + String(t.at).slice(11, 16)) : ''].filter(Boolean).join(' · ');
      return { id: t.id, text: t.text, when: when, od: group === 'od', group: group,
        entryTotal: Number(t.entryTotal) || (Array.isArray(t.entries) ? t.entries.length : 0),
        entryDone: Number(t.entryDone) || 0,
        entries: Array.isArray(t.entries) ? t.entries : [] };
    });
    return { items: items };
  }
  function cwRenderPage(kind) {
    const v = window.__cwPages;
    if (v && v.setState) {
      if (v.setState(kind, cwPageData(kind))) return;
    }
    const box = kind === 'today' ? $('cwTodayVue') : $('cwTodoVue');
    if (box) box.textContent = '这一页没载入 Vue 界面，重启一次看。';
  }
  function cwRenderToday() { cwRenderPage('today'); }
  function cwRenderTodo() { cwRenderPage('todo'); }
  let cwFxLeft = 0, cwFxSeenAt = 0;
  let cwFxSaved = '', cwFxBase = '', cwFxConflictOn = false, cwFxRev = 0;
  /* 每次输入推进草稿版本；每次提交单独记请求。旧回执只能更新它对应的那次提交，
     不能把等待期间新写的草稿改回去；服务端 rev 用来判断回执是否比别处保存更旧。 */
  let cwFxDraftRev = 0, cwFxSaveSeq = 0, cwFxPending = null;
  function cwFxPaintConflict() {
    const box = $('cwFxConflict');
    if (box) box.hidden = !cwFxConflictOn;
  }
  function cwFxSaveRecall(text) {
    const rc = $('cwFxRecall');
    const at = Number(rc && rc.dataset.at) || 0;
    if (!at) return Promise.resolve(null);
    const value = String(text || '').trim();
    const req = {
      id: 'fxr' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
      at: at, text: value, draftRev: cwFxDraftRev, baseRev: cwFxRev, seq: ++cwFxSaveSeq
    };
    cwFxPending = req;
    return cwApply({ op_id: 'fx:' + req.id, kind: 'focus_recall', at: at, text: value,
                    base_rev: req.baseRev }).then(r => {
      /* 提交发出后又有新提交或别的窗写入：这次回执已经过期，不能改当前草稿。 */
      if (req.seq < cwFxSaveSeq) {
        if (cwFxPending && cwFxPending.seq === req.seq) cwFxPending = null;
        return r;
      }
      if (cwFxPending && cwFxPending.seq !== req.seq) return r;
      cwFxPending = null;
      if (r && r.ok) {
        const serverRev = Number(r.rev) || 0;
        /* 比别处已保存版本更旧的回执：不能清冲突，也不能拿它当基线。 */
        /* 同修订号可能正是这次提交刚写下的；只有更小的服务端修订才算旧回执。
           没有修订号的旧存档才用冲突状态兜底。 */
        const stale = (serverRev && cwFxRev && serverRev < cwFxRev)
          || (cwFxConflictOn && !serverRev);
        if (!stale) {
          if (serverRev) cwFxRev = serverRev;
          cwFxSaved = value;
          cwFxBase = value;
          if (rc && Number(rc.dataset.at) === at) {
            if (cwFxDraftRev === req.draftRev && rc.value.trim() === value) {
              rc.value = value;
              rc.dataset.dirty = '0';
            } else {
              /* 提交后又输入了：保留正文、光标和 dirty，下一次还能保存 */
              rc.dataset.dirty = '1';
            }
          }
          cwFxConflictOn = false;
          cwFxPaintConflict();
        } else if (rc && Number(rc.dataset.at) === at) {
          rc.dataset.dirty = '1';
        }
      } else if (!r) {
        cwToast('回顾没保存成功，草稿还在', true);
      }
      return r;
    });
  }
  function cwFxResolveConflict(which) {
    const rc = $('cwFxRecall');
    if (!rc) return;
    if (which === 'remote') {
      /* 用户明确选对方：作废本窗还在等的那次旧回执，别让它再把已保存值改回去。 */
      if (cwFxPending) { cwFxSaveSeq++; cwFxPending = null; }
      rc.value = cwFxSaved;
      cwFxBase = cwFxSaved;
      rc.dataset.dirty = '0';
      cwFxConflictOn = false;
      cwFxPaintConflict();
      return;
    }
    cwFxSaveRecall(rc.value);
  }
  function cwRenderFocus() {
    const s = cwSnap || {}, ft = s.focusToday || {};
    const vp = window.__cwPages;
    if (vp && vp.setState) {
      vp.setState('focus', { rounds: Number(ft.rounds) || 0, mins: Number(ft.mins) || 0,
        week: Number(ft.week) || 0, roundsList: s.focusRounds || [] });
    }
    const live = $('cwFxNow'), f = s.focus;
    if (live) {
      live.hidden = !f;
      if (f) {
        cwFxLeft = Number(f.left) || 0;
        cwFxSeenAt = Date.now();
        if ($('cwFxNowText')) $('cwFxNowText').textContent = f.todo || (f.mode === 'break' ? '休息' : '自由专注');
        cwPaintLeft();
      }
    }
    /* 刚结束的那一轮：三选一 + 一句回顾，和桌宠里那张卡是同一件事 */
    const end = s.ended, card = $('cwFxEnd');
    if (card) {
      card.hidden = !end;
      if (end) {
        if ($('cwFxEndT')) $('cwFxEndT').textContent = '这轮 ' + (end.mins || 0) + ' 分钟，结束了';
        if ($('cwFxEndTask')) $('cwFxEndTask').textContent = end.todo ? '「' + end.todo + '」' : '自由专注';
        const rc = $('cwFxRecall');
        if (rc) {
          const same = rc.dataset.at === String(end.recAt);
          const dirty = rc.dataset.dirty === '1';
          const nextText = (end.recall === undefined || end.recall === null)
            ? cwFxSaved : String(end.recall);
          /* 同一轮别处保存了新正文时也刷新；本窗正在输入时保留草稿，
             但如果草稿起点和已保存正文分叉，就挂冲突条，失焦不直接覆盖。 */
          if (!same) {
            /* 换到新的一轮：上一轮的迟到回执作废。 */
            cwFxSaveSeq++;
            cwFxPending = null;
            rc.dataset.at = String(end.recAt);
            rc.value = nextText;
            rc.dataset.dirty = '0';
            cwFxSaved = nextText;
            cwFxBase = nextText;
            cwFxRev = Number(end.recRev) || 0;
            cwFxConflictOn = false;
          } else {
            const snapRev = Number(end.recRev) || 0;
            /* v186：回顾写入改走 Python 后，域推送是异步的，cwFetch 可能拿到比本窗
               刚保存的还旧的快照。这种旧快照不能把刚写下的草稿/已保存正文盖回去。 */
            const staleSnap = !!(snapRev && cwFxRev && snapRev < cwFxRev);
            if (!staleSnap) {
              cwFxSaved = nextText;
              cwFxRev = Math.max(cwFxRev, snapRev);
              if (!dirty) {
                rc.value = nextText;
                cwFxBase = nextText;
                cwFxConflictOn = false;
              } else if (nextText !== cwFxBase && nextText !== rc.value) {
                const own = cwFxPending && Number(cwFxPending.at) === Number(end.recAt)
                  && cwFxPending.text === nextText;
                if (!own) cwFxConflictOn = true;
              }
            }
          }
          cwFxPaintConflict();
        }
        const db = card.querySelector('[data-cwend="done"]');
        if (db) db.hidden = !(end.id && end.kind !== 'ck');
      } else {
        cwFxConflictOn = false;
        cwFxPaintConflict();
      }
    }
    if ($('cwFxNote')) $('cwFxNote').textContent = f
      ? '这一轮在桌宠那边计时，两边看的是同一轮。'
      : (end ? '选一个：完成、再来一轮，或先放着。' : '要开新的一轮，挑一条待办点「开始」。');
    /* 今天每一轮那段列表也搬到 Vue（上面对调用了 setState('focus')）。 */
  }
  function cwPaintLeft() {
    const el = $('cwFxNowLeft');
    if (!el) return;
    const n = Math.max(0, Math.round(cwFxLeft));
    const m = Math.floor(n / 60), sec = n % 60;
    el.textContent = (m < 10 ? '0' : '') + m + ':' + (sec < 10 ? '0' : '') + sec;
  }
  /* 每秒只改数字，每 15 秒回主窗对一次表：结束、暂停都能跟上 */
  function cwFocusTick() {
    if (cwAt !== 'focus') return;
    const f = cwSnap && cwSnap.focus;
    if (f) {
      const passed = Math.floor((Date.now() - cwFxSeenAt) / 1000);
      cwFxLeft = Math.max(0, (Number(f.left) || 0) - passed);
      cwPaintLeft();
      if (passed >= 15) cwFetch().then(() => { if (cwAt === 'focus') cwRenderFocus(); });
    }
  }
  function cwRenderAll() {
    if (cwAt === 'today') cwRenderToday();
    else if (cwAt === 'todo') cwRenderTodo();
    else if (cwAt === 'focus') cwRenderFocus();
    cwBadges();
    cwPaintNow();
    cwPaintChrome();
    // 周复盘挂在「更多」的 .sub 里，开着就顺手用新快照重画
    const wsub = document.querySelector('.sub[data-sub="weekly"]');
    if (wsub && wsub.getClientRects().length) cwWeeklyPaint();
  }
  function cwPaintNow() {
    const box = $('cwNow'), txt = $('cwNowText'), left = $('cwNowLeft');
    if (!box) return;
    const f = cwSnap && cwSnap.focus;
    box.hidden = !f;
    if (!f) return;
    if (txt) txt.textContent = f.todo || '自由专注';
    if (left) {
      const sec = Math.max(0, Number(f.left) || 0);
      left.textContent = Math.floor(sec / 60) + ':' + ('0' + (sec % 60)).slice(-2);
    }
  }
  /* v161：对话顶部的一行「下一步」+ 宽窗右侧的今日安排 */
  function cwPaintChrome() {
    const s = cwSnap || {};
    const f = s.focus;
    const st = $('chatStripText'), strip = $('chatStrip');
    if (strip) {
      let text = '';
      if (f) text = '正在专注 · ' + (f.todo || '自由专注') + ' · ' + Math.floor((Number(f.left) || 0) / 60)
        + ':' + ('0' + ((Number(f.left) || 0) % 60)).slice(-2);
      else if (s.due) text = s.due.name + ' · ' + (s.due.diff === 0 ? '今晚截止' : (s.due.diff + ' 天后'));
      else if (s.next) text = s.next.name + ' · ' + (s.next.meta || '');
      else {
        const open = (s.todos || []).filter(t => !t.done);
        text = open.length ? (open[0].text + (open[0].when ? ' · ' + open[0].when : '')) : '今天没有安排';
      }
      if (st) st.textContent = text;
    }
    const d = $('cwAsideDate'), c = $('cwAsideCourse'), list = $('cwAsideTodos');
    if (d) d.textContent = (s.now && s.now.date ? s.now.date.slice(5).replace('-', ' 月 ') + ' 日' : '—');
    if (c) {
      const nx = s.next;
      c.innerHTML = nx ? ('<b>' + esc(nx.name) + '</b><span>' + esc(nx.meta || '') + '</span>')
        : '<b>没有课</b><span>接下来 7 天</span>';
    }
    if (list) {
      const open = (s.todos || []).filter(t => !t.done);
      const seen = {};
      const top = [];
      (s.overdue || []).forEach(id => {
        const t = open.filter(x => x.id === id)[0];
        if (t && !seen[t.id]) { seen[t.id] = 1; top.push(t); }
      });
      open.forEach(t => { if (top.length < 4 && !seen[t.id]) { seen[t.id] = 1; top.push(t); } });
      list.innerHTML = top.length ? top.map(t => {
        const od = (s.overdue || []).indexOf(t.id) >= 0;
        return '<button type="button" class="cw-task' + (od ? ' due' : '') + '" data-todo="' + esc(t.id) + '">'
          + '<strong>' + esc(t.text) + '</strong><span>' + esc(od ? '已逾期' : (t.when || '')) + '</span></button>';
      }).join('') : '<div class="cw-aside-empty">今天没有待办</div>';
    }
  }
  function cwBadges() {
    const s = cwSnap || {};
    const nToday = (s.today || []).length;
    const nTodo = (s.todos || []).filter(t => !t.done).length;
    const set = (id, n) => {
      const el = $(id);
      if (el) { el.hidden = !n; el.textContent = n > 99 ? '99+' : n; }
    };
    set('cwBadgeToday', nToday);
    set('cwBadgeTodo', nTodo);
  }
  function cwRefreshFromMain() {
    return cwFetch().then(r => { cwRenderAll(); return r; });
  }
  window.cwSnapRefresh = cwRefreshFromMain;
  function cwShow(kind) {
    const pages = $('cwPages');
    const log = $('chatLog');
    if (kind === 'chat') {
      if (cwAt !== 'chat' && log) log.scrollTop = cwChatScroll;
      document.body.classList.remove('cw-page');
      if (pages) pages.hidden = true;
    } else {
      if (cwAt === 'chat' && log) cwChatScroll = log.scrollTop;
      document.body.classList.add('cw-page');
      if (pages) pages.hidden = false;
      document.querySelectorAll('#cwPages .cwpage').forEach(s => s.classList.toggle('on', s.dataset.cwp === kind));
      if ($('cwpTitle')) $('cwpTitle').textContent = kind === 'today' ? '今天' : (kind === 'todo' ? '待办' : '专注');
      /* 先用缓存画一遍避免空屏，再向主窗要最新快照重画 */
      cwRenderAll();
      cwFetch().then(() => { if (cwAt === kind) cwRenderAll(); });
    }
    cwAt = kind;
    document.querySelectorAll('#cwNav .cw-item').forEach(b => {
      b.classList.toggle('on', (kind !== 'chat') && b.dataset.cw === kind);
    });
    if (kind === 'chat') {
      document.querySelectorAll('#cwNav .cw-item').forEach(b => b.classList.toggle('on', b.dataset.cw === 'chat'));
    }
    cwBadges();
    setTimeout(refreshHitRects, 30);
  }

  // v211 / 总表 13.8：居中放大窗。URL 带 page 时打开即落到对应 cw 页；
  // 已开的窗口由后端 evaluate __bigGoto 切页。⤢ 按钮统一事件委托。
  window.__bigGoto = function (p) {
    try {
      if (p && p !== 'chat') cwShow(p);
      else cwShow('chat');
    } catch (e) { /* cw 尚未初始化时忽略 */ }
  };
  (function bootBigPage() {
    let p = null;
    try { p = new URLSearchParams(location.search).get('page'); } catch (e) { p = null; }
    if (!CHAT_ONLY || !p || p === 'chat') return;
    let tries = 0;
    const iv = setInterval(() => {
      tries += 1;
      if (typeof cwShow === 'function' && window.__cwPages) {
        clearInterval(iv);
        try { cwShow(p); } catch (e) { /* ignore */ }
      } else if (tries > 40) {
        clearInterval(iv);
      }
    }, 150);
  })();
  document.addEventListener('click', (e) => {
    const b = e.target && e.target.closest ? e.target.closest('[data-open-big]') : null;
    if (!b) return;
    try {
      const p = (typeof cwAt !== 'undefined' && cwAt && cwAt !== 'chat') ? cwAt : null;
      const api = window.pywebview && window.pywebview.api;
      if (api && api.open_big) api.open_big(p);
    } catch (err) { /* 原生桥未就绪时静默 */ }
  });

  function cwCloseDrawer() {
    const was = document.body.classList.contains('cw-navopen');
    document.body.classList.remove('cw-navopen');
    const sc = $('cwScrim');
    if (sc) sc.hidden = true;
    if (was) {
      const mb = $('cwMenuBtn');
      if (mb) setTimeout(() => { try { mb.focus(); } catch (e) { /* ignore */ } }, 0);
    }
    setTimeout(refreshHitRects, 30);
  }
  function cwOpenSub(key) {
    const body = $('moreBody');
    if (!body) return false;
    body.classList.add('host');
    body.hidden = false;
    subShow(key);
    chatMoreStats();
    cwCloseDrawer();
    if (key === 'weekly') {
      cwFetch().then(() => { cwWeeklyPaint(); });
    }
    setTimeout(refreshHitRects, 40);
    return true;
  }
  function cwOpenCfg(which) {
    const cfg = $('chatCfg');
    const openBtn = $('chatCfgBtn');
    if (!cfg) return false;
    if (cfg.hidden && openBtn) openBtn.click();
    const tab = cfg.querySelector('.cfg-nav [data-cg="' + which + '"]');
    if (tab) tab.click();
    cwCloseDrawer();
    return true;
  }
  function bindCwNav() {
    const nav = $('cwNav'), menuBtn = $('cwMenuBtn'), scrim = $('cwScrim');
    if (!nav) return;
    document.addEventListener('click', e => {
      if (e.target.closest('#chatStripBtn')) { cwShow('today'); return; }
      if (e.target.closest('#cwAsideAll')
          || e.target.closest('#cwAsideTodos [data-todo]')) { cwShow('todo'); return; }
      const conf = e.target.closest('#cwFxConflict [data-fxconflict]');
      if (conf) {
        cwFxResolveConflict(conf.getAttribute('data-fxconflict'));
        return;
      }
      const wend = e.target.closest('#cwFxEnd [data-cwend]');
      if (wend) {
        wend.disabled = true;
        cwApply({ kind: 'focus_decide', action: wend.getAttribute('data-cwend') })
          .then(() => { wend.disabled = false; });
        return;
      }
      const entryDel = e.target.closest('#cwPages [data-entry-del]');
      if (entryDel) {
        const panel = entryDel.closest('.cwp-sub');
        const form = panel && panel.querySelector('[data-entry-form]');
        if (form) {
          cwApply({ kind: 'todo_entry_delete', id: form.dataset.entryForm,
                     entry_id: entryDel.dataset.entryDel });
        }
        return;
      }
      const entryToggle = e.target.closest('#cwPages [data-entry-toggle]');
      if (entryToggle) {
        const panel = entryToggle.closest('.cwp-sub');
        const form = panel && panel.querySelector('[data-entry-form]');
        if (form) {
          cwApply({ kind: 'todo_entry_toggle', id: form.dataset.entryForm,
                     entry_id: entryToggle.dataset.entryToggle });
        }
        return;
      }
      const done = e.target.closest('#cwPages [data-done]');
      if (done) {
        done.disabled = true;
        cwApply({ kind: 'todo_done', id: done.getAttribute('data-done') });
        return;
      }
      const start = e.target.closest('#cwPages [data-start]');
      if (start) {
        start.disabled = true;
        cwApply({ kind: 'focus_start', id: start.getAttribute('data-start'), minutes: 25 })
          .then(() => { start.disabled = false; });
        return;
      }
      const schedule = e.target.closest('#cwPages [data-todo-schedule]');
      if (schedule) {
        editTodoSchedule($('cwTodoForm'), (cwSnap && cwSnap.todos || []).find(t => t.id === schedule.dataset.todoSchedule));
        return;
      }
      const sub = e.target.closest('#cwNav [data-sub]');
      if (sub) { cwOpenSub(sub.getAttribute('data-sub')); return; }
      const cfg = e.target.closest('#cwNav [data-cfg]');
      if (cfg) { cwOpenCfg(cfg.getAttribute('data-cfg')); return; }
      const hist = e.target.closest('#cwNav [data-hist]');
      if (hist) {
        cwOpenCfg('tool');
        setTimeout(() => {
          const box = $('chatHistBox');
          if (box) { try { box.scrollIntoView({ block: 'start' }); } catch (err) { /* ignore */ } }
        }, 120);
        return;
      }
      const it = e.target.closest('#cwNav [data-cw]');
      if (it) {
        cwShow(it.getAttribute('data-cw'));
        if (window.innerWidth < 760) cwCloseDrawer();
      }
    });
    if (menuBtn) menuBtn.addEventListener('click', () => {
      const open = !document.body.classList.contains('cw-navopen');
      document.body.classList.toggle('cw-navopen', open);
      if (scrim) scrim.hidden = !open;
      setTimeout(refreshHitRects, 30);
    });
    if (scrim) scrim.addEventListener('click', cwCloseDrawer);
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && document.body.classList.contains('cw-navopen')) { e.preventDefault(); cwCloseDrawer(); }
    });
    const back = $('cwpBack');
    if (back) back.addEventListener('click', () => cwShow('chat'));
    document.addEventListener('submit', e => {
      const form = e.target.closest && e.target.closest('#cwPages [data-entry-form]');
      if (!form) return;
      e.preventDefault();
      const input = form.querySelector('[data-entry-input]');
      const text = String((input && input.value) || '').trim();
      if (!text) return;
      cwApply({ kind: 'todo_entry_add', id: form.dataset.entryForm, text }).then(r => {
        if (r && r.ok) form.reset();
      });
    });
    bindTodoForms();
    const rc = $('cwFxRecall');
    if (rc) {
      rc.addEventListener('input', () => { cwFxDraftRev++; rc.dataset.dirty = '1'; });
      rc.addEventListener('change', () => {
        const at = Number(rc.dataset.at) || 0;
        if (!at) return;
        if (cwFxConflictOn) {
          cwToast('另一扇窗刚保存了这条回顾，先用「保留我的」或「用对方的」确认', true);
          return;
        }
        if (rc.dataset.dirty === '1' && cwFxSaved !== cwFxBase && rc.value !== cwFxSaved) {
          cwFxConflictOn = true;
          cwFxPaintConflict();
          cwToast('另一扇窗刚保存了这条回顾，先用「保留我的」或「用对方的」确认', true);
          return;
        }
        cwFxSaveRecall(rc.value);
      });
      rc.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); rc.blur(); }
      });
    }
    /* 主窗保存回顾后由 Python 直接叫醒这边，避免只等 15 秒轮询 */
    window.__fxRemoteRecall = function (at, text, rev) {
      const next = String(text || '');
      const serverRev = Number(rev) || 0;
      /* 迟到的旧广播不能把已更新的值改回去。 */
      if (serverRev && cwFxRev && serverRev < cwFxRev) return Promise.resolve(false);
      /* 别的窗已经写入：本窗还在路上的提交（包括刚发出的 A）全部作废。 */
      cwFxSaveSeq++;
      cwFxPending = null;
      if (serverRev) cwFxRev = serverRev;
      cwFxSaved = next;
      if (cwSnap && cwSnap.ended && String(cwSnap.ended.recAt) === String(at)) {
        cwSnap.ended.recall = next;
        cwSnap.ended.recRev = serverRev || (Number(cwSnap.ended.recRev) || 0);
      }
      return cwFetch().then(() => {
        if (cwAt === 'focus') cwRenderFocus();
        return true;
      });
    };
    setInterval(cwFocusTick, 1000);
    cwShow('chat');
    cwFetch().then(() => { cwBadges(); cwPaintNow(); cwPaintChrome(); });
  }
  window.__cw = function (kind) { if (kind) cwShow(kind); return { at: cwAt, page: !!document.body.classList.contains('cw-page'),
    navOpen: document.body.classList.contains('cw-navopen'),
    chatScroll: ($('chatLog') || {}).scrollTop || 0 }; };
  window.__planCheck = function (card, rows, snap) { return planValidate(card, rows, snap || cwSnap || {}); };
  window.__cwSub = cwOpenSub;
  window.__cwSnap = function () { return cwSnap; };
  window.__cwRefresh = cwRefreshFromMain;

  function bootChatOnly() {
    document.body.classList.add('chatonly');
    applyUiTheme();
    let z = 1;
    try { z = Number(localStorage.getItem('whalepet.chatzoom')) || 1; } catch (e) { /* ignore */ }
    applyChatZoom(z);
    if ($('chatWho')) $('chatWho').textContent = '学习对话';
    if ($('chState')) $('chState').textContent = '本地学习记录可用';
    bindChat();
    bindChatWindowChrome();
    bindChatMore();
    bindCwNav();
    bindWeekly();
    bindCompanion();
    bindUsage();
    bindPersona();
    chatRender();
    chipsRefresh(); stRefresh();
    setInterval(() => { chipsRefresh(); stRefresh(); }, 30000);
    loadNativeForChat();
    refreshKeyState();
    // 两个窗口共用一份存档：另一边写完会触发 storage，这里只跟聊天记录
    window.addEventListener('storage', e => {
      if (!e || e.key !== KEY || !e.newValue) return;
      if (streamCtx) return;                 // 正在说话，别把半截回复顶掉
      try {
        const d = JSON.parse(e.newValue);
        if (d && Array.isArray(d.chat)) DB.chat = d.chat;
        if (d && Array.isArray(d.chatCut)) DB.chatCut = d.chatCut.slice(-500);
        if (d && Array.isArray(d.chatOld)) DB.chatOld = d.chatOld;
        if (d && typeof d.chatResetAt === 'string') DB.chatResetAt = d.chatResetAt;
        if (d && (Array.isArray(d.chat) || Array.isArray(d.chatOld))) {
          chatRender();
          if (typeof cwBadges === 'function') { cwBadges(); if (cwAt && cwAt !== 'chat') cwShow(cwAt); }
          if (typeof renderChatHist === 'function') renderChatHist();
        }
        if (d && d.chatCfg) syncChatCfgFromStore();
        if (d && d.uiTheme && d.uiTheme !== DB.uiTheme) {
          DB.uiTheme = d.uiTheme === 'dark' ? 'dark' : 'light';
          applyUiTheme();
        }
      } catch (err) { /* ignore */ }
    });
    window.addEventListener('focus', syncChatCfgFromStore);
    // 桥可能晚到：就绪后和 1.2 秒后各补一次
    window.addEventListener('pywebviewready', loadNativeForChat);
    setTimeout(() => { if (!nativeDataReady) loadNativeForChat(); }, 1200);
  }

  function boot() {
    if (CHAT_ONLY) { bootChatOnly(); return; }
    applyUiTheme();
    /* 导入面板原本挂在「更多 › 课表」那一小块里，而 .view 带 transform（切页动画），
       它在 CSS 里是 position:fixed 也只能铺满那一小块 → 窗口里只有 300 多像素宽。
       挪到 #app 下面，fixed 才真按整个窗口算。 */
    (function liftImport() {
      const p = $('csImport'), app = $('app');
      if (p && app && p.parentElement !== app) app.appendChild(p);
    })();
    initCal();
    tick(); setInterval(tick, 1000);
    missedCache = missedDays();
    affTick();                 // 跨天衰减：好几天没理它会掉好感
    moodTickFromNow();         // 心情按落盘时间补算回落（离开多久就淡多少）
    renderMood();
    renderCalendar(); renderDue(); renderTodo(); renderCheckin(); renderMistake();
    bindUI();
    bindSkins();
    bindActs();
    bindPetDrag();
    bindZoom();
    bindFocus();
    bindMore();
    bindImport();
    bindUpdate();
    bindChat();
    bindChatWindowChrome();
    bindMini();
    bindToday();
    bindRoleMenu();
    bindNextUp();
    bindWeek();
    bindWeekly();
    bindCompanion();
    bindUsage();
    renderToday();
    chipsRefresh(); stRefresh();
    setInterval(chipsRefresh, 60000);
    startReminderWatch();
    document.addEventListener('click', markInteract, { once: false });
    // 独立窗口里聊的话要能看见：它写盘后 localStorage 变了，这里跟着刷聊天记录
    window.addEventListener('storage', e => {
      if (!e || e.key !== KEY || !e.newValue || streamCtx) return;
      try {
        const d = JSON.parse(e.newValue);
        if (d && Array.isArray(d.chat)) DB.chat = d.chat;
        if (d && Array.isArray(d.chatCut)) DB.chatCut = d.chatCut.slice(-500);
        if (d && Array.isArray(d.chatOld)) DB.chatOld = d.chatOld;
        if (d && typeof d.chatResetAt === 'string') DB.chatResetAt = d.chatResetAt;
        if (d && (Array.isArray(d.chat) || Array.isArray(d.chatOld))) {
          chatRender();
          if (typeof cwBadges === 'function') { cwBadges(); if (cwAt && cwAt !== 'chat') cwShow(cwAt); }
          if (typeof renderChatHist === 'function') renderChatHist();
        }
        if (d && d.chatCfg) syncChatCfgFromStore();
        if (d && d.uiTheme && d.uiTheme !== DB.uiTheme) {
          DB.uiTheme = d.uiTheme === 'dark' ? 'dark' : 'light';
          applyUiTheme();
        }
      } catch (err) { /* ignore */ }
    });
    window.addEventListener('focus', syncChatCfgFromStore);
    // 桥可能还没就绪：先试一次，再挂 pywebviewready，必要时补两次延时兜底
    migrateChatKey();
    window.addEventListener('pywebviewready', migrateChatKey);
    setTimeout(migrateChatKey, 1500);
    setTimeout(migrateChatKey, 4000);
    // 久坐/上课/待办三条提醒 v119 起由调度器统一驱动（规则表 DB.sched）
    // 种子放在 __schedBoot 里，等原生数据读完再种，免得被 data.json 顶掉
    schedSeed();
    schedSeedReview();
    ensureMindTidyAuto();
    schedTick();
    setTimeout(() => { if (window.__mindBoot) window.__mindBoot(); }, 2500);
    setInterval(schedTick, 20000);
    setInterval(() => { renderDue(); }, 60000);
    // 心情每 10 分钟按真实时间回落一次；关心每 2 分钟探一次资格，
    // presence（全局键鼠空闲）每 60 秒刷一次，判断「人在不在电脑前」
    setInterval(() => { moodTickFromNow(); renderMood(); }, 10 * 60000);
    pollPresence(); setInterval(pollPresence, 60000);
    pollFg(); setInterval(pollFg, 45000);
    setInterval(careTick, 120000);
    setTimeout(() => { loadWeather(true); }, 2500);
    // 把「人在用」记下来：久坐提醒靠这个判断，而不是窗口开着的时长
    ['mousemove', 'mousedown', 'keydown', 'wheel'].forEach(ev =>
      window.addEventListener(ev, markActive, { passive: true }));

    if (window.Notification && Notification.permission === 'default') {
      try { Notification.requestPermission(); } catch (e) { /* ignore */ }
    }

    initPet().catch(err => {
      console.error(err);
      $('petArea').innerHTML = '<div style="color:#999;font-size:12px;padding:20px">模型加载失败：' + err.message + '</div>';
    });
    // 即使模型加载失败/卡住，面板矩形也要先报给原生穿透轮询
    refreshHitRects();
    setTimeout(refreshHitRects, 600);

    window.addEventListener('resize', () => { setTimeout(fitPet, 80); });
    watchHead();

    // 收起状态以 Python 侧为准：窗口尺寸是 main.py 按 state.json 建好的，
    // 页面只把样式切一致，避免「窗口是小的、面板却开着」这种半截状态。
    const applyCollapsed = v => {
      collapsed = !!v;
      DB.collapsed = collapsed;
      saveDB();
      applyCollapse();
    };

    // pywebview 的 api 对象不是页面一加载就有（桥要握手），
    // 直接读会拿到 null —— 之前收起状态没同步就是这个原因。
    const syncFromHost = a => {
      if (!a) {
        applyCollapsed(DB.collapsed);
        applyPinUI();
        return;
      }
      // 先读文件版数据；等它就绪后再同步 pin/折叠，避免用旧 DB 覆盖
      loadNativeData();
      // v241：页面已就绪，通知插件宿主触发 on_ready（每日首次打开运行 AI 签到）
      if (a.plugin_ready) {
        try { Promise.resolve(a.plugin_ready()).catch(() => {}); } catch (e) { /* ignore */ }
      }
      if (a.get_pin) {
        Promise.resolve(a.get_pin()).then(v => {
          DB.pin = v !== false;
          saveDB();
          applyPinUI();
          if (a.set_top) a.set_top(DB.pin);
        }).catch(() => { if (a.set_top) a.set_top(DB.pin !== false); });
      } else if (a.set_top) {
        a.set_top(DB.pin !== false);
      }
      if (a.get_collapsed) {
        Promise.resolve(a.get_collapsed()).then(applyCollapsed)
          .catch(() => applyCollapsed(DB.collapsed));
      } else {
        applyCollapsed(DB.collapsed);
      }
    };

    let tries = 40;                       // 最多等 4 秒
    const waitApi = () => {
      const a0 = api();
      if (a0 || tries-- <= 0) return syncFromHost(a0);
      setTimeout(waitApi, 100);
    };
    waitApi();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();

