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

  var style = document.createElement('style');
  style.textContent = [
    '#studySettings{position:fixed;inset:0;z-index:80;display:flex;align-items:center;justify-content:center;padding:18px;background:rgba(12,22,48,.5);-webkit-backdrop-filter:blur(3px);backdrop-filter:blur(3px)}',
    '#studySettings[hidden]{display:none}',
    '#studySettings .ss-book{position:relative;isolation:isolate;width:min(780px,96vw);max-height:min(88vh,860px);display:flex;flex-direction:column;overflow:hidden;color:var(--ink);border-radius:28px 26px 30px 24px;border:2px solid var(--paper-2);outline:1.5px dashed var(--line-strong);outline-offset:-9px;box-shadow:0 24px 60px rgba(12,22,48,.42),0 1px 0 rgba(255,255,255,.6) inset;animation:ss-pop .28s cubic-bezier(.34,1.56,.64,1) both;background:radial-gradient(420px 280px at 4% -8%,rgba(168,216,240,.46),transparent 66%),radial-gradient(380px 260px at 98% 4%,rgba(242,160,174,.26),transparent 68%),radial-gradient(440px 300px at 88% 104%,rgba(168,224,208,.28),transparent 64%),linear-gradient(160deg,#FBF6EC,#FFF8EB 52%,#F6EFE2)}',
    '#studySettings .ss-book::before{content:"";position:absolute;inset:0;z-index:-1;pointer-events:none;opacity:.5;background:var(--paper-noise)}',
    '#studySettings .ss-book::after{content:"";position:absolute;left:0;right:0;bottom:0;height:120px;z-index:-1;pointer-events:none;background:var(--wave-svg) no-repeat bottom/100% 100%;opacity:.85}',
    '[data-theme="dark"] #studySettings .ss-book{border-color:rgba(247,238,220,.3);box-shadow:0 24px 60px rgba(2,8,26,.6),0 1px 0 rgba(255,255,255,.06) inset;background:radial-gradient(440px 300px at 6% -6%,rgba(124,165,238,.24),transparent 66%),radial-gradient(400px 280px at 98% 4%,rgba(240,162,181,.14),transparent 68%),radial-gradient(420px 280px at 88% 104%,rgba(124,216,185,.12),transparent 64%),linear-gradient(160deg,#101A34,#14203F 52%,#0E1730)}',
    '[data-theme="dark"] #studySettings .ss-book::before{opacity:.36}',
    '#studySettings .ss-tape{top:8px;left:50%;width:96px;height:20px;opacity:.72;transform:translateX(-50%) rotate(-1.6deg);--tape-color:var(--coral);z-index:3}',
    '#studySettings .ss-star{position:absolute;z-index:2;pointer-events:none;line-height:0;animation:sparkle-twinkle 3.2s ease-in-out infinite}',
    '#studySettings .ss-star .ico{width:20px;height:20px}',
    '#studySettings .ss-s1{right:134px;top:26px;color:var(--coral)}',
    '#studySettings .ss-s2{right:112px;top:49px;color:var(--deep);opacity:.6;animation-delay:1.1s}',
    '#studySettings .ss-s2 .ico{width:12px;height:12px}',
    '#studySettings .ss-top{position:relative;z-index:1;flex:none;display:flex;align-items:center;gap:14px;padding:22px 28px 15px;border-bottom:1.5px dashed var(--line)}',
    '#studySettings .ss-back{flex:none;color:var(--ink-2)}',
    '#studySettings .ss-back .ico{width:14px;height:14px}',
    '#studySettings .ss-title{display:flex;align-items:center;gap:10px;min-width:0}',
    '#studySettings .ss-title-ico{width:42px;height:42px;flex:none;display:grid;place-items:center;border-radius:50%;color:var(--deep);border:2px solid #FFFDF8;background:radial-gradient(circle at 32% 28%,#FFFDF8,#EAF6FC 62%,#CFEAF8);box-shadow:0 3px 0 rgba(59,94,168,.14),0 6px 12px rgba(59,94,168,.16);transform:rotate(-6deg)}',
    '#studySettings .ss-title-ico .ico{width:27px;height:27px}',
    '[data-theme="dark"] #studySettings .ss-title-ico{color:var(--sky);border-color:rgba(247,238,220,.4);background:radial-gradient(circle at 32% 28%,#2B4270,#1C3058 62%,#16264A)}',
    '#studySettings .ss-title h2{margin:0;font-family:var(--font-display);font-size:26px;font-weight:500;letter-spacing:3px;line-height:1.1;color:var(--ink)}',
    '#studySettings .ss-title small{display:block;margin-top:3px;font-size:12px;color:var(--ink-2);letter-spacing:.4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '#studySettings .ss-seal{margin-left:auto;flex:none;padding:5px 12px 4px;border:1.5px solid var(--coral-deep);border-radius:9px;font-family:var(--font-display);font-size:12.5px;letter-spacing:2px;color:var(--coral-deep);background:var(--coral-soft);transform:rotate(3.5deg);box-shadow:0 2px 0 rgba(217,109,133,.16)}',
    '#studySettings .ss-body{position:relative;z-index:1;flex:1 1 auto;min-height:0;overflow-y:auto;display:flex;flex-direction:column;gap:20px;padding:20px 28px 26px}',
    '#studySettings .ss-card{--ctape:var(--sky);margin:0;animation:sticker-in .32s cubic-bezier(.34,1.56,.64,1) both}',
    '#studySettings .ss-card:nth-of-type(2){--ctape:var(--mint);animation-delay:.07s}',
    '#studySettings .ss-card::after{content:"";position:absolute;right:22px;top:-8px;width:42px;height:13px;border-radius:3px;background:var(--ctape);opacity:.82;transform:rotate(4deg);box-shadow:0 1px 2px rgba(59,94,168,.14);pointer-events:none;z-index:1}',
    '#studySettings .ss-theme-opts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}',
    '#studySettings .ss-theme-opt{position:relative;display:flex;flex-direction:column;align-items:center;gap:3px;padding:13px 10px 11px;border:1.5px solid var(--line);border-radius:16px 18px 15px 19px;background:var(--paper-2);color:var(--ink);text-align:center;box-shadow:0 2px 0 rgba(255,255,255,.7) inset,0 4px 10px rgba(59,94,168,.08);transform:rotate(var(--rot,0deg))}',
    '#studySettings .ss-theme-opt:nth-child(1){--rot:-1.1deg}',
    '#studySettings .ss-theme-opt:nth-child(2){--rot:.7deg}',
    '#studySettings .ss-theme-opt:nth-child(3){--rot:-.6deg}',
    '#studySettings .ss-theme-opt:hover{transform:translateY(-3px) rotate(0);border-color:var(--sky);box-shadow:0 2px 0 rgba(255,255,255,.8) inset,0 8px 16px rgba(59,94,168,.14)}',
    '#studySettings .ss-theme-opt:active{transform:translateY(0) scale(.98)}',
    '#studySettings .ss-theme-opt.on{border-color:var(--deep);background:linear-gradient(160deg,var(--paper-2),var(--sky-soft));box-shadow:0 4px 0 rgba(59,94,168,.14),0 10px 18px rgba(59,94,168,.16);transform:translateY(-2px) rotate(0)}',
    '#studySettings .ss-theme-opt.on::after{content:"✓";position:absolute;right:-6px;top:-7px;width:22px;height:22px;display:grid;place-items:center;border-radius:50%;background:var(--deep);color:#FFFDF8;font-size:12px;font-weight:800;line-height:1;box-shadow:0 2px 0 rgba(44,73,139,.25),0 0 0 2px var(--paper-2)}',
    '#studySettings .ss-theme-opt b{font-size:13.5px;font-weight:700;letter-spacing:.3px;line-height:1.4}',
    '#studySettings .ss-theme-opt small{font-size:11px;line-height:1.35;color:var(--ink-3)}',
    '#studySettings .ss-swatch{position:relative;display:block;width:54px;height:36px;margin-bottom:4px;border-radius:9px 10px 8px 11px;border:1.5px solid var(--line);box-shadow:0 2px 4px rgba(59,94,168,.14);overflow:hidden}',
    '#studySettings .ss-swatch::after{content:"";position:absolute;left:9px;right:9px;top:10px;height:2px;border-radius:2px;background:var(--sw-line);box-shadow:0 6px 0 var(--sw-line),0 12px 0 var(--sw-line);opacity:.85}',
    '#studySettings .sw-light{--sw-line:#3B5EA8;background:linear-gradient(160deg,#FFFDF8,#F3E7D3)}',
    '#studySettings .sw-dark{--sw-line:#F2D487;background:linear-gradient(160deg,#1A2849,#111C37)}',
    '#studySettings .sw-auto{background:linear-gradient(105deg,#FBF6EC 0 49.5%,#111C37 50.5% 100%)}',
    '#studySettings .sw-auto::after{left:50%;top:50%;right:auto;bottom:auto;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;border:1.5px solid rgba(142,154,181,.9);background:linear-gradient(90deg,#F6D98B 0 50%,#CDBDF2 50% 100%);box-shadow:none;opacity:1}',
    '[data-theme="dark"] #studySettings .ss-theme-opt{background:var(--paper-2);box-shadow:inset 0 1px 0 rgba(255,255,255,.06),0 4px 10px rgba(2,8,26,.35)}',
    '[data-theme="dark"] #studySettings .ss-theme-opt.on{background:linear-gradient(160deg,var(--paper-3),var(--sky-soft));box-shadow:0 4px 0 rgba(2,8,26,.35),0 10px 18px rgba(2,8,26,.4)}',
    '#studySettings .ss-actions{display:flex;flex-wrap:wrap;align-items:center;gap:10px}',
    '#studySettings .ss-actions .btn[hidden]{display:none}',
    '#studySettings .ss-msg{min-height:20px;margin:11px 2px 0;font-size:12.5px;line-height:1.55;letter-spacing:.2px;color:var(--deep-2)}',
    '[data-theme="dark"] #studySettings .ss-msg{color:var(--sky)}',
    '#studySettings .ss-msg:empty{min-height:0;margin-top:0}',
    '#studySettings .ss-includes{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}',
    '#studySettings .ss-note{margin:11px 0 0;font-size:12.5px;line-height:1.6}',
    '#studySettings .ss-foot{display:flex;align-items:center;justify-content:center;gap:6px;margin:0;padding:2px 0 4px;font-size:12px;letter-spacing:.4px;color:var(--ink-2);text-align:center}',
    '#studySettings .ss-foot .ico{width:15px;height:15px;color:var(--deep);opacity:.75}',
    '[data-theme="dark"] #studySettings .ss-foot .ico{color:var(--sky)}',
    '@keyframes ss-pop{from{opacity:0;transform:translateY(14px) scale(.96)}to{opacity:1;transform:none}}',
    '@media (max-width:600px){',
    '  #studySettings .ss-top{padding:18px 16px 12px;gap:10px}',
    '  #studySettings .ss-seal{display:none}',
    '  #studySettings .ss-body{padding:14px 16px 20px;gap:16px}',
    '  #studySettings .ss-theme-opts{grid-template-columns:1fr}',
    '}',
    '@media (prefers-reduced-motion:reduce){',
    '  #studySettings .ss-book,#studySettings .ss-card,#studySettings .ss-theme-opt,#studySettings .ss-star{animation:none!important;transition:none!important}',
    '}',
  ].join('\n');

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
    document.body.appendChild(style);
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
