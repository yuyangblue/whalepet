// ==UserScript==
// @name         武大课表 → 导入鲸鱼娘
// @namespace    whalepet.whu
// @version      1.0.0
// @description  在武汉大学本科教务「学生课表查询」页点一次，就把当前列表里的课表交给本机的鲸鱼娘（只传课程字段）
// @match        https://jwgl.whu.edu.cn/kbcx/xskbcx_cxXskbcxIndex.html*
// @match        https://jwgl.whu.edu.cn/kbcx/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==
/* 边界说明（很重要）：
   1) 只在用户点按钮时读一次当前页面已经显示出来的课表，不监听、不轮询、不自动抓；
   2) 登录、cookie、学号、姓名全部留在你自己的浏览器里：本脚本不读 cookie，
      上送的数据只有 课程名/星期/节次/周次/地点/教师 与学年学期文字；
   3) 桌宠没开时不会白跑：自动把同一份数据存成本地 JSON，拖进鲸鱼娘导入面板即可。
*/
(function () {
  'use strict';
  const PORTS = [17861, 17862, 17863, 17864, 17865, 17866, 17867, 17868, 17869, 17870];
  const DAYMAP = { '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '日': 7, '天': 7 };
  const DAY_RE = /(?:星期|周)\s*([一二三四五六日天])/;
  let dirty = false;          // 筛选条件改过、还没重新查询
  let querying = false;       // 点了查询、表格还没刷完

  /* ---------- 小工具 ---------- */
  function toast(msg, ms) {
    let el = document.getElementById('whu-pet-toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'whu-pet-toast';
      el.style.cssText = 'position:fixed;left:50%;bottom:76px;transform:translateX(-50%);z-index:2147483647;' +
        'max-width:70vw;padding:9px 14px;border-radius:8px;background:rgba(28,44,58,.94);color:#fff;' +
        'font:13px/1.5 "Microsoft YaHei",sans-serif;box-shadow:0 6px 22px rgba(0,0,0,.28);white-space:pre-wrap';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.display = 'block';
    clearTimeout(el._t);
    el._t = setTimeout(() => { el.style.display = 'none'; }, ms || 3200);
  }
  function txt(el) { return ((el && (el.innerText || el.textContent)) || '').replace(/\u00a0/g, ' '); }
  function lines(el) {
    return txt(el).split(/\n+/).map(s => s.replace(/\s+/g, ' ').trim()).filter(Boolean);
  }

  /* ---------- 学年学期 ---------- */
  function termInfo() {
    const y = document.querySelector('#xnm'), h = document.querySelector('#xqm');
    let year = '', half = '';
    if (y && y.options && y.selectedIndex >= 0) {
      year = txt(y.options[y.selectedIndex]).replace(/\s+/g, '');
      if (/^\d{4}$/.test(y.value || '')) { /* 只给单年时补成区间 */ }
      if (/^(20\d\d)$/.test(year) && y.options.length > 1) year = year + '-' + (+year + 1);
    }
    if (h && h.options && h.selectedIndex >= 0) half = txt(h.options[h.selectedIndex]).replace(/\s+/g, '');
    if (!year || !half) {
      const m = txt(document.body).match(/(20\d\d)\s*[-–—]\s*(20\d\d)\s*学年\s*第?\s*([一二1-4])\s*学期/);
      if (m) { year = m[1] + '-' + m[2]; half = /[一1]/.test(m[3]) ? '1' : (/[二2]/.test(m[3]) ? '2' : m[3]); }
    }
    const halfTxt = half === '1' ? '第 1 学期' : (half === '2' ? '第 2 学期' : (half === '3' ? '第 3 学期' : half));
    return {
      year: year,
      half: half,
      label: (year ? year + ' 学年 ' : '') + (halfTxt || '')
    };
  }

  /* ---------- 解析一行/一格 ---------- */
  function parseBlock(rawLines, ctx) {
    let day = null, period = '', weeks = '', rest = [];
    rawLines.forEach(l => {
      if (day === null) {
        const m = l.match(DAY_RE);
        if (m && l.length <= 8) { day = DAYMAP[m[1]]; ctx.lastDay = day; return; }
      }
      if (!period) {
        const m = l.match(/第?\s*\d{1,2}\s*(?:[-–—~至]\s*\d{1,2})?\s*节/);
        if (m) { period = m[0].replace(/\s+/g, ''); return; }
      }
      if (!weeks && /周/.test(l) && /^[\d\s,，、\-–—~周()（）单双第]+$/.test(l)) { weeks = l.replace(/\s+/g, ''); return; }
      rest.push(l);
    });
    if (day === null) day = ctx.lastDay || null;      /* 跨行星期：继承上一行 */
    let name = '', place = '', teacher = '';
    rest.forEach(l => {
      if (!place && /(教|楼|室|馆|场|中心|机房|实验|基地|校区)/.test(l) && l.length <= 24) { place = l; return; }
      if (!name) { name = l; return; }
      if (!teacher && l.length <= 6) { teacher = l; return; }
    });
    if (!name) {                                        /* 有的格子第一行就是课名 */
      const cand = rest.find(l => l.length > 1);
      if (cand) name = cand;
    }
    const adjust = /【调】|【调课】|\(调\)|（调）/.test(rawLines.join(' '));
    name = name.replace(/【调课】|【调】/g, '').trim();
    if (!name) return null;
    if (/^(节次|课程名称?|教师|任课教师|地点|上课地点|周次|时间|备注|星期|课程)$/.test(name)) return null;
    const noTime = !period && !weeks;
    return {
      name: name, day: day || 0,
      periodText: period, weekText: weeks,
      place: place || '', teacher: teacher || '',
      adjust: adjust, noTime: noTime,
      raw: rawLines.join(' / ').slice(0, 80)
    };
  }

  function collectItems() {
    const items = [];
    const ctx = { lastDay: null };
    let root = document.querySelector('#kbtable');
    if (!root) root = document.querySelector('#kbgrid');
    if (!root) root = document.querySelector('.Nsb_r_list');
    if (!root) root = document.querySelector('#kblist');
    let blocks = [];
    if (root) {
      const rows = root.querySelectorAll('tr');
      if (rows.length) {
        rows.forEach(tr => {
          if (tr.querySelector('th')) return;          /* 表头行不算课 */
          const cells = tr.querySelectorAll('th,td');
          if (!cells.length) return;
          let all = [];
          cells.forEach(td => { all = all.concat(lines(td)); });
          blocks.push({ lines: all, rowspanDay: (lines(cells[0])[0] || '').match(DAY_RE) });
        });
      } else {
        /* 表格视图：每个格子一块 */
        root.querySelectorAll('td').forEach(td => blocks.push({ lines: lines(td) }));
      }
    }
    blocks.forEach(b => {
      if (!b.lines.length) return;
      const it = parseBlock(b.lines, ctx);
      if (it) items.push(it);
    });
    return { items: items, root: root };
  }

  /* ---------- 本机接收口 ---------- */
  function ping(port) {
    return new Promise(resolve => {
      const ctl = new AbortController();
      const t = setTimeout(() => { ctl.abort(); resolve(false); }, 1200);
      fetch('http://127.0.0.1:' + port + '/whu/ping', { signal: ctl.signal, cache: 'no-store' })
        .then(r => r.json()).then(j => { clearTimeout(t); resolve(!!(j && j.ok)); })
        .catch(() => { clearTimeout(t); resolve(false); });
    });
  }
  async function findPort() {
    /* 并行探一遍；第一次可能赶上浏览器对本地地址的预检，慢半拍，再补一次 */
    for (let round = 0; round < 2; round++) {
      const rs = await Promise.all(PORTS.map(async p => ({ p: p, ok: await ping(p) })));
      const hit = rs.find(r => r.ok);
      if (hit) return hit.p;
      if (round === 0) await new Promise(r => setTimeout(r, 250));
    }
    return 0;
  }

  function download(payload) {
    const name = '武大课表-' + (payload.term && payload.term.label ? payload.term.label.replace(/[^\d]/g, '') : 'export') + '.json';
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 800);
    return name;
  }

  /* ---------- 主按钮 ---------- */
  async function doImport(btn) {
    if (querying) { toast('查询还没完成，等课表刷新出来再点'); return; }
    if (dirty) { toast('筛选条件刚改过，先点上面的「查询」'); return; }
    let { items, root } = collectItems();
    if (!root) { toast('没找到课表表格：先在页面上点「查询」，并切到「列表」'); return; }
    if (!items.length) { toast('这一页没读到课程：先点「查询」，等课表显示出来'); return; }
    const term = termInfo();
    if (!term.year) { toast('读不到学年学期：先在上面选好学年、学期并点「查询」'); return; }
    if (!items.some(it => it.day > 0)) { toast('读不到星期：先切到「列表」视图再试'); return; }
    const payload = {
      v: 1, source: 'whu-jwgl',
      term: { label: term.label, year: term.year, half: term.half },
      items: items.filter(it => it.day > 0),
      at: new Date().toISOString()
    };
    btn.disabled = true;
    const back = btn.textContent;
    btn.textContent = '发送中…';
    try {
      const port = await findPort();
      if (!port) {
        const n = download(payload);
        toast('鲸鱼娘没开：课表已存成 ' + n + '\n打开桌宠后，把它拖进「导入」面板就行', 5200);
        return;
      }
      const r = await fetch('http://127.0.0.1:' + port + '/whu/schedule', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const j = await r.json().catch(() => null);
      if (!r.ok || !j || !j.ok) {
        toast('桌宠没接住（' + ((j && j.err) || r.status) + '），没改你的课表');
        return;
      }
      toast('已交给鲸鱼娘：' + j.n + ' 条，看桌宠里的预览');
    } catch (e) {
      const n = download(payload);
      toast('连不上桌宠：课表已存成 ' + n + '\n拖进「导入」面板即可', 5200);
    } finally {
      btn.disabled = false;
      btn.textContent = back;
    }
  }

  function mount() {
    if (document.getElementById('whu-pet-import')) return;
    const b = document.createElement('button');
    b.id = 'whu-pet-import';
    b.type = 'button';
    b.textContent = '导入鲸鱼娘';
    b.title = '只读取当前列表里已经显示的课表，登录信息不出浏览器';
    b.style.cssText = 'position:fixed;right:22px;bottom:22px;z-index:2147483646;' +
      'padding:10px 16px;border-radius:22px;border:1px solid #7FB6D4;cursor:pointer;' +
      'background:linear-gradient(180deg,#F4FAFE,#DDEEF8);color:#1D5A7A;' +
      'font:600 14px/1 "Microsoft YaHei",sans-serif;box-shadow:0 4px 16px rgba(40,90,120,.24)';
    b.addEventListener('click', () => doImport(b));
    document.body.appendChild(b);

    /* 改过筛选条件 → 标记未查询；点查询 → 等表格刷完再解锁 */
    ['xnm', 'xqm', 'kblb'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', () => { dirty = true; });
    });
    const qb = document.querySelector('#btn_cx, input[value="查询"], button[name="cx"]');
    if (qb) qb.addEventListener('click', () => {
      querying = true;
      dirty = false;
      const unlock = () => { querying = false; };
      const root = document.querySelector('#kbtable') || document.querySelector('#kbgrid');
      if (root && window.MutationObserver) {
        const mo = new MutationObserver(() => {
          clearTimeout(mo._t);
          mo._t = setTimeout(() => {
            setTimeout(unlock, 120);                   /* 表格安静 300ms 才算刷完 */
            try { mo.disconnect(); } catch (e) {}
          }, 300);
        });
        mo.observe(root, { childList: true, subtree: true });
        setTimeout(() => { unlock(); try { mo.disconnect(); } catch (e) {} }, 6000);
      } else {
        setTimeout(unlock, 1200);
      }
    });
  }

  /* 注入时机可能早于 <body>（浏览器扩展/预加载脚本），等 body 出来再挂 */
  function boot() {
    if (!document.body) { setTimeout(boot, 120); return; }
    try { mount(); } catch (e) { window.__whuBootErr = String((e && e.message) || e); }
  }
  window.__whuMount = mount;
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
    setTimeout(boot, 600);
  } else {
    boot();
  }
  /* 单页应用切页面时重挂 */
  setInterval(() => { if (document.body && !document.getElementById('whu-pet-import')) mount(); }, 4000);
})();
