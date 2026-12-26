/* 视图 5：专注与统计（任务关联 + 泡泡钟计时 + 成果记录）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import {
  S, VIEW, FOCUS_PLAN_ID, ymd, WD, setFocusPlan, byDateFlat, planLabel,
  planMetaLine, stageStat, planStageList, todoDateTime,
  fmtMMSS, fmtDur, RESULT_MAX_IMGS, focusResultNorm, hasFocusResult, mediaUrl, resultImagesHtml
} from '../state.js';
import { api, apply, applyQuiet, refresh } from '../api.js';
import { toast, modal, closeModal } from '../ui.js';
import { switchView } from '../router.js';
import { openPlanDetail } from './plan.js';

let FX_ENDING = false, FX_AUTO_AT = 0;

  function fxRemain(live) {
    if (!live) return 0;
    if (live.status === 'paused' || live.paused) return Math.max(0, Number(live.left) || 0);
    if (live.endsAt) return Math.max(0, Math.ceil((Number(live.endsAt) - Date.now()) / 1000));
    return Math.max(0, Number(live.left) || 0);
  }
  function fxIsCountup(live) { return !!(live && (live.countup || live.mode === 'countup')); }
  // 正计时：服务端下发累计毫秒 + 快照时刻，前端按本地时钟往前推；暂停时冻结
  function fxElapsedSec(live) {
    if (!live) return 0;
    if (fxIsCountup(live)) {
      let ms = Math.max(0, Number(live.elapsedMs) || 0);
      if (live.status !== 'paused' && !live.paused) {
        const synced = Number(live.syncedAt) || 0;
        ms += Math.max(0, Date.now() - (synced || Date.now()));
      }
      return Math.floor(ms / 1000);
    }
    const total = Number(live.totalSec || 0);
    return Math.max(0, total - fxRemain(live));
  }
  // ---------- v264：专注成果（可选文字 + 图片） ----------
  const RESULT_DRAFTS = {};

  function resultDraft(key, saved) {
    if (!RESULT_DRAFTS[key]) {
      const x = focusResultNorm(saved);
      RESULT_DRAFTS[key] = { text: x.text, images: x.images.slice(), dirty: false };
    } else if (!RESULT_DRAFTS[key].dirty) {
      const x = focusResultNorm(saved);
      RESULT_DRAFTS[key].text = x.text;
      RESULT_DRAFTS[key].images = x.images.slice();
    }
    return RESULT_DRAFTS[key];
  }

  function resultThumbsHtml(prefix, draft) {
    const arr = draft.images || [];
    if (!arr.length) return '';
    return arr.map((im, i) => {
      const src = im.file ? mediaUrl(im.file) : (im.dataUrl || '');
      return `<div class="fx-thumb-wrap"><img class="fx-thumb" src="${esc(src)}" alt="${esc(im.name || '成果图片')}" data-preview-src="${esc(src)}"><button type="button" class="fx-thumb-del" data-result-del="${i}" title="移除这张图片" aria-label="移除这张图片">${ICON('close')}</button></div>`;
    }).join('');
  }
  function resultEditorHtml(prefix, draft, opts) {
    const doneLabel = opts && opts.doneLabel ? String(opts.doneLabel) : '';
    return `<div class="fx-result" id="${prefix}-wrap">
      <div class="fx-result-h"><b>记录成果</b><span class="muted">可选：写文字、上传或拖入图片，也可以留空</span></div>
      <textarea id="${prefix}-text" placeholder="记下这轮专注学到了什么、做完了哪些题…（也可以留空）">${esc(draft.text || '')}</textarea>
      <div class="fx-thumbs" id="${prefix}-thumbs">${resultThumbsHtml(prefix, draft)}</div>
      <div class="fx-result-actions">
        <input type="file" id="${prefix}-file" accept="image/*" multiple hidden>
        <button class="btn sm" type="button" data-result-pick="${prefix}">${ICON('upload')}上传图片</button>
        <span class="muted">最多 ${RESULT_MAX_IMGS} 张，自动压缩；图片可直接拖进来</span>
        <button class="btn pri sm" type="button" id="${prefix}-save">保存成果</button>
        ${doneLabel ? `<button class="btn pri sm fx-done-btn" type="button" id="${prefix}-save-done">${ICON('check')}${esc(doneLabel)}</button>` : ''}
      </div>
    </div>`;
  }
  function previewResultImage(src) {
    if (!src) return;
    modal(`<h3>成果图片</h3><img class="fx-img-full" src="${esc(src)}" alt="成果图片"><div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
    $('#m_cancel').onclick = closeModal;
  }
  function readResultImage(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error('read'));
      reader.onload = () => {
        const dataUrl = String(reader.result || '');
        const img = new Image();
        img.onload = () => {
          try {
            const maxDim = 1600;
            const w = img.naturalWidth || img.width || 0, h = img.naturalHeight || img.height || 0;
            if (!w || !h) { resolve(dataUrl); return; }
            const scale = Math.min(1, maxDim / Math.max(w, h));
            const cw = Math.max(1, Math.round(w * scale)), ch = Math.max(1, Math.round(h * scale));
            const cv = document.createElement('canvas'); cv.width = cw; cv.height = ch;
            const ctx = cv.getContext('2d');
            ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, cw, ch);
            ctx.drawImage(img, 0, 0, cw, ch);
            const out = cv.toDataURL('image/jpeg', 0.84);
            resolve(out.length <= dataUrl.length ? out : dataUrl);
          } catch (e) { resolve(dataUrl); }
        };
        img.onerror = () => reject(new Error('decode'));
        img.src = dataUrl;
      };
      reader.readAsDataURL(file);
    });
  }
  function wireResultThumbs(prefix, draft, allowPreview) {
    const wrap = $('#' + prefix + '-thumbs');
    if (!wrap) return;
    $$('[data-result-del]', wrap).forEach(btn => btn.onclick = () => {
      const i = Number(btn.dataset.resultDel);
      if (isNaN(i)) return;
      draft.images.splice(i, 1);
      draft.dirty = true;
      wrap.innerHTML = resultThumbsHtml(prefix, draft);
      wireResultThumbs(prefix, draft, allowPreview);
    });
    if (allowPreview) $$('img.fx-thumb', wrap).forEach(img => img.onclick = () =>
      previewResultImage(img.dataset.previewSrc || img.getAttribute('src')));
  }
  async function addResultImageFiles(draft, files, setBusy, redraw) {
    const list = Array.from(files || []);
    if (!list.length) return;
    if ((draft.images || []).length >= RESULT_MAX_IMGS) {
      toast('最多放 ' + RESULT_MAX_IMGS + ' 张图片'); return;
    }
    if (setBusy) setBusy(true);
    try {
      for (const f of list) {
        if ((draft.images || []).length >= RESULT_MAX_IMGS) {
          toast('最多放 ' + RESULT_MAX_IMGS + ' 张图片'); break;
        }
        if (!/^image\//.test(String(f.type || ''))) { toast('只能放图片文件'); continue; }
        if (f.size > 20 * 1024 * 1024) { toast('「' + (f.name || '图片') + '」太大了（20MB 内）'); continue; }
        try {
          const dataUrl = await readResultImage(f);
          if (Math.floor(dataUrl.length * 3 / 4) > 6 * 1024 * 1024) {
            toast('「' + (f.name || '图片') + '」压缩后还是太大，换一张或截图小一点'); continue;
          }
          draft.images.push({ name: f.name || 'image', mime: 'image/jpeg', dataUrl });
          draft.dirty = true;
          redraw();
        } catch (e) { toast('「' + (f.name || '图片') + '」读不出来，换一张试试'); }
      }
    } finally { if (setBusy) setBusy(false); }
  }
  function bindResultEditor(prefix, draft, saveFn, opts) {
    const ta = $('#' + prefix + '-text'), fileIn = $('#' + prefix + '-file'),
      pick = $('[data-result-pick="' + prefix + '"]'), save = $('#' + prefix + '-save');
    const thumbs = $('#' + prefix + '-thumbs'), wrap = $('#' + prefix + '-wrap');
    const allowPreview = !(opts && opts.noPreview);
    const redraw = () => {
      if (!thumbs) return;
      thumbs.innerHTML = resultThumbsHtml(prefix, draft);
      wireResultThumbs(prefix, draft, allowPreview);
    };
    const addFiles = files => addResultImageFiles(draft, files, busy => {
      if (pick) pick.disabled = busy;
      if (wrap) wrap.classList.toggle('fx-busy', busy);
    }, redraw);
    if (ta) ta.oninput = () => { draft.text = ta.value; draft.dirty = true; };
    if (thumbs) wireResultThumbs(prefix, draft, allowPreview);
    if (pick && fileIn) pick.onclick = () => fileIn.click();
    if (fileIn) fileIn.onchange = async () => {
      const files = Array.from(fileIn.files || []);
      fileIn.value = '';
      await addFiles(files);
    };
    if (wrap) {
      const hasFiles = e => {
        const dt = e && e.dataTransfer;
        if (!dt) return false;
        try { return Array.from(dt.types || []).indexOf('Files') >= 0; } catch (err) { return false; }
      };
      let dragDepth = 0;
      wrap.ondragenter = e => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        dragDepth += 1;
        wrap.classList.add('fx-drag');
      };
      wrap.ondragover = e => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        e.stopPropagation();
        try { e.dataTransfer.dropEffect = 'copy'; } catch (err) {}
        wrap.classList.add('fx-drag');
      };
      wrap.ondragleave = () => {
        dragDepth = Math.max(0, dragDepth - 1);
        if (!dragDepth) wrap.classList.remove('fx-drag');
      };
      wrap.ondrop = async e => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        e.stopPropagation();
        dragDepth = 0;
        wrap.classList.remove('fx-drag');
        await addFiles(e.dataTransfer ? e.dataTransfer.files : []);
      };
    }
    if (save) save.onclick = async () => {
      if (!saveFn) return;
      const old = save.textContent;
      save.disabled = true; save.textContent = '保存中…';
      try { await saveFn(draft); } finally {
        if (document.body.contains(save)) { save.disabled = false; save.textContent = old; }
      }
    };
  }
  async function saveResultDraft(prefix, at, draft, opts) {
    const allowPreview = !(opts && opts.noPreview);
    const images = [];
    for (const im of (draft.images || [])) {
      if (im.file) {
        images.push({ file: im.file, name: im.name || '', mime: im.mime || '' });
        continue;
      }
      const up = await api('POST', '/api/study/upload_image', { name: im.name || 'image', data: im.dataUrl });
      if (!up || !up.ok || !up.image) {
        toast((up && up.err) || '图片上传失败');
        return false;
      }
      images.push({ file: up.image.file, name: up.image.name || im.name || '', mime: up.image.mime || '' });
    }
    const text = String(draft.text || '').trim();
    const res = await applyQuiet('focus_result_save', { at, text, images });
    if (!res || !res.ok) {
      toast((res && res.err) || '成果保存失败');
      return false;
    }
    const saved = focusResultNorm(res.result || { text, images });
    draft.text = saved.text;
    draft.images = saved.images.slice();
    draft.dirty = false;
    const wrap = $('#' + prefix + '-thumbs');
    if (wrap) {
      wrap.innerHTML = resultThumbsHtml(prefix, draft);
      wireResultThumbs(prefix, draft, allowPreview);
    }
    if (!(opts && opts.quiet)) toast(res.summary || '成果已保存');
    return true;
  }
  function openFocusResultEditor(at) {
    at = Number(at);
    const r = (S.focusRounds || []).find(x => Number(x.at) === at);
    if (!r) { toast('这一轮专注记录找不到了'); return; }
    const key = 'round:' + at;
    const draft = resultDraft(key, r.result);
    modal(`<h3>${hasFocusResult(r.result) ? '改专注成果' : '记录专注成果'}</h3>
      <div class="meta" style="margin-bottom:10px"><span class="tag">${fmtDur(r.sec, r.min)}</span><span>${esc(r.todo || '自由专注')}</span></div>
      ${resultEditorHtml('mres', draft)}
      <div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
    $('#m_cancel').onclick = closeModal;
    bindResultEditor('mres', draft, async d => {
      const ok = await saveResultDraft('mres', at, d, { noPreview: true });
      if (ok) { delete RESULT_DRAFTS[key]; closeModal(); await refresh(); }
    }, { noPreview: true });
  }
  function focusRoundResultHtml(r) {
    const res = focusResultNorm(r.result);
    if (!hasFocusResult(res)) return '';
    return `<div class="fx-round-result">
      ${res.text.trim() ? `<div class="fx-result-text">${esc(res.text)}</div>` : ''}
      ${res.images.length ? resultImagesHtml(res.images, true) : ''}
    </div>`;
  }

  function renderFocus() {
    const ft = S.focusToday || { mins: 0, rounds: 0, week: 0 };
    const rounds = S.focusRounds || [];
    const wk = S.weekRounds || [];
    const days = {};
    wk.forEach(r => { days[r.d] = (days[r.d] || 0) + (r.min || 0); });
    const today = (S.now && S.now.date) || ymd(new Date());
    const live = S.focus || null;
    const plans = ((S.reviewPlans || {}).items || []);
    if (FOCUS_PLAN_ID && !byDateFlat(FOCUS_PLAN_ID)) setFocusPlan('');
    const sel = FOCUS_PLAN_ID ? byDateFlat(FOCUS_PLAN_ID) : null;
    const bars = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date(today + 'T00:00:00'); d.setDate(d.getDate() - i);
      const k = ymd(d), m = days[k] || 0;
      bars.push({ k, lb: WD[(d.getDay() + 6) % 7], m, today: k === today });
    }
    const max = Math.max(30, ...bars.map(b => b.m));
    let fxDraft = null;
    let html = '';
    if (live) {
      const livePlan = live.planId ? byDateFlat(live.planId) : null;
      const liveTodo = live.kind !== 'ck' && live.id ? (S.todos || []).find(t => t.id === live.id) : null;
      const liveCheckin = live.kind === 'ck'
        ? (S.checkinTasks || []).find(c => c.id === (live.todoId || live.id)) : null;
      const isCk = live.kind === 'ck';
      const up = fxIsCountup(live);
      const paused = !!(live.paused || live.status === 'paused');
      const shown = up ? fxElapsedSec(live) : fxRemain(live);
      const total = Number(live.totalSec || 0);
      const pct = !up && total ? Math.max(0, Math.min(100, (1 - shown / total) * 100)) : 0;
      fxDraft = resultDraft('live:' + live.at, live.result);
      if (!FX_ENDING && FX_AUTO_AT && FX_AUTO_AT !== live.at) FX_AUTO_AT = 0;
      html += `<div class="card fx-card fx-running"><h2>专注中 <span class="hint">${paused ? '已暂停，点「继续」接着计时' : (up ? '正计时中，不暂停会一直累计' : '正在计时')}${live.kind === 'plan' ? ' · 学习计划' : (isCk ? ' · 打卡专注' : '')}</span></h2>
        <div class="fx-layout">
          <div class="fx-clock">
            <div class="fx-bubble${paused ? ' paused' : ''}">
              <span class="bubble-fish bf1">${ICON('fish')}</span>
              <span class="bubble-fish bf2">${ICON('fish')}</span>
              <span class="bubble-spark bs1">${ICON('sparkle')}</span>
              <span class="bubble-spark bs2">${ICON('sparkle')}</span>
              <div class="fx-bubble-core">${ICON('whale', 'fx-bubble-whale')}<div class="fx-count" id="fc-countdown">${fmtMMSS(shown)}</div></div>
            </div>
            ${up ? '' : `<div class="bar fx-bar"><i id="fc-progress" style="width:${pct.toFixed(1)}%"></i></div>`}
            <div class="meta"><span class="tag">${esc(live.todo || '自由专注')}</span>${up ? `<span>正计时${paused ? '已暂停' : '中'}</span>` : `<span>本轮 ${esc(String(live.minutes || Math.round(total / 60)))} 分钟</span>`}${paused ? '<span class="tag warn">已暂停</span>' : ''}${isCk ? '<span class="tag warn">打卡模式</span>' : ''}</div>
            <div class="row" style="margin-top:12px">
              <button class="btn" id="fx-pause">${ICON(paused ? 'play' : 'pause')}${paused ? '继续' : '暂停'}</button>
              <button class="btn pri" id="fx-stop">${isCk ? '结束并打卡' : '结束专注'}</button>
              ${isCk ? `<button class="btn" id="fx-stop-lite" title="只记录专注时长，不给打卡习惯打今天的卡">${ICON('edit')}只结束不打卡</button>` : ''}
            </div>
            <div class="muted" style="margin-top:8px">${isCk ? '本轮是「打卡专注」：点「结束并打卡」会按实际时长记进专注统计，并顺手打上今天的卡；「只结束不打卡」只记时长。' : `正计时不暂停就一直往上加，可随时暂停或结束；结束会按实际专注时长记进专注统计${live.kind === 'plan' ? '和任务记录' : ''}里。`}</div>
          </div>
          <div class="fx-task${livePlan ? '' : ' fx-task-lite'}">
            <div class="fx-plan-kicker">${livePlan ? '正在学的计划' : (isCk ? '本轮打卡' : (liveTodo ? '本轮待办' : '本轮专注'))}</div>
            ${livePlan ? `<div class="fx-task-title">${esc(planLabel(livePlan))}</div>
              ${planMetaLine(livePlan, today)}
              <div class="fx-plan-content">
                <div class="pd-sec-h"><b>计划内容</b></div>
                ${livePlan.note ? `<div class="pd-note fx-plan-note">${esc(livePlan.note)}</div>` : '<div class="muted">这条计划没有写备注内容</div>'}
              </div>
              <div class="pd-sec-h"><b>小阶段</b><span class="muted">${stageStat(livePlan)}</span></div>
              ${planStageList(livePlan, 'fx-stage', false)}
              <div class="muted" style="margin-top:8px">打勾会立刻记录完成时间，并写进任务记录；下方「保存结果并完成任务」会同时完成整条计划并结束专注。</div>`
              : liveCheckin ? `<div class="fx-task-title">${esc(liveCheckin.name)}</div>
                <div class="meta"><span class="tag${liveCheckin.done ? ' ok' : ''}">${liveCheckin.done ? '今天已打卡' : '今天待打卡'}</span><span class="tag">连续 ${Number(liveCheckin.streak) || 0} 天</span><span>累计 ${Number(liveCheckin.total) || 0} 天</span></div>
                <div class="muted" style="margin-top:10px">这是「打卡专注」：结束后点「结束并打卡」会记时长并打卡；也可以在下方「保存结果并打卡」一边记成果一边结束专注并打勾。</div>
                <div class="row" style="margin-top:10px"><button class="btn sm" id="fx-go-checkin">${ICON('stamp')}去打卡页</button></div>`
              : liveTodo ? `<div class="fx-task-title">${esc(liveTodo.text || live.todo || '')}</div>
                <div class="meta">${todoDateTime(liveTodo).day ? `<span class="tag">${esc(todoDateTime(liveTodo).day)}</span>` : ''}${todoDateTime(liveTodo).hm ? `<span>${esc(todoDateTime(liveTodo).hm)}</span>` : ''}<span class="tag ok">待办专注中</span></div>
                <div class="muted" style="margin-top:10px">本轮从待办开始，下方「保存结果并完成任务」会保存成果、给待办打勾并结束专注；也可以只保存成果后回待办列表处理。</div>`
              : `<div class="fx-task-title">${esc(live.todo || '自由专注')}</div>
                <div class="muted">本轮没有关联学习计划或待办，自由专注；下方可以记下这轮成果。</div>`}
          </div>
        </div>
        ${resultEditorHtml('fxres', fxDraft, (isCk || liveTodo || livePlan || (live.kind === 'plan' && (live.planId || live.todoId)) || (live.id && live.kind !== 'ck'))
          ? { doneLabel: isCk ? '保存结果并打卡' : '保存结果并完成任务' } : null)}
      </div>`;
    } else {
      if (sel) {
        html += `<div class="card fx-card fx-standby"><h2>准备专注 <span class="hint">任务已就绪，点「开始专注」开始正计时</span></h2>
          <div class="fx-layout">
            <div class="fx-task">
              <div class="fx-plan-kicker">计划详情</div>
              <div class="fx-task-title">${esc(planLabel(sel))}</div>
              ${planMetaLine(sel, today)}
              <div class="fx-plan-content">
                <div class="pd-sec-h"><b>计划内容</b></div>
                ${sel.note ? `<div class="pd-note fx-plan-note">${esc(sel.note)}</div>` : '<div class="muted">这条计划没有写备注内容</div>'}
              </div>
              <div class="pd-sec-h"><b>小阶段</b><span class="muted">${stageStat(sel)}</span></div>
              ${planStageList(sel, 'fx-stage', false)}
              <div class="muted" style="margin-top:8px">开始前后都可以打勾小阶段；打勾会记下完成时间。</div>
            </div>
            <div class="fx-start-side">
              <button class="btn pri" id="fx-start-plan">${ICON('play')}开始专注</button>
              <button class="btn" id="fx-cancel-pick">${ICON('refresh')}换个任务</button>
              <button class="btn" id="fx-detail-btn">${ICON('book')}看完整详情</button>
              <div class="muted">开始后从 00:00 正计时，不暂停就一直增加；可随时暂停或结束，结束时按实际时长记录。</div>
            </div>
          </div></div>`;
      } else if (plans.some(p => !p.done)) {
        const open = plans.filter(p => !p.done).slice().sort((a, b) =>
          String(a.date || '9999').localeCompare(String(b.date || '9999'))
          || (Number(b.priority || 0) - Number(a.priority || 0)));
        html += `<div class="card fx-card"><h2>选择任务进入专注 <span class="hint">也可以去「学习计划」点任务上的「专注」或进入详情</span></h2>
          <div class="row"><select id="fx-pick" class="grow">${open.map(p =>
            `<option value="${esc(p.id)}">${esc(planLabel(p))}${p.date ? ' · ' + esc(p.date) : ''}${p.at ? ' ' + esc(String(p.at).slice(11, 16)) : ''}</option>`).join('')}</select>
            <button class="btn pri" id="fx-pick-go">${ICON('check')}选定任务</button></div></div>`;
      } else {
        html += `<div class="card fx-card"><h2>开始专注 <span class="hint">还没有未完成的学习计划，可以先自由专注</span></h2>
          <div class="muted">去「学习计划」加一条任务后，点任务上的「专注」或「详情 → 进入专注」，就能带着任务细节和小阶段开始计时。</div></div>`;
      }
      html += `<div class="card fx-card"><h2>自由专注 / 其他待办 <span class="hint">留空=自由专注；填内容会绑定一条待办，开始后正计时</span></h2>
        <div class="row"><input id="fc-task" class="grow" placeholder="这次专注做什么（可留空）">
          <button class="btn pri" id="fc-start">${ICON('play')}开始</button></div></div>`;
    }
    const maxReal = Math.max(0, ...bars.map(b => b.m));
    html += `<div class="card wk-wrap"><h2>近 7 天专注 <span class="hint">今日 ${ft.mins} 分钟 · 本周 ${ft.week} 分钟</span></h2>
      <div class="wk">${bars.map(b => `<div class="wk-col${b.today ? ' today' : ''}"><div class="b" style="height:${Math.max(3, Math.round(b.m / max * 100))}%" title="${b.k} ${b.m} 分钟">${b.m > 0 && b.m === maxReal ? `<span class="wk-whale">${ICON('whale')}</span>` : ''}</div><div class="wk-lb">${b.lb} ${b.m || ''}</div></div>`).join('')}</div></div>`;
    html += `<div class="card"><h2>今天的专注轮次 <span class="hint">${rounds.length} 轮 · 按实际专注时长记录</span></h2>`;
    html += rounds.length ? rounds.map(r => {
      const rp = r.planId ? byDateFlat(r.planId) : null;
      const isCk = r.kind === 'ck';
      const hasRes = hasFocusResult(r.result);
      return `<div class="item fx-round"><div class="body">
        <div class="t">${esc(r.todo || '自由专注')}${rp ? ' <span class="tag">学习计划</span>' : ''}${isCk ? ' <span class="tag warn">打卡</span>' : ''}</div>
        <div class="meta"><span class="tag">${ICON('clock')}${fmtDur(r.sec, r.min)}</span>
          ${rp ? `<button class="btn sm" data-op="fx-open-plan" data-id="${esc(rp.id)}">${ICON('book')}看任务</button>` : ''}
          ${isCk ? `<button class="btn sm" data-op="fx-open-checkin">${ICON('stamp')}去打卡页</button>` : ''}
          <button class="btn sm" data-op="fx-result-edit" data-at="${esc(String(r.at))}">${ICON('edit')}${hasRes ? '改成果' : '记成果'}</button></div>
        ${focusRoundResultHtml(r)}
        </div></div>`;
    }).join('') : emptyHtml('今天还没开始专注', '点上面的「开始」或挑一条任务出发');
    html += `</div>`;
    const typingId = document.activeElement && document.activeElement.id === 'fxres-text' ? 'fxres-text' : '';
    const typingStart = typingId ? document.activeElement.selectionStart : 0;
    const typingEnd = typingId ? document.activeElement.selectionEnd : 0;
    $('#view').innerHTML = html;

    if (live) {
      $('#fx-pause').onclick = async () => {
        const paused = !!(live.paused || live.status === 'paused');
        const x = paused ? await apply('focus_resume', { at: live.at })
          : await apply('focus_pause', { at: live.at });
        if (x && x.ok) { toast(paused ? '继续专注，正计时接着走' : '已暂停，点「继续」接着计时'); await refresh(); }
      };
      $('#fx-stop').onclick = () => stopFocus(live, live.kind === 'ck');
      if ($('#fx-stop-lite')) $('#fx-stop-lite').onclick = () => stopFocus(live, false);
      if ($('#fx-go-checkin')) $('#fx-go-checkin').onclick = () => switchView('checkin');
      if (fxDraft) bindResultEditor('fxres', fxDraft, async d => {
        const ok = await saveResultDraft('fxres', live.at, d, {});
        if (ok) await refresh();
      }, {});
      if ($('#fxres-save-done')) $('#fxres-save-done').onclick = () => completeFocusTask(live, live.kind === 'ck');
    } else {
      if ($('#fx-pick-go')) $('#fx-pick-go').onclick = () => {
        const id = $('#fx-pick').value;
        if (id) { setFocusPlan(id); renderFocus(); }
      };
      if ($('#fx-start-plan')) {
        $('#fx-start-plan').onclick = async () => {
          if (S.focus) { toast('已有一轮专注在进行'); return; }
          if (!sel) return;
          const r = await apply('focus_start', { plan_id: sel.id, countup: true });
          if (r && r.ok) { toast('专注开始，正计时中'); await refresh(); }
        };
        $('#fx-cancel-pick').onclick = () => { setFocusPlan(''); renderFocus(); };
        $('#fx-detail-btn').onclick = () => openPlanDetail(sel.id);
      }
      if ($('#fc-start')) {
        $('#fc-start').onclick = async () => {
          if (S.focus) { toast('已有一轮专注在进行'); return; }
          const task = ($('#fc-task').value || '').trim();
          const r = await apply('focus_start', { free: !task, text: task, countup: true });
          if (r && r.ok) { toast('专注开始，正计时中'); await refresh(); }
        };
        if ($('#fc-task')) $('#fc-task').onkeydown = e => { if (e.key === 'Enter') $('#fc-start').click(); };
      }
    }
    $$('[data-op="fx-stage"]').forEach(b => b.onclick = async () => {
      const x = await apply('review_stage_toggle', { id: b.dataset.plan, stage_id: b.dataset.stage });
      if (x && x.ok) { toast(x.summary || '已记录'); await refresh(); }
    });
    $$('[data-op="fx-open-plan"]').forEach(b => b.onclick = () => openPlanDetail(b.dataset.id));
    $$('[data-op="fx-open-checkin"]').forEach(b => b.onclick = () => switchView('checkin'));
    $$('[data-op="fx-result-edit"]').forEach(b => b.onclick = () => openFocusResultEditor(b.dataset.at));
    $$('#view .fx-round-result img.fx-thumb').forEach(img => img.onclick = () =>
      previewResultImage(img.dataset.previewSrc || img.getAttribute('src')));
    if (typingId) {
      const ta = $('#' + typingId);
      if (ta) {
        ta.focus();
        try { ta.setSelectionRange(typingStart, typingEnd); } catch (e) {}
      }
    }
  }
  async function stopFocus(live, markCheckin) {
    if (FX_ENDING || !live) return;
    FX_ENDING = true;
    const btn = $('#fx-stop'), lite = $('#fx-stop-lite');
    if (btn) btn.disabled = true;
    if (lite) lite.disabled = true;
    try {
      const draft = RESULT_DRAFTS['live:' + live.at];
      if (draft && draft.dirty) {
        const saved = await saveResultDraft('fxres', live.at, draft, {});
        if (!saved) return;
      }
      const r = await applyQuiet('focus_end', { at: live.at });
      if (r && r.ok) {
        let extra = '';
        if (r.rec) {
          if (markCheckin) {
            const dec = await applyQuiet('focus_decide', { action: 'done', at: r.rec.at });
            if (dec && dec.ok) extra = '，' + (dec.summary || '打卡已打上');
            else extra = '，打卡没打上' + (dec && dec.err ? '：' + dec.err : '');
          } else {
            await applyQuiet('focus_decide', { action: 'later', at: r.rec.at });
          }
        }
        const sec = Number((r.rec && r.rec.sec) != null ? r.rec.sec : (r.seconds || 0)) || 0;
        toast('专注已记录' + (sec > 0 ? '（' + fmtDur(sec, Math.floor(sec / 60)) + '）' : '') + extra);
        await refresh();
      } else if (r && (r.code === 'E_NO_ROUND' || r.code === 'E_NO_END' || r.code === 'E_STALE')) {
        await refresh();
      } else if (r) toast(r.err || '结束专注失败');
    } catch (e) { toast('结束专注失败，请稍后再试'); }
    finally {
      FX_ENDING = false;
      if (btn) btn.disabled = false;
      if (lite) lite.disabled = false;
    }
  }
  async function completeFocusTask(live, isCk) {
    if (FX_ENDING || !live) return;
    FX_ENDING = true;
    const btn = $('#fxres-save-done'), save = $('#fxres-save'), stop = $('#fx-stop'), lite = $('#fx-stop-lite');
    [btn, save, stop, lite].forEach(b => { if (b) b.disabled = true; });
    try {
      const draft = RESULT_DRAFTS['live:' + live.at];
      if (draft && draft.dirty) {
        const saved = await saveResultDraft('fxres', live.at, draft, { quiet: true });
        if (!saved) return;
      }
      const r = await applyQuiet('focus_end', { at: live.at });
      if (r && r.ok) {
        let extra = '';
        if (r.rec) {
          const dec = await applyQuiet('focus_decide', { action: 'done', at: r.rec.at });
          if (dec && dec.ok) extra = '，' + (dec.summary || (isCk ? '已打卡' : '任务已完成'));
          else extra = '，' + (isCk ? '打卡没打上' : '任务没打上勾') + (dec && dec.err ? '：' + dec.err : '');
        }
        const sec = Number((r.rec && r.rec.sec) != null ? r.rec.sec : (r.seconds || 0)) || 0;
        const hasResult = !!(draft && (String(draft.text || '').trim() || (draft.images || []).length));
        toast('专注已记录' + (sec > 0 ? '（' + fmtDur(sec, Math.floor(sec / 60)) + '）' : '')
          + (hasResult ? '，成果已保存' : '') + extra);
        await refresh();
      } else if (r && (r.code === 'E_NO_ROUND' || r.code === 'E_NO_END' || r.code === 'E_STALE')) {
        await refresh();
      } else if (r) toast(r.err || '结束专注失败');
    } catch (e) { toast('结束专注失败，请稍后再试'); }
    finally {
      FX_ENDING = false;
      [btn, save, stop, lite].forEach(b => { if (b && document.body.contains(b)) b.disabled = false; });
    }
  }
  function updateFocusCountdown() {
    if (VIEW !== 'focus' || FX_ENDING) return;
    const live = S.focus;
    if (!live) return;
    const el = $('#fc-countdown');
    if (fxIsCountup(live)) {
      if (el) el.textContent = fmtMMSS(fxElapsedSec(live));
      return;
    }
    if (!live.endsAt || live.status === 'paused' || live.paused) return;
    const left = fxRemain(live);
    if (el) el.textContent = fmtMMSS(left);
    const total = Number(live.totalSec || 0);
    const bar = $('#fc-progress');
    if (bar && total) bar.style.width = Math.max(0, Math.min(100, (1 - left / total) * 100)).toFixed(1) + '%';
    if (left <= 0) autoEndFocus(live);
  }
  async function autoEndFocus(live) {
    if (FX_ENDING || !live || FX_AUTO_AT === live.at) return;
    FX_AUTO_AT = live.at;
    FX_ENDING = true;
    try {
      const draft = RESULT_DRAFTS['live:' + live.at];
      if (draft && draft.dirty) await saveResultDraft('fxres', live.at, draft, { quiet: true });
      const r = await applyQuiet('focus_end', { at: live.at });
      if (r && r.ok) {
        if (r.rec) await applyQuiet('focus_decide', { action: 'later', at: r.rec.at });
        toast('专注已记录');
        await refresh();
      } else if (r && (r.code === 'E_NO_END' || r.code === 'E_NOTFOUND')) {
        await refresh();
      } else {
        toast((r && r.err) || '结束专注失败');
        FX_AUTO_AT = 0;
      }
    } catch (e) { FX_AUTO_AT = 0; } finally { FX_ENDING = false; }
  }

export { renderFocus, updateFocusCountdown };
