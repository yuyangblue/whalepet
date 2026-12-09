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

  function wantsTools(text) {
    return TOOL_INTENT.test(String(text == null ? '' : text));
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

  return {
    TOOL_INTENT: TOOL_INTENT, wantsTools: wantsTools,
    FG_SELF: FG_SELF, FG_RULES: FG_RULES, fgKindOf: fgKindOf, isFun: isFun,
    bigrams: bigrams, scoreLines: scoreLines, recallLines: recallLines,
    vtuple: vtuple, cmpVer: cmpVer, isNewer: isNewer,
    trimText: trimText, fmtSize: fmtSize
  };
});
