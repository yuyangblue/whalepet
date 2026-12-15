/* 纯函数层（v126）：不碰 DOM、不碰 DB、不碰 pywebview。
   页面上挂到 window.WP_PURE，Node 里 module.exports —— 同一份代码两边都能跑，
   单测直接拿它验意图判定、前台映射、编年史打分、版本比较。 */
(function (root, factory) {
  var m = factory();
  if (typeof module === 'object' && module.exports) module.exports = m;
  else root.WP_PURE = m;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  /* 只有真要动手的话才进 Agent 循环。 */
  var TOOL_INTENT = /待办|提醒|记下|记一下|记到|帮我记|打卡|专注|倒数|日程|课表|加一条|加个|删掉|搜一下|搜搜|搜索|帮我查|查一下|读一下|读读|读给|念一遍|写个|写一个|写进|写到|记进|笔记|打开|列一下|目录|文件|目标|进度|定个|每天早上|每天晚上|每周|几点|有哪些|都有哪些/;

  /* v161：本地意图。先排否定和情绪，再认明确的读写动作；
     读写之外的复杂说法仍交给 wantsTools / 模型。 */
  /* v161 路由表：返回动作级的确定意图。
     ctx 可带 {snapshotFailed, selectedId, candidates, twoMatching}，
     用来区分「同名两条」「没选中」「读不到」这些只靠文字看不出的情况。 */
  function intentOf(text, ctx) {
    var t = String(text == null ? '' : text).replace(/\s+/g, '');
    var c = ctx || {};
    if (!t) return 'plain_chat';
    if (c.snapshotFailed) return 'read_unavailable';
    /* 只看不写，优先级最高 */
    if (/不用保存|别保存|不保存|不用记|先帮我看看|只是看看|只看看/.test(t)) return 'read_only';
    /* 否定与情绪：先接住人，不调工具 */
    if (/(不想|不用|不要|别).{0,10}(打卡|待办|安排|工具|记)/.test(t)) return 'plain_chat';
    if (/(好累|太累|累了|烦死|难受|陪我聊|聊两句|聊会儿|随便聊|夸夸我)/.test(t)) return 'plain_chat';
    if (/(复盘|总结|周报)/.test(t) && /(本周|这周|一周|一下|怎么样|进展)/.test(t)) return 'read_week';
    if (/(安排|排一下|排个).{0,8}(今晚|晚上)|今晚.{0,6}(安排|怎么排)/.test(t)) return 'plan_draft';
    if (/错题|出.{0,3}题|刷题/.test(t)) return 'read_mistakes';
    if (/下一?节|接下来.{0,4}课|什么课|哪节课/.test(t)) return 'read_next_course';
    if (/待办|任务清单/.test(t) && /(看|查|有什么|哪些|列出|多少)/.test(t)) return 'read_todos';
    if (/(今天|今日).{0,8}(做什么|干什么|干嘛|安排|有什么|要做什么)|今天该干什么/.test(t)) return 'read_today';
    /* 记为待办 / 提醒我（写草案，不直接落库） */
    if (/(记|加|写|存).{0,8}(待办|提醒)|提醒我|待办.{0,6}(加|记)/.test(t)) return 'propose_todo';
    /* 专注 */
    if (/(一起|陪我).{0,4}(写|做|学)|先做|开始.{0,8}(分钟|专注)|专注.{0,8}(分钟|开始)|写实验/.test(t)) {
      if (/刚才那(个|项)|就刚才/.test(t)) return 'propose_focus';
      if (c.selectedId) return 'propose_focus';
      if (/就它|就这个|它吧/.test(t)) return 'clarify_candidate';
      return 'select_then_propose_focus';
    }
    /* 改期 */
    if (/(移|改|推|挪|放).{0,8}(今天|明天|后天|下周|周[一二三四五六日天])/.test(t)) {
      if (/刚才那(个|项)/.test(t) || c.selectedId) return 'propose_reschedule';
      if (c.twoMatching || (c.candidates || 0) > 1) return 'clarify_candidate';
      return 'propose_reschedule';
    }
    if (/待办|任务清单|有什么要做|哪些要做/.test(t) && !/(放|改|移|推|挪)到/.test(t)) return 'read_todos';
    return wantsTools(t) ? 'propose_todo' : 'plain_chat';
  }
  function wantsTools(text) {
    return TOOL_INTENT.test(String(text == null ? '' : text));
  }

  /* v178：明确记忆请求先走本地，不依赖模型 Key。
     add=记住…，update=把…改成…，delete=忘掉…，ignore=不用记…。
     只认句首的动作，避免把转述或问句当成写入。 */
  function memoryIntentOf(text) {
    var t = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    if (!t) return null;
    if (/^(不用记|别记|不要记|不用保存|别保存|先别记|忘了这条|忘掉这条)/.test(t)) return { action: 'ignore' };
    var up = /^把(.{1,40}?)(?:改成|改为|换成)(.{1,40})$/.exec(t);
    if (up) return { action: 'update', from: up[1].trim(), to: up[2].trim() };
    var del = /^(?:忘掉|忘了|删掉记忆|删掉)[：:，,\s]*(.+)$/.exec(t);
    if (del) return { action: 'delete', keyword: del[1].trim() };
    var add = /^(?:请|帮我|麻烦)?(?:记住|记一下|记下|记下来|帮我记住|别忘了)[：:，,\s]*(.+)$/.exec(t);
    if (add && add[1].trim()) return { action: 'add', text: add[1].trim() };
    return null;
  }

  var FG_SELF = '鲸鱼娘.exe';
  var FG_RULES = [
    ['写代码', ['code.exe', 'cursor.exe', 'pycharm64.exe', 'idea64.exe', 'clion64.exe',
      'rider64.exe', 'devenv.exe', 'sublime_text.exe', 'notepad++.exe', 'studio64.exe',
      'vscodium.exe', 'goland64.exe', 'webstorm64.exe']],
    ['刷浏览器', ['chrome.exe', 'msedge.exe', 'firefox.exe', 'brave.exe', 'opera.exe',
      'vivaldi.exe', '360se.exe', 'qqbrowser.exe']],
    ['敲命令行', ['windowsterminal.exe', 'wt.exe', 'cmd.exe', 'powershell.exe', 'pwsh.exe',
      'conhost.exe', 'mintty.exe', 'putty.exe']],
    ['学习', ['obsidian.exe', 'typora.exe', 'zotero.exe', 'anki.exe', 'notion.exe',
      'joplin.exe', 'xmind.exe', 'acrord32.exe', 'acrobat.exe', 'sumatrapdf.exe']],
    ['写文档', ['winword.exe', 'excel.exe', 'powerpnt.exe', 'wps.exe', 'et.exe', 'wpp.exe',
      'onenote.exe', 'pdfelement.exe']],
    ['聊天', ['wechat.exe', 'weixin.exe', 'qq.exe', 'telegram.exe', 'discord.exe',
      'feishu.exe', 'lark.exe', 'dingtalk.exe', 'wxwork.exe']],
    ['看视频听歌', ['potplayermini64.exe', 'potplayermini.exe', 'vlc.exe', 'mpc-hc64.exe',
      'bilibili.exe', 'cloudmusic.exe', 'qqmusic.exe', 'spotify.exe', 'foobar2000.exe']],
    ['打游戏', ['steam.exe', 'steamwebhelper.exe', 'epicgameslauncher.exe', 'battle.net.exe',
      'genshinimpact.exe', 'yuanshen.exe', 'starrail.exe', 'cs2.exe', 'valorant-win64-shipping.exe',
      'league of legends.exe', 'dota2.exe', 'overwatch.exe', 'r5apex.exe', 'eldenring.exe',
      'hades.exe', 'terraria.exe', 'dontstarve_steam.exe']]
  ];
  var FUN_KINDS = ['打游戏', '看视频听歌'];

  function fgKindOf(exe) {
    var e = String(exe == null ? '' : exe).toLowerCase();
    if (!e) return '';
    if (e === FG_SELF) return '桌宠自己';
    for (var i = 0; i < FG_RULES.length; i++) {
      if (FG_RULES[i][1].indexOf(e) >= 0) return FG_RULES[i][0];
    }
    return '';
  }

  function isFun(kind) { return FUN_KINDS.indexOf(String(kind || '')) >= 0; }

  /* 中文 bigram 打分：编年史召回用，够用且不依赖分词 */
  function bigrams(q) {
    var s = String(q == null ? '' : q).replace(/\s+/g, '');
    var out = [];
    for (var i = 0; i < s.length - 1; i++) out.push(s.slice(i, i + 2));
    return out;
  }

  function scoreLines(query, lines) {
    var list = lines || [];
    var q = String(query == null ? '' : query).replace(/\s+/g, '');
    if (!q) return [];
    var grams = bigrams(q);
    if (!grams.length) grams = [q];            // 单字查询：直接按子串算，别一律返回空
    var out = [];
    for (var i = 0; i < list.length; i++) {
      var line = String(list[i] == null ? '' : list[i]);
      var s = 0;
      for (var k = 0; k < grams.length; k++) if (line.indexOf(grams[k]) >= 0) s += 1;
      if (s > 0) out.push({ line: line, s: s, i: i });
    }
    out.sort(function (a, b) { return b.s - a.s || b.i - a.i; });
    return out;
  }

  function recallLines(query, lines, n) {
    var list = lines || [];
    if (!list.length) return [];
    var q = String(query == null ? '' : query).replace(/\s+/g, '');
    if (!q) return list.slice(-1);
    return scoreLines(q, list).slice(0, n || 2).map(function (x) { return x.line; });
  }

  /* 版本号比较：v125 / V125 / 1.2.3 都按数字段比，缺位算 0 */
  function vtuple(v) {
    var m = String(v == null ? '' : v).match(/\d+/g) || [];
    return m.slice(0, 3).map(function (x) { return parseInt(x, 10); });
  }
  function cmpVer(a, b) {
    var x = vtuple(a), y = vtuple(b);
    for (var i = 0; i < 3; i++) {
      var p = x[i] || 0, q = y[i] || 0;
      if (p !== q) return p > q ? 1 : -1;
    }
    return 0;
  }
  function isNewer(remote, cur) { return cmpVer(remote, cur) > 0; }

  function trimText(s, n) {
    var t = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    var k = n || 26;
    return t.length > k ? t.slice(0, k) : t;
  }

  function fmtSize(bytes) {
    var n = Number(bytes) || 0;
    if (n <= 0) return '—';
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }

  /* 断网也能自己说一句：不猜、不编，只把今天还欠着的事摊开。
     输入全是本地已经有的状态（待办/课表/倒数日/专注/打卡），
     输出压在一句半以内，给「模型没回话」兜底用。 */
  function offlineBrief(ctx) {
    var c = ctx || {}, now = c.now || {};
    var today = String(now.date || ''), hm = String(now.hm || '23:59');
    var pend = (c.todos || []).filter(function (t) {
      return t && !t.done && (!t.date || String(t.date) <= today);
    });
    var names = pend.slice(0, 2).map(function (t) { return trimText(t.text, 8); }).filter(Boolean);
    var best = null;
    (c.courses || []).forEach(function (x) {
      if (!x || !x.start || Number(x.day) !== Number(now.dow)) return;
      if (String(x.start) < hm) return;
      if (!best || String(x.start) < String(best.start)) best = x;
    });
    var due = (c.dues || []).filter(function (d) {
      return d && d.date && String(d.date) <= String(now.tomorrow || today);
    });
    var parts = [];
    if (pend.length) {
      parts.push('还剩 ' + pend.length + ' 件' + (names.length ? '（' + names.join('、') + '）' : ''));
    }
    if (due.length) parts.push(trimText(due[0].name || '', 8) + ' 快到了');
    if (best) parts.push(String(best.start) + ' 有' + trimText(best.name || '', 10));
    if (!parts.length) {
      if (Number(c.focusMin) > 0) parts.push('专心了 ' + Number(c.focusMin) + ' 分钟，别的没欠');
      else parts.push('今天没欠什么');
    }
    if (Number(c.ckTotal) > 0) parts.push('打卡 ' + (Number(c.ckDone) || 0) + '/' + Number(c.ckTotal));
    /* 一句半以内：装不下的整段丢掉，别把「打卡 1/」这种半截话留在外面 */
    var out = '';
    parts.forEach(function (p) {
      var next = out ? out + '，' + p : p;
      if (next.length <= 46) out = next;
    });
    return out || String(parts[0] || '').slice(0, 45);
  }

  /* v151：把「今晚怎么排」算出来——纯函数，不碰模型也不写数据。
     输入今天的课表、还没做的待办、快到的截止；输出几个 45 分钟的学习块，
     撞上上课就往后挪，装不下就少排几块，绝不硬塞。确认前只是草案。 */
  function planEvening(ctx) {
    var c = ctx || {}, now = c.now || {};
    var today = String(now.date || '');
    var win = c.window || {};
    function toMin(s) {
      var p = String(s == null ? '' : s).split(':');
      if (p.length < 2) return -1;
      var h = parseInt(p[0], 10), m = parseInt(p[1], 10);
      if (isNaN(h) || isNaN(m)) return -1;
      return h * 60 + m;
    }
    function pad2(n) { return (n < 10 ? '0' : '') + n; }
    function toHm(n) { return pad2(Math.floor(n / 60)) + ':' + pad2(Math.round(n % 60)); }
    var from = toMin(win.from || '19:30'), to = toMin(win.to || '22:30');
    var nowMin = toMin(now.hm);
    var isToday = c.isToday !== false && (!c.date || c.date === today);
    if (isToday && nowMin >= 0 && nowMin > from) from = nowMin;   // 不把第一块排到过去
    if (from < 0 || to < 0 || to - from < 45) {
      var leftMin = (to >= 0 && from >= 0) ? Math.max(0, to - from) : 0;
      return { ok: false, needAdjust: true,
               reason: isToday && nowMin > toMin(win.from || '19:30')
                 ? '现在到 ' + toHm(to) + ' 只剩 ' + leftMin + ' 分钟，排不进一个 45 分钟；把结束时间往后调一点就行。'
                 : '这段时间太短，排不进一个 45 分钟',
               blocks: [], conflicts: [], window: { from: from >= 0 ? toHm(from) : '', to: to >= 0 ? toHm(to) : '' } };
    }
    var BLOCK = 45, GAP = 10, MAX = 4;
    /* 今天还剩的课：整段占住，块要绕开 */
    var busy = [];
    (c.courses || []).forEach(function (x) {
      if (!x || Number(x.day) !== Number(now.dow) || !x.start) return;
      var a = toMin(x.start);
      if (a < 0) return;
      var b = x.end ? toMin(x.end) : a + 95;
      if (b <= a) b = a + 95;
      if (b > from) busy.push({ a: a, b: b, name: x.name || '' });
    });
    /* 候选：到期的错题插最前面，其次过期待办，其次今天带提醒的，其次今天没提醒的 */
    var cands = [];
    var mk = (c.mistakes || []).filter(function (m) { return m && m.id; });
    if (mk.length) {
      var subs = [];
      mk.forEach(function (m) {
        var s = String(m.subject || '').trim();
        if (s && subs.indexOf(s) < 0) subs.push(s);
      });
      cands.push({ id: '', text: trimText('过错题 ' + mk.length + ' 道' + (subs.length ? '：' + subs.join('、') : ''), 24),
                   w: -1, date: today, mkIds: mk.map(function (m) { return m.id; }).slice(0, 8) });
    }
    (c.todos || []).forEach(function (t) {
      if (!t || t.done) return;
      var d = String(t.date || '');
      var overdue = d && d < today;
      var isToday = !d || d === today;
      if (!overdue && !isToday) return;
      cands.push({ id: t.id || '', text: trimText(t.text, 24),
                   w: overdue ? 0 : (t.at ? 1 : 2), date: d });
    });
    cands.sort(function (x, y) { return x.w - y.w || (x.date < y.date ? -1 : 1); });

    var blocks = [], used = {}, cur = from;
    while (cur + BLOCK <= to && blocks.length < MAX) {
      var hit = null;
      busy.forEach(function (b) {
        if (cur + BLOCK > b.a && cur < b.b) hit = b;
      });
      if (hit) { cur = hit.b + GAP; continue; }
      var pick = null;
      for (var i = 0; i < cands.length; i++) {
        if (!used[cands[i].text]) { pick = cands[i]; break; }
      }
      if (!pick) break;
      used[pick.text] = 1;
      blocks.push({ start: toHm(cur), end: toHm(cur + BLOCK), text: pick.text,
                    todo_id: pick.id || '', mistake_ids: pick.mkIds || null,
                    source: pick.w === -1 ? 'mistake' : (pick.w === 0 ? 'overdue' : 'today') });
      cur += BLOCK + GAP;
    }
    var conflicts = busy.filter(function (b) { return b.b > from && b.a < to; })
      .map(function (b) { return { name: b.name, start: toHm(b.a), end: toHm(b.b) }; });
    var spare = cands.filter(function (x) { return !used[x.text]; }).map(function (x) { return x.text; });
    return { ok: true, reason: blocks.length ? '' : (cands.length ? '时间被课和课间占满了' : '今天没有要补的事'),
             window: { from: toHm(from), to: toHm(to) },
             blocks: blocks, conflicts: conflicts, left: spare.slice(0, 4) };
  }

  /* v152：本周复盘。数字全部由本地记录算出来（专注、完成、打卡、每天分布），
     模型只在后面的「进展 / 下周建议」里写字，不许改数字。 */
  function weekDigest(ctx) {
    var c = ctx || {}, days = c.days || [];
    var focus = 0, rounds = 0, done = 0, hit = 0, all = 0, best = null;
    days.forEach(function (d) {
      var f = Number(d.focusMin) || 0;
      focus += f;
      rounds += Number(d.focusRounds) || 0;
      done += Number(d.done) || 0;
      hit += Number(d.ckDone) || 0;
      all += Number(d.ckTotal) || 0;
      if (f > 0 && (!best || f > (Number(best.focusMin) || 0))) best = d;
    });
    return {
      ok: true,
      weekStart: String(c.weekStart || ''),
      weekEnd: String(c.weekEnd || ''),
      focusMin: focus, focusRounds: rounds, done: done,
      checkin: { hit: hit, all: all, rate: all ? Math.round(hit / all * 100) : null },
      bestDay: best ? { date: best.date, focusMin: Number(best.focusMin) || 0 } : null,
      days: days, todos: c.todos || [], tasks: c.tasks || [], reviews: c.reviews || [],
      mistakes: { reviewed: Number((c.mistakes || {}).reviewed) || 0,
                  due: Number((c.mistakes || {}).due) || 0 },
      empty: !(focus || done || all)
    };
  }

  var WD_CN = ['', '一', '二', '三', '四', '五', '六', '日'];
  function weekMarkdown(d, extra) {
    d = d || {}; extra = extra || {};
    var md = [], ds = String(d.weekStart || ''), de = String(d.weekEnd || '');
    md.push('# 本周复盘（' + (ds ? ds.slice(5) : '') + ' ~ ' + (de ? de.slice(5) : '') + '）', '');
    md.push('## 数字', '');
    if (d.empty) {
      md.push('- 这周本地还没记下专注、待办或打卡，先过一周再来看', '');
    } else {
      md.push('- 专注 ' + d.focusMin + ' 分钟 / ' + d.focusRounds + ' 轮');
      md.push('- 完成待办 ' + d.done + ' 件');
      md.push('- 打卡 ' + (d.checkin ? (d.checkin.hit + '/' + d.checkin.all
        + (d.checkin.rate === null ? '' : '（' + d.checkin.rate + '%）')) : '0/0'));
      if (d.bestDay) md.push('- 最能坐住的一天：' + d.bestDay.date.slice(5) + '（' + d.bestDay.focusMin + ' 分钟）');
      md.push('');
    }
    if (ds) md.push('> 数字来自本地记录：' + ds + ' 至 ' + de + '，模型只写下面的进展和建议。', '');
    if ((d.days || []).length) {
      md.push('## 每天', '');
      md.push('| 日期 | 专注 | 完成 | 打卡 |');
      md.push('| --- | --- | --- | --- |');
      (d.days || []).forEach(function (x) {
        var dow = WD_CN[Number(x.dow) || 0] || '';
        md.push('| ' + String(x.date || '').slice(5) + ' 周' + dow + ' | '
          + (Number(x.focusMin) || 0) + ' 分钟 | ' + (Number(x.done) || 0) + ' 件 | '
          + (Number(x.ckDone) || 0) + '/' + (Number(x.ckTotal) || 0) + ' |');
      });
      md.push('');
    }
    if ((d.todos || []).length) {
      md.push('## 做完的事', '');
      (d.todos || []).slice(0, 20).forEach(function (t) {
        md.push('- ' + String(t.text || '') + (t.date ? '（' + String(t.date).slice(5) + '）' : ''));
      });
      md.push('');
    }
    if ((d.tasks || []).length) {
      md.push('## 打卡', '');
      (d.tasks || []).forEach(function (t) {
        md.push('- ' + String(t.name || '') + ' ' + (Number(t.hit) || 0) + '/' + (Number(t.all) || 0));
      });
      md.push('');
    }
    if (d.mistakes && (d.mistakes.reviewed || d.mistakes.due)) {
      md.push('## 错题', '');
      if (d.mistakes.reviewed) md.push('- 这周过了 ' + d.mistakes.reviewed + ' 道错题');
      if (d.mistakes.due) md.push('- 还有 ' + d.mistakes.due + ' 道到期没看');
      md.push('');
    }
    if (extra.progress) { md.push('## 这周的进展', '', String(extra.progress), ''); }
    if ((d.reviews || []).length) {
      md.push('## 回顾', '');
      (d.reviews || []).slice(-6).forEach(function (r) { md.push('- ' + String(r.text || '')); });
      md.push('');
    }
    if (extra.advice) { md.push('## 下周建议', '', String(extra.advice), ''); }
    return md.join('\n');
  }

  /* v153：错题本——间隔按 1/3/7/15/30 天往上滚，翻满五遍算记住 */
  var MISTAKE_GAP = [1, 3, 7, 15, 30];
  function p2(n) { return (n < 10 ? '0' : '') + n; }
  function dayAdd(day, n) {
    var p = String(day || '').split('-');
    var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    d.setDate(d.getDate() + (Number(n) || 0));
    return d.getFullYear() + '-' + p2(d.getMonth() + 1) + '-' + p2(d.getDate());
  }
  function mistakeStage(m) {
    return Math.max(0, Math.min(MISTAKE_GAP.length, Number(m && m.stage) || 0));
  }
  function mistakeNext(stage, from) {
    var s = Math.max(0, Math.min(MISTAKE_GAP.length - 1, Number(stage) || 0));
    return dayAdd(from, MISTAKE_GAP[s]);
  }
  /* 过一遍：stage 往前走一格；满五格就归档，不再排期 */
  function mistakeReview(m, day) {
    var s = mistakeStage(m) + 1;
    if (s >= MISTAKE_GAP.length) return { stage: s, next: '', done: true, gap: 0 };
    return { stage: s, next: mistakeNext(s, day), done: false, gap: MISTAKE_GAP[s] };
  }
  function mistakeDue(list, day) {
    var t = String(day || '');
    return (list || []).filter(function (m) {
      return m && !m.archived && String(m.next || '') && String(m.next) <= t;
    });
  }
  function mistakeStats(list, day) {
    var arr = (list || []).filter(Boolean);
    var learned = arr.filter(function (m) {
      return m.archived || mistakeStage(m) >= MISTAKE_GAP.length;
    }).length;
    return { total: arr.length, due: mistakeDue(arr, day).length,
             learned: learned, learning: arr.length - learned };
  }

  return {
    TOOL_INTENT: TOOL_INTENT, wantsTools: wantsTools, intentOf: intentOf,
    memoryIntentOf: memoryIntentOf,
    FG_SELF: FG_SELF, FG_RULES: FG_RULES, fgKindOf: fgKindOf, isFun: isFun,
    bigrams: bigrams, scoreLines: scoreLines, recallLines: recallLines,
    vtuple: vtuple, cmpVer: cmpVer, isNewer: isNewer,
    trimText: trimText, fmtSize: fmtSize, offlineBrief: offlineBrief,
    planEvening: planEvening, weekDigest: weekDigest, weekMarkdown: weekMarkdown,
    MISTAKE_GAP: MISTAKE_GAP, dayAdd: dayAdd, mistakeNext: mistakeNext,
    mistakeReview: mistakeReview, mistakeDue: mistakeDue, mistakeStats: mistakeStats
  };
});
