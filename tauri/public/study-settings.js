/* 学习平台「设置」页：只保留星海手账自己的设置（手账外观 / 数据备份）。
   不侵入 study/main.js；通过拦截 #nav-settings 点击打开。 */
(function () {
  if (window.__studySettingsReady) return;
  window.__studySettingsReady = true;

  function api(url, opt) {
    return window.fetch(url, opt).then(function (r) { return r.json(); });
  }
  function ico(name, cls) {
    return '<svg class="ico' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#i-' + name + '"></use></svg>';
  }
  function themeOpt(mode, title, sub, sw) {
    return '<button type="button" class="ss-theme-opt" role="radio" aria-checked="false" data-theme-mode="' + mode + '">' +
      '<i class="ss-swatch ' + sw + '" aria-hidden="true"></i>' +
      '<b>' + title + '</b><small>' + sub + '</small></button>';
  }

  var panel = document.createElement('div');
  panel.id = 'studySettings';
  panel.hidden = true;
  panel.innerHTML =
    '<div class="ss-book" role="dialog" aria-modal="true" aria-label="星海手账设置">' +
      '<span class="tape ss-tape" aria-hidden="true"></span>' +
      '<span class="ss-star ss-s1" aria-hidden="true">' + ico('sparkle') + '</span>' +
      '<span class="ss-star ss-s2" aria-hidden="true">' + ico('star') + '</span>' +
      '<header class="ss-top">' +
        '<button type="button" class="btn ghost sm ss-back" id="ssBack">' + ico('chev-left') + '返回手账</button>' +
        '<div class="ss-title">' +
          '<span class="ss-title-ico" aria-hidden="true">' + ico('whale') + '</span>' +
          '<div><h2>设置</h2><small>星海手账的小抽屉</small></div>' +
        '</div>' +
        '<span class="ss-seal" aria-hidden="true">手账专用</span>' +
      '</header>' +
      '<div class="ss-body page">' +
        '<section class="card ss-card">' +
          '<h2>手账外观 <span class="hint">纸色与字色，点一下立即换</span></h2>' +
          '<div class="ss-theme-opts" id="ssThemeOpts" role="radiogroup" aria-label="手账外观">' +
            themeOpt('auto', '跟随系统', '白天纸色，夜里深蓝', 'sw-auto') +
            themeOpt('light', '浅色', '奶油纸配手写墨蓝', 'sw-light') +
            themeOpt('dark', '深色', '夜深了也不刺眼', 'sw-dark') +
          '</div>' +
          '<p class="muted ss-note">和左下角的主题按钮是同一个开关，选好就记住。</p>' +
        '</section>' +
        '<section class="card ss-card">' +
          '<h2>数据备份 <span class="hint">打包保存，换电脑也不丢</span></h2>' +
          '<div class="ss-actions">' +
            '<button type="button" class="btn pri" id="ssExport">' + ico('download') + '备份手账数据</button>' +
            '<button type="button" class="btn" id="ssReveal" hidden>' + ico('eye') + '打开所在文件夹</button>' +
          '</div>' +
          '<p id="ssExportMsg" class="ss-msg" role="status" aria-live="polite"></p>' +
          '<div class="ss-includes" aria-label="备份内容">' +
            '<span class="tag">学习计划</span><span class="tag">待办</span><span class="tag">打卡与习惯</span>' +
            '<span class="tag">错题与疑惑</span><span class="tag">课表</span><span class="tag">专注记录</span>' +
          '</div>' +
          '<p class="muted ss-note">备份包只生成在本机，不会上传；学习记录和对话手账会一起打包。</p>' +
        '</section>' +
        '<p class="ss-foot">' + ico('whale') + '<span>这里只放星海手账自己的设置；模型、陪伴与更新在主窗「设置」里。</span>' + ico('sparkle') + '</p>' +
      '</div>' +
    '</div>';


  function currentThemeMode() {
    var m = 'auto';
    try { m = localStorage.getItem('study-theme') || 'auto'; } catch (e) {}
    return m === 'dark' || m === 'light' ? m : 'auto';
  }
  function syncThemeUI() {
    var m = currentThemeMode();
    Array.prototype.forEach.call(panel.querySelectorAll('.ss-theme-opt'), function (b) {
      var on = b.getAttribute('data-theme-mode') === m;
      b.classList.toggle('on', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
  }
  function setThemeMode(mode) {
    mode = mode === 'dark' || mode === 'light' ? mode : 'auto';
    if (typeof window.__setStudyTheme === 'function') {
      window.__setStudyTheme(mode);
    } else {
      try { localStorage.setItem('study-theme', mode); } catch (e) {}
      var dark = mode === 'dark' ||
        (mode === 'auto' && !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches));
      document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    }
    syncThemeUI();
  }

  function exportMsg(text) {
    var el = document.getElementById('ssExportMsg');
    if (el) el.textContent = text || '';
  }
  function backup() {
    var reveal = document.getElementById('ssReveal');
    var btn = document.getElementById('ssExport');
    exportMsg('正在打包学习记录与手账数据…');
    if (reveal) reveal.hidden = true;
    if (btn) btn.disabled = true;
    api('/api/settings/export', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    }).then(function (d) {
      if (!d || !d.ok) {
        exportMsg('备份失败：' + ((d && d.err) || '未知错误'));
        return;
      }
      exportMsg('备份好了：' + String(d.path || '').split(/[\\/]/).pop());
      if (reveal) { reveal.hidden = false; reveal.setAttribute('data-path', d.path || ''); }
    }).catch(function () {
      exportMsg('备份失败，请稍后再试');
    }).then(function () {
      if (btn) btn.disabled = false;
    });
  }
  function revealExport() {
    var reveal = document.getElementById('ssReveal');
    api('/api/settings/export/reveal', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: (reveal && reveal.getAttribute('data-path')) || '' }),
    }).catch(function () {});
  }

  function mount() {
    if (!document.body) { setTimeout(mount, 30); return; }
    document.body.appendChild(panel);
    bind();
    if ((location.search || '').indexOf('settings=1') >= 0) show();
  }

  function show() {
    panel.hidden = false;
    syncThemeUI();
    exportMsg('');
    var reveal = document.getElementById('ssReveal');
    if (reveal) reveal.hidden = true;
    var body = panel.querySelector('.ss-body');
    if (body) body.scrollTop = 0;
    var back = document.getElementById('ssBack');
    if (back && back.focus) { try { back.focus({ preventScroll: true }); } catch (e) {} }
  }
  function hide() { panel.hidden = true; }

  function bind() {
    document.getElementById('ssBack').addEventListener('click', hide);
    Array.prototype.forEach.call(panel.querySelectorAll('.ss-theme-opt'), function (b) {
      b.addEventListener('click', function () { setThemeMode(b.getAttribute('data-theme-mode')); });
    });
    document.getElementById('ssExport').addEventListener('click', backup);
    document.getElementById('ssReveal').addEventListener('click', revealExport);
    panel.addEventListener('click', function (e) { if (e.target === panel) hide(); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !panel.hidden) hide();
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
