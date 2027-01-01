/* 学习平台「设置」页：覆盖式面板，读写 sidecar /api/settings/*。
   不侵入 study/main.js；通过拦截 #nav-settings 点击打开。 */
(function () {
  if (window.__studySettingsReady) return;
  window.__studySettingsReady = true;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function api(url, opt) {
    return window.fetch(url, opt).then(function (r) { return r.json(); });
  }
  function kb(n) {
    n = Number(n) || 0;
    return n > 1024 * 1024 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';
  }

  var panel = document.createElement('div');
  panel.id = 'studySettings';
  panel.hidden = true;
  panel.innerHTML =
    '<div class="ss-shell">' +
      '<header class="ss-top"><button type="button" class="ss-back" id="ssBack">‹ 返回手账</button><h2>设置</h2></header>' +
      '<div class="ss-body">' +
        '<section class="ss-card"><h3>模型与连接 <em>换模型 / 填 API Key</em></h3>' +
          '<div class="ss-model"><label>接口地址</label><input id="ssBase" placeholder="https://api.deepseek.com" />' +
          '<label>API Key <em id="ssKeyHint"></em></label><input id="ssKey" type="password" placeholder="sk-…" />' +
          '<label>模型</label><input id="ssModel" placeholder="deepseek-chat" />' +
          '<div class="ss-btns"><button type="button" id="ssModelSave">保存</button>' +
          '<button type="button" id="ssModelTest" class="ghostb">测一下</button>' +
          '<button type="button" id="ssModelClear" class="ghostb">清除密钥</button></div>' +
          '<p id="ssModelMsg" class="ss-msg"></p></div></section>' +
        '<section class="ss-card"><h3>陪伴节奏 <em>她多主动 + 免打扰</em></h3>' +
          '<div class="ss-mode" id="ssCompMode"><button type="button" data-cm="quiet" class="ss-mode-btn">安静</button>' +
          '<button type="button" data-cm="normal" class="ss-mode-btn">普通</button>' +
          '<button type="button" data-cm="active" class="ss-mode-btn">主动</button></div>' +
          '<div class="ss-files"><label>免打扰时段</label>' +
          '<div class="ss-times"><input type="time" id="ssQuietS" /><span>—</span><input type="time" id="ssQuietE" /></div>' +
          '<label class="ss-inline"><input type="checkbox" id="ssGreetM" /> 上线发早安</label>' +
          '<label class="ss-inline"><input type="checkbox" id="ssGreetN" /> 睡前发晚安</label></div></section>' +
        '<section class="ss-card"><h3>对话设置</h3>' +
          '<label class="ss-row"><span>思考模式 <em>让模型先想再答（部分模型支持）</em></span><input type="checkbox" id="ssThink" /></label>' +
          '<label class="ss-row"><span>自动压缩 <em>把旧对话压成摘要后再答</em></span><input type="checkbox" id="ssAutoComp" /></label>' +
          '<p class="ss-msg">上下文条数在聊天页顶部「共 N 条」查看。</p></section>' +
        '<section class="ss-card"><h3>休息提醒</h3>' +
          '<label class="ss-row"><span>久坐提醒 <em>久坐一段时间提醒起来走走</em></span><input type="checkbox" id="ssRSit" /></label>' +
          '<label class="ss-row"><span>深夜催睡 <em>23:00 之后提醒休息</em></span><input type="checkbox" id="ssRNight" /></label>' +
          '<label class="ss-row"><span>待机表演 <em>闲着时轮播小动作</em></span><input type="checkbox" id="ssRIdle" /></label>' +
          '<label class="ss-row"><span>显示天气 <em>小蓝单时钟下方显示天气</em></span><input type="checkbox" id="ssRWeather" /></label></section>' +
        '<section class="ss-card"><h3>权限设置 <em>哪些要请示、哪些免确认</em></h3>' +
          '<div class="ss-mode"><button type="button" data-mode="safe" class="ss-mode-btn">安全确认</button>' +
          '<button type="button" data-mode="all" class="ss-mode-btn">全部放行</button></div>' +
          '<p class="ss-warn" id="ssWarn" hidden></p><div class="ss-catalog" id="ssCatalog"></div></section>' +
        '<section class="ss-card"><h3>定时任务</h3><div id="ssSched" class="ss-list"></div></section>' +
        '<section class="ss-card"><h3>文件与搜索</h3>' +
          '<div class="ss-files"><label>允许搜索的目录（每行一个）</label>' +
          '<textarea id="ssRoots" rows="3" placeholder="C:\\Users\\你\\Documents"></textarea>' +
          '<label>SearXNG 地址</label><input id="ssSearx" placeholder="http://127.0.0.1:8080" />' +
          '<label>笔记库路径</label><input id="ssVault" placeholder="note_append 往这里写收件箱" />' +
          '<label class="ss-inline"><input type="checkbox" id="ssAutoWrite" /> 写文件不用问（默认每次询问）</label>' +
          '<label class="ss-inline"><input type="checkbox" id="ssDeepSeek" /> 优先 DeepSeek 搜索（失败回退 SearXNG/Bing/DDG）</label>' +
          '<button type="button" id="ssSaveFiles">保存</button></div>' +
          '<div class="ss-search"><input id="ssQ" placeholder="搜文件名…" /><button type="button" id="ssGo">搜索</button></div>' +
          '<div id="ssResults" class="ss-list"></div></section>' +
        '<section class="ss-card"><h3>备份与诊断 <em>打包保存 / 反馈问题</em></h3>' +
          '<div class="ss-btns"><button type="button" id="ssExport">全量导出</button>' +
          '<button type="button" id="ssDiag" class="ghostb">生成诊断包</button></div>' +
          '<p id="ssExportMsg" class="ss-msg"></p>' +
          '<div class="ss-btns"><button type="button" id="ssReveal" class="ghostb" hidden>打开所在文件夹</button></div></section>' +
        '<section class="ss-card"><h3>应用更新 <em>不重装、不丢数据</em></h3>' +
          '<div class="ss-row"><span>当前版本</span><b id="ssVer">0.1.0</b></div>' +
          '<div class="ss-files"><label>更新清单地址</label><input id="ssUpdUrl" placeholder="latest.json 地址" /></div>' +
          '<div class="ss-btns"><button type="button" id="ssUpdCheck" class="ghostb">检查更新</button>' +
          '<button type="button" id="ssUpdGo">一键更新</button></div>' +
          '<p id="ssUpdMsg" class="ss-msg"></p></section>' +
        '<section class="ss-card"><h3>其他</h3>' +
          '<label class="ss-row"><span>开机自启</span><input type="checkbox" id="ssAuto" /></label></section>' +
      '</div>' +
    '</div>';

  var style = document.createElement('style');
  style.textContent =
    '#studySettings{position:fixed;inset:0;z-index:80;display:flex;align-items:center;justify-content:center;' +
    'background:rgba(20,30,55,.28)}' +
    '#studySettings[hidden]{display:none}' +
    '.ss-shell{width:min(760px,94vw);height:min(90vh,820px);display:flex;flex-direction:column;' +
    'background:#f7f1e3;color:var(--ink,#3c4e75);border-radius:20px;' +
    'border:2px solid #efe3c9;box-shadow:0 20px 50px rgba(20,30,55,.35);overflow:hidden}' +
    '.ss-top{display:flex;align-items:center;gap:14px;padding:14px 20px;border-bottom:1px dashed rgba(120,110,80,.3)}' +
    '.ss-top h2{font-family:var(--font-display,inherit);font-size:20px;margin:0;color:var(--deep,#2c498b)}' +
    '.ss-back{border:1px solid rgba(40,106,132,.2);background:rgba(255,255,255,.7);color:#507184;border-radius:9px;padding:5px 12px;cursor:pointer;font:inherit;font-size:12px}' +
    '.ss-body{flex:1;overflow-y:auto;padding:16px 20px 24px;display:flex;flex-direction:column;gap:12px}' +
    '.ss-card{background:#fffdf7;border:1.5px solid rgba(210,190,160,.55);border-radius:14px;padding:12px 14px}' +
    '.ss-card h3{margin:0 0 10px;font-size:14px;color:var(--deep,#2c498b);display:flex;align-items:center;gap:8px}' +
    '.ss-card h3 em{font-style:normal;font-weight:400;font-size:11px;color:#8a93a8}' +
    '.ss-mode{display:flex;gap:8px;margin-bottom:8px}' +
    '.ss-mode-btn{flex:1;border:1.5px solid rgba(59,94,168,.2);background:#fff;border-radius:10px;padding:8px;cursor:pointer;font:inherit;font-size:12.5px;color:#4a5a7a}' +
    '.ss-mode-btn.on{background:linear-gradient(135deg,#6e8ad4,#3b5ea8);color:#fff;border-color:transparent}' +
    '.ss-warn{font-size:11px;color:#b65468;background:rgba(229,138,156,.12);border-radius:8px;padding:6px 9px;margin:0 0 8px}' +
    '.ss-catalog{display:flex;flex-direction:column;gap:4px}' +
    '.ss-cat-item{display:flex;align-items:center;justify-content:space-between;font-size:12.5px;padding:6px 8px;border-radius:8px;background:rgba(255,255,255,.6)}' +
    '.ss-list{display:flex;flex-direction:column;gap:6px}' +
    '.ss-li{font-size:12px;background:rgba(255,255,255,.7);border:1px solid rgba(59,94,168,.1);border-radius:9px;padding:7px 10px;display:flex;justify-content:space-between;gap:8px}' +
    '.ss-li small{color:#8a93a8;font-size:10.5px}' +
    '.ss-empty{font-size:11.5px;color:#8a93a8;padding:8px 2px}' +
    '.ss-files{display:flex;flex-direction:column;gap:6px}' +
    '.ss-files label{font-size:11.5px;color:#7a869c}' +
    '.ss-files textarea{border:1px solid rgba(40,106,132,.2);border-radius:9px;padding:8px;font:inherit;font-size:12px;resize:vertical}' +
    '.ss-files input:not([type=checkbox]){border:1px solid rgba(40,106,132,.2);border-radius:9px;padding:7px 10px;font:inherit;font-size:12px;margin-top:3px}' +
    '.ss-inline{flex-direction:row;align-items:center;gap:6px;font-size:12px}' +
    '.ss-files button{align-self:flex-end;border:0;border-radius:999px;padding:6px 16px;background:linear-gradient(135deg,#6e8ad4,#3b5ea8);color:#fff;cursor:pointer;font-size:12px}' +
    '.ss-search{display:flex;gap:8px;margin:10px 0 8px}' +
    '.ss-search input{flex:1;border:1px solid rgba(40,106,132,.2);border-radius:999px;padding:7px 12px;font:inherit;font-size:12px}' +
    '.ss-search button{border:0;border-radius:999px;padding:0 16px;background:linear-gradient(135deg,#6e8ad4,#3b5ea8);color:#fff;cursor:pointer;font-size:12px}' +
    '.ss-row{display:flex;align-items:center;justify-content:space-between;font-size:12.5px;padding:7px 2px;border-bottom:1px dashed rgba(120,110,80,.18)}' +
    '.ss-model{display:flex;flex-direction:column;gap:2px}' +
    '.ss-model label{font-size:11.5px;color:#7a869c;margin-top:6px}' +
    '.ss-model input{border:1px solid rgba(40,106,132,.2);border-radius:9px;padding:7px 10px;font:inherit;font-size:12px;margin-top:3px}' +
    '.ss-btns{display:flex;gap:8px;margin-top:10px}' +
    '.ss-btns button{border:0;border-radius:999px;padding:6px 14px;background:linear-gradient(135deg,#6e8ad4,#3b5ea8);color:#fff;cursor:pointer;font:inherit;font-size:12px}' +
    '.ss-btns button.ghostb{background:#fff;color:#4a5a7a;border:1px solid rgba(59,94,168,.25)}' +
    '.ss-msg{font-size:11.5px;color:#3b5ea8;min-height:14px;margin:6px 2px 0}' +
    '.ss-times{display:flex;gap:6px;align-items:center;margin-top:4px}' +
    '.ss-times input{flex:1;min-width:0}';

  function mount() {
    if (!document.body) { setTimeout(mount, 30); return; }
    document.body.appendChild(style);
    document.body.appendChild(panel);
    bind();
    initAuto();
    if ((location.search || '').indexOf('settings=1') >= 0) show();
  }

  function show() {
    panel.hidden = false;
    loadModel();
    loadCompanion();
    loadChatOpts();
    loadRest();
    loadApproval();
    loadSched();
    loadFiles();
    loadUpdate();
    var rest = document.getElementById('ssRest');
    if (rest) rest.checked = localStorage.getItem('whalepet.rest') === '1';
  }
  function hide() { panel.hidden = true; }

  function loadApproval() {
    api('/api/settings/approval').then(function (d) {
      if (!d || !d.ok) return;
      Array.prototype.forEach.call(document.querySelectorAll('.ss-mode-btn'), function (b) {
        b.classList.toggle('on', b.getAttribute('data-mode') === d.mode);
      });
      var warn = document.getElementById('ssWarn');
      if (warn) { warn.hidden = d.mode !== 'all'; warn.textContent = d.warning || ''; }
      var box = document.getElementById('ssCatalog');
      if (!box) return;
      box.innerHTML = (d.catalog || []).map(function (it) {
        return '<label class="ss-cat-item"><span>' + esc(it.label) + '</span>' +
          '<input type="checkbox" data-key="' + esc(it.key) + '"' + (it.on ? ' checked' : '') + ' /></label>';
      }).join('');
    }).catch(function () {});
  }

  function loadSched() {
    api('/api/settings/schedules').then(function (d) {
      var box = document.getElementById('ssSched');
      if (!box) return;
      var items = (d && d.items) || [];
      box.innerHTML = items.length ? items.map(function (r) {
        return '<div class="ss-li"><span>' + esc(r.title) + '<br><small>' + esc(r.when) + '</small></span>' +
          '<small>' + (r.enabled ? '启用' : '停用') + '</small></div>';
      }).join('') : '<div class="ss-empty">还没有定时任务。可以直接跟糯米说「每天晚上九点提醒我复盘」。</div>';
    }).catch(function () {});
  }

  function loadFiles() {
    api('/api/settings/files').then(function (d) {
      var c = (d && d.cfg) || null;
      if (!c) return;
      var ta = document.getElementById('ssRoots'); if (ta) ta.value = (c.roots || []).join('\n');
      var sx = document.getElementById('ssSearx'); if (sx) sx.value = c.searx || '';
      var vt = document.getElementById('ssVault'); if (vt) vt.value = c.vault || '';
      var aw = document.getElementById('ssAutoWrite'); if (aw) aw.checked = !!c.autoApprove;
      var ds = document.getElementById('ssDeepSeek'); if (ds) ds.checked = c.deepseekSearch !== false;
    }).catch(function () {});
  }

  function modelMsg(t) { var e = document.getElementById('ssModelMsg'); if (e) e.textContent = t || ''; }
  function loadModel() {
    api('/api/settings/model').then(function (d) {
      if (!d || !d.ok) return;
      var b = document.getElementById('ssBase'); if (b) b.value = d.base || '';
      var m = document.getElementById('ssModel'); if (m) m.value = d.model || '';
      var h = document.getElementById('ssKeyHint');
      if (h) h.textContent = d.keySet ? '（已设置，留空不改）' : '（未设置）';
    }).catch(function () {});
  }
  function saveModel() {
    var base = (document.getElementById('ssBase') || {}).value || '';
    var model = (document.getElementById('ssModel') || {}).value || '';
    var key = (document.getElementById('ssKey') || {}).value || '';
    var payload = { base: base, model: model };
    if (key) payload.key = key;
    api('/api/settings/model', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    }).then(function (d) {
      if (d && d.ok) { modelMsg('已保存'); var k = document.getElementById('ssKey'); if (k) k.value = ''; loadModel(); }
      else modelMsg('保存失败：' + ((d && d.err) || ''));
    }).catch(function () { modelMsg('保存失败'); });
  }
  function testModel() {
    var base = (document.getElementById('ssBase') || {}).value || '';
    api('/api/settings/model/test', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ base: base }),
    }).then(function (d) {
      modelMsg(d && d.ok ? '连接正常' : '连接失败：' + ((d && d.err) || '检查 Key / 地址'));
    }).catch(function () { modelMsg('连接失败'); });
  }
  function clearModelKey() {
    api('/api/settings/model/clear', { method: 'POST' }).then(function (d) {
      if (d && d.ok) { modelMsg('已清除密钥'); loadModel(); }
    }).catch(function () {});
  }

  function loadCompanion() {
    api('/api/settings/companion').then(function (d) {
      if (!d || !d.ok) return;
      Array.prototype.forEach.call(document.querySelectorAll('#ssCompMode .ss-mode-btn'), function (b) {
        b.classList.toggle('on', b.getAttribute('data-cm') === d.mode);
      });
      var qs = document.getElementById('ssQuietS'); if (qs) qs.value = d.quietStart || '';
      var qe = document.getElementById('ssQuietE'); if (qe) qe.value = d.quietEnd || '';
      var gm = document.getElementById('ssGreetM'); if (gm) gm.checked = d.greetMorning !== false;
      var gn = document.getElementById('ssGreetN'); if (gn) gn.checked = d.greetNight !== false;
    }).catch(function () {});
  }
  function saveCompanion(patch) {
    api('/api/settings/companion', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch),
    }).then(function () { loadCompanion(); }).catch(function () {});
  }
  function saveCompanionForm() {
    var qs = (document.getElementById('ssQuietS') || {}).value || '';
    var qe = (document.getElementById('ssQuietE') || {}).value || '';
    var gm = document.getElementById('ssGreetM');
    var gn = document.getElementById('ssGreetN');
    saveCompanion({ quietStart: qs, quietEnd: qe, greetMorning: !!(gm && gm.checked), greetNight: !!(gn && gn.checked) });
  }

  function loadChatOpts() {
    api('/api/settings/chatopts').then(function (d) {
      if (!d || !d.ok) return;
      var t = document.getElementById('ssThink'); if (t) t.checked = !!d.think;
      var a = document.getElementById('ssAutoComp'); if (a) a.checked = d.autoCompress !== false;
    }).catch(function () {});
  }
  function saveChatOpts() {
    var t = document.getElementById('ssThink');
    var a = document.getElementById('ssAutoComp');
    api('/api/settings/chatopts', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ think: !!(t && t.checked), autoCompress: !!(a && a.checked) }),
    }).catch(function () {});
  }
  function loadRest() {
    api('/api/settings/rest').then(function (d) {
      if (!d || !d.ok) return;
      var map = { ssRSit: 'sit', ssRNight: 'night', ssRIdle: 'idle', ssRWeather: 'weather' };
      for (var id in map) {
        var el = document.getElementById(id);
        if (el) el.checked = d[map[id]] !== false;
      }
    }).catch(function () {});
  }
  function saveRest() {
    var g = function (id) { var el = document.getElementById(id); return !!(el && el.checked); };
    api('/api/settings/rest', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sit: g('ssRSit'), night: g('ssRNight'), idle: g('ssRIdle'), weather: g('ssRWeather') }),
    }).catch(function () {});
  }

  function search() {
    var q = (document.getElementById('ssQ') || {}).value || '';
    var box = document.getElementById('ssResults');
    if (!box) return;
    box.innerHTML = '<div class="ss-empty">搜索中…</div>';
    api('/api/settings/files/search?q=' + encodeURIComponent(q)).then(function (d) {
      var items = (d && d.items) || [];
      box.innerHTML = items.length ? items.map(function (f) {
        return '<div class="ss-li"><span>' + esc(f.name) + '<br><small>' + esc(f.path) + '</small></span>' +
          '<small>' + kb(f.size) + '</small></div>';
      }).join('') : '<div class="ss-empty">没找到匹配的文件。</div>';
    }).catch(function () { box.innerHTML = '<div class="ss-empty">搜索失败。</div>'; });
  }

  function postApproval(body) {
    return api('/api/settings/approval', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(function (d) { if (d && d.ok) loadApproval(); return d; }).catch(function () {});
  }

  function updUrl() {
    var el = document.getElementById('ssUpdUrl');
    return (el ? el.value.trim() : '') || (localStorage.getItem('whalepet.updateUrl') || '');
  }
  function updMsg(text) {
    var el = document.getElementById('ssUpdMsg');
    if (el) el.textContent = text;
  }
  function loadUpdate() {
    api('/api/settings/update').then(function (d) {
      if (!d || !d.ok) return;
      var v = document.getElementById('ssVer');
      if (v) v.textContent = d.version || '0.1.0';
      var u = document.getElementById('ssUpdUrl');
      if (u) u.value = localStorage.getItem('whalepet.updateUrl') || d.manifest || '';
    }).catch(function () {});
  }
  function checkUpdate() {
    var url = updUrl();
    if (url) localStorage.setItem('whalepet.updateUrl', url);
    updMsg('正在检查…');
    api('/api/settings/update/check', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url }),
    }).then(function (d) {
      if (!d || !d.ok) { updMsg('检查失败：' + ((d && d.err) || '未知错误')); return; }
      updMsg(d.newer ? ('有新版 ' + d.version + (d.notes ? '：' + d.notes : '')) : ('已是最新 ' + d.version));
    }).catch(function () { updMsg('检查失败'); });
  }
  function applyUpdate() {
    var url = updUrl();
    if (url) localStorage.setItem('whalepet.updateUrl', url);
    if (!window.confirm('下载新版并自动替换重启？课表、聊天与记忆不会丢。')) return;
    updMsg('正在下载并校验更新包，完成后会自动重启…');
    try {
      window.__TAURI__.core.invoke('update_app', { url: url }).then(function (d) {
        if (!d || !d.ok) updMsg('更新失败：' + ((d && d.err) || '未知错误'));
        else updMsg('已开始替换，稍后自动重启…');
      }).catch(function (e) { updMsg('更新失败：' + (e && e.message || e)); });
    } catch (e) { updMsg('当前环境不支持应用内更新'); }
  }

  function runExport(url, busyText, doneText) {
    var msg = document.getElementById('ssExportMsg');
    var reveal = document.getElementById('ssReveal');
    if (msg) msg.textContent = busyText;
    if (reveal) reveal.hidden = true;
    api(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      .then(function (d) {
        if (!d || !d.ok) {
          if (msg) msg.textContent = '生成失败：' + ((d && d.err) || '未知错误');
          return;
        }
        if (msg) msg.textContent = doneText + '：' + (d.path || '').split(/[\\/]/).pop();
        if (reveal) { reveal.hidden = false; reveal.setAttribute('data-path', d.path || ''); }
      })
      .catch(function () { if (msg) msg.textContent = '生成失败，请稍后重试'; });
  }

  function initAuto() {
    var box = document.getElementById('ssAuto');
    if (!box) return;
    try {
      window.__TAURI__.core.invoke('get_autostart').then(function (on) { box.checked = !!on; }).catch(function () {});
    } catch (e) { /* 浏览器预览无 tauri */ }
  }

  function bind() {
    document.getElementById('ssBack').addEventListener('click', hide);
    Array.prototype.forEach.call(panel.querySelectorAll('.ss-mode-btn'), function (b) {
      b.addEventListener('click', function () {
        var mode = b.getAttribute('data-mode');
        if (mode === 'all') {
          if (!window.confirm('开启全部放行后，命令、文件写入/删除、对外发送等都不会再弹确认。确定？')) return;
          postApproval({ action: 'mode', mode: 'all', confirm: true });
        } else {
          postApproval({ action: 'mode', mode: 'safe' });
        }
      });
    });
    panel.addEventListener('change', function (e) {
      var t = e.target;
      if (t && t.getAttribute && t.getAttribute('data-key')) {
        postApproval({ action: t.checked ? 'grant' : 'revoke', key: t.getAttribute('data-key') });
      }
    });
    document.getElementById('ssSaveFiles').addEventListener('click', function () {
      var val = function (id) { var el = document.getElementById(id); return el ? el.value : ''; };
      var chk = function (id) { var el = document.getElementById(id); return !!(el && el.checked); };
      var roots = val('ssRoots').split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
      var patch = {
        roots: roots,
        searx: val('ssSearx').trim(),
        vault: val('ssVault').trim(),
        autoApprove: chk('ssAutoWrite'),
        deepseekSearch: chk('ssDeepSeek'),
      };
      api('/api/settings/files', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ patch: patch }),
      }).then(function () { loadFiles(); }).catch(function () {});
    });
    document.getElementById('ssGo').addEventListener('click', search);
    document.getElementById('ssQ').addEventListener('keydown', function (e) { if (e.key === 'Enter') search(); });
    var restEl = document.getElementById('ssRest');
    if (restEl) restEl.addEventListener('change', function (e) {
      localStorage.setItem('whalepet.rest', e.target.checked ? '1' : '0');
    });
    document.getElementById('ssModelSave').addEventListener('click', saveModel);
    document.getElementById('ssModelTest').addEventListener('click', testModel);
    document.getElementById('ssModelClear').addEventListener('click', clearModelKey);
    Array.prototype.forEach.call(panel.querySelectorAll('#ssCompMode .ss-mode-btn'), function (b) {
      b.addEventListener('click', function () { saveCompanion({ mode: b.getAttribute('data-cm') }); });
    });
    ['ssQuietS', 'ssQuietE', 'ssGreetM', 'ssGreetN'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.addEventListener('change', saveCompanionForm);
    });
    ['ssThink', 'ssAutoComp'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.addEventListener('change', saveChatOpts);
    });
    ['ssRSit', 'ssRNight', 'ssRIdle', 'ssRWeather'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.addEventListener('change', saveRest);
    });
    document.getElementById('ssUpdCheck').addEventListener('click', checkUpdate);
    document.getElementById('ssUpdGo').addEventListener('click', applyUpdate);
    document.getElementById('ssExport').addEventListener('click', function () {
      runExport('/api/settings/export', '正在打包聊天与学习数据…', '已导出');
    });
    document.getElementById('ssDiag').addEventListener('click', function () {
      runExport('/api/settings/diagnostics', '正在生成脱敏诊断包…', '已生成诊断包');
    });
    document.getElementById('ssReveal').addEventListener('click', function () {
      api('/api/settings/export/reveal', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: this.getAttribute('data-path') || '' }),
      }).catch(function () {});
    });
    document.getElementById('ssAuto').addEventListener('change', function (e) {
      try {
        window.__TAURI__.core.invoke('set_autostart', { enabled: e.target.checked }).catch(function () {});
      } catch (err) { /* ignore */ }
    });

    // 拦截导航：点「设置」打开；点其它目录页时收起
    document.addEventListener('click', function (e) {
      var setBtn = e.target.closest && e.target.closest('#nav-settings');
      if (setBtn) { e.preventDefault(); e.stopPropagation(); show(); return; }
      var navItem = e.target.closest && e.target.closest('#nav .nav-i');
      if (navItem && !navItem.hidden) hide();
    }, true);

    try {
      if (window.__TAURI__ && window.__TAURI__.event && window.__TAURI__.event.listen) {
        window.__TAURI__.event.listen('open-study-settings', function () { show(); });
        window.__TAURI__.event.listen('open-study-view', function () { hide(); });
        window.addEventListener('open-study-settings-pending', function () { show(); });
      }
    } catch (e) { /* ignore */ }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount);
  else mount();
})();
