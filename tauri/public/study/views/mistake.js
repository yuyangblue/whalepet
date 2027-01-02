/* 视图 4：错题与疑惑（标签 / 分类 / 详情 / 编辑）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import { S, mistakeKind, mistakeKindLabel, mistakeCategory, mistakeTags } from '../state.js';
import { apply, refresh } from '../api.js';
import { toast, modal, closeModal } from '../ui.js';
import { mdInline, mdBlock } from '../md.js';

let SUBJECT = '';     // 错题/疑惑科目筛选
let MK_KIND = '';     // ''=全部, mistake=错题, doubt=疑惑
let MK_CATEGORY = ''; // 分类筛选
let MK_TAG = '';      // 标签筛选
let MK_ADD_KIND = 'mistake';
let MK_ADD_OPEN = false;
const MK_CATEGORY_DEFAULTS = ['概念', '计算', '审题', '思路', '公式', '记忆', '其他'];

  function mkCatOptions(selected) {
    const list = Array.from(new Set(MK_CATEGORY_DEFAULTS.concat(selected ? [selected] : [])));
    return list.map(c => `<option value="${esc(c)}"></option>`).join('');
  }
  function mkTagsHtml(tags) {
    return tags.length ? `<div class="mk-tags">${tags.map(t => `<span class="mk-tag">#${esc(t)}</span>`).join('')}</div>` : '';
  }

  function renderMistake() {
    const all = S.mistakes || [];
    const active = all.filter(m => !m.archived);
    const nMis = active.filter(m => mistakeKind(m) === 'mistake').length;
    const nDou = active.filter(m => mistakeKind(m) === 'doubt').length;
    const nArch = all.filter(m => m.archived).length;
    const subjects = Array.from(new Set(all.map(m => m.subject))).sort();
    const categories = Array.from(new Set(all.map(m => mistakeCategory(m)))).sort((a, b) => {
      if (a === '未分类') return 1; if (b === '未分类') return -1; return a.localeCompare(b, 'zh');
    });
    const allTags = Array.from(new Set(all.reduce((acc, m) => acc.concat(mistakeTags(m)), []))).sort((a, b) => a.localeCompare(b, 'zh'));
    const list = all.filter(m => (!MK_KIND || mistakeKind(m) === MK_KIND)
      && (!SUBJECT || m.subject === SUBJECT)
      && (!MK_CATEGORY || mistakeCategory(m) === MK_CATEGORY)
      && (!MK_TAG || mistakeTags(m).indexOf(MK_TAG) >= 0));
    const addDoubt = MK_ADD_KIND === 'doubt';
    const filtering = !!(MK_KIND || SUBJECT || MK_CATEGORY || MK_TAG);
    let html = `<div class="card fold-card${MK_ADD_OPEN ? ' open' : ''}"><h2 class="fold-head" role="button" tabindex="0" aria-expanded="${MK_ADD_OPEN}">记一条错题或疑惑<span class="fold-mark"><i>›</i>${MK_ADD_OPEN ? '收起' : '展开'}</span></h2>
      <div class="fold-body">
      <div class="row"><span class="chips" style="margin:0"><span class="chip${!addDoubt ? ' on' : ''}" data-add-kind="mistake">错题</span><span class="chip${addDoubt ? ' on' : ''}" data-add-kind="doubt">疑惑</span></span>
        <input id="mk-subject" style="width:120px" placeholder="科目"><input id="mk-text" class="grow" placeholder="${addDoubt ? '哪里没弄懂/卡在哪' : '题目/错在哪'}"><button class="btn pri" id="mk-add">${ICON('starfish')}记下</button></div>
      <div class="row" style="margin-top:8px">
        <input id="mk-why" class="grow" placeholder="${addDoubt ? '我的疑问/想查什么（可选）' : '原因 / 正确思路（可选）'}">
        <input id="mk-category" list="mk-cat-list" style="width:130px" placeholder="分类（可选）">
        <datalist id="mk-cat-list">${mkCatOptions('')}</datalist>
        <input id="mk-tags" style="width:230px" placeholder="标签，逗号分隔（如 极限,易错）">
      </div>
      <div class="muted" style="margin-top:6px">${addDoubt ? '疑惑也按 1/3/7/15/30 天提醒回看，弄懂一遍推一档。' : '错题按 1/3/7/15/30 天提醒复习，过一遍推一档。'}填了分类/标签后可按它们筛选，点条目可看详情、编辑。内容支持 Markdown（**粗体**、行内代码、- 列表），多行可在详情编辑里写。</div></div></div>`;
    html += `<div class="card"><h2>错题与疑惑 <span class="hint">${nMis} 道错题 · ${nDou} 条疑惑在复习 · ${nArch} 道已记住${filtering ? ' · 当前筛出 ' + list.length + ' 条' : ''}</span></h2>
      <div class="chips"><span class="chip${!MK_KIND ? ' on' : ''}" data-kind="">全部</span><span class="chip${MK_KIND === 'mistake' ? ' on' : ''}" data-kind="mistake">错题 ${nMis}</span><span class="chip${MK_KIND === 'doubt' ? ' on' : ''}" data-kind="doubt">疑惑 ${nDou}</span></div>
      <div class="chips" style="margin-top:0"><span class="muted mk-filter-lb">科目</span><span class="chip${!SUBJECT ? ' on' : ''}" data-sub="">全部</span>${subjects.map(s =>
        `<span class="chip${SUBJECT === s ? ' on' : ''}" data-sub="${esc(s)}">${esc(s)}</span>`).join('')}</div>
      <div class="chips" style="margin-top:0"><span class="muted mk-filter-lb">分类</span><span class="chip${!MK_CATEGORY ? ' on' : ''}" data-cat="">全部</span>${categories.map(c =>
        `<span class="chip${MK_CATEGORY === c ? ' on' : ''}" data-cat="${esc(c)}">${esc(c)}</span>`).join('')}</div>
      <div class="chips" style="margin-top:0"><span class="muted mk-filter-lb">标签</span><span class="chip${!MK_TAG ? ' on' : ''}" data-tag="">全部</span>${allTags.length ? allTags.map(t =>
        `<span class="chip${MK_TAG === t ? ' on' : ''}" data-tag="${esc(t)}">#${esc(t)}</span>`).join('') : '<span class="muted">还没有标签</span>'}</div>`;
    html += list.length ? list.map((m, idx) => {
      const kind = mistakeKind(m), label = mistakeKindLabel(m), tags = mistakeTags(m);
      return `<div class="item mk-card mk-tone-${idx % 5}${m.archived ? ' done' : ''}">
        <div class="body mk-body" data-op="mk-open" data-id="${esc(m.id)}" role="button" tabindex="0" title="点开看详情">
          <span class="mk-sticker">${ICON(kind === 'doubt' ? 'shell' : 'starfish')}</span>
          <div class="t">${mdInline(m.text)}</div>
          ${m.why ? `<div class="muted mk-why">${mdInline(m.why)}</div>` : ''}
          <div class="meta"><span class="tag${kind === 'doubt' ? ' warn' : ''}">${label}</span><span class="tag">${esc(m.subject)}</span>
            <span class="tag cat">${esc(mistakeCategory(m))}</span>
            ${m.archived ? '<span class="tag ok">已记住</span>' : `<span class="tag${m.due ? ' warn' : ''}">${ICON('bell')}${m.due ? '今天该过' : (m.next ? m.next + ' 再过' : '待排')}</span>`}
            <span>第 ${m.stage} 档 · 过了 ${m.hits} 次</span></div>
          ${mkTagsHtml(tags)}
        </div><div class="ops">
          ${m.archived ? '' : `<button class="btn sm" data-op="mk-review" data-id="${esc(m.id)}">${ICON('refresh')}过一遍</button>`}
          <button class="btn sm" data-op="mk-detail" data-id="${esc(m.id)}">${ICON('eye')}详情</button>
          <button class="btn sm danger" data-op="mk-del" data-id="${esc(m.id)}">${ICON('trash')}删</button></div></div>`;
    }).join('') : emptyHtml(all.length ? (filtering ? '这个筛选下还没有记录' : '还没有错题或疑惑') : '还没有错题或疑惑', '把错过的小海星收进收藏卡里吧');
    html += `</div>`;
    $('#view').innerHTML = html;
    const mkFold = $('#view .fold-head');
    if (mkFold) {
      const toggleFold = () => { MK_ADD_OPEN = !MK_ADD_OPEN; renderMistake(); };
      mkFold.onclick = toggleFold;
      mkFold.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleFold(); } };
    }
    $$('.chip[data-add-kind]').forEach(c => c.onclick = () => {
      MK_ADD_KIND = c.dataset.addKind === 'doubt' ? 'doubt' : 'mistake';
      const doubt = MK_ADD_KIND === 'doubt';
      $$('.chip[data-add-kind]').forEach(x => x.classList.toggle('on', x.dataset.addKind === MK_ADD_KIND));
      $('#mk-text').placeholder = doubt ? '哪里没弄懂/卡在哪' : '题目/错在哪';
      $('#mk-why').placeholder = doubt ? '我的疑问/想查什么（可选）' : '原因 / 正确思路（可选）';
    });
    $('#mk-add').onclick = async () => {
      const subject = $('#mk-subject').value.trim(), text = $('#mk-text').value.trim(), why = $('#mk-why').value.trim();
      const category = $('#mk-category').value.trim(), tags = $('#mk-tags').value.trim();
      if (!text) { toast(MK_ADD_KIND === 'doubt' ? '先写清哪里没弄懂' : '先写清是哪道题'); return; }
      const r = await apply('mistake_add', { subject, text, why, category, tags, item_kind: MK_ADD_KIND });
      if (r.ok) {
        $('#mk-text').value = ''; $('#mk-why').value = ''; $('#mk-category').value = ''; $('#mk-tags').value = '';
        MK_KIND = '';
        if (SUBJECT && SUBJECT !== (subject || '未分类')) SUBJECT = '';
        if (MK_CATEGORY && MK_CATEGORY !== ((category || '').trim() || '未分类')) MK_CATEGORY = '';
        if (MK_TAG && tags.toUpperCase().indexOf(MK_TAG.toUpperCase()) < 0 && tags.indexOf(MK_TAG) < 0) MK_TAG = '';
        toast(r.summary); await refresh();
      } else if (r) toast(r.err || r.summary || '没记上');
    };
    $$('.chip[data-kind]').forEach(c => c.onclick = () => { MK_KIND = c.dataset.kind; renderMistake(); });
    $$('.chip[data-sub]').forEach(c => c.onclick = () => { SUBJECT = c.dataset.sub; renderMistake(); });
    $$('.chip[data-cat]').forEach(c => c.onclick = () => { MK_CATEGORY = c.dataset.cat; renderMistake(); });
    $$('.chip[data-tag]').forEach(c => c.onclick = () => { MK_TAG = c.dataset.tag; renderMistake(); });
    $$('[data-op="mk-open"], [data-op="mk-detail"]').forEach(el => {
      const open = e => {
        if (e) { e.stopPropagation(); if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return; e.preventDefault(); }
        openMistakeDetail(el.dataset.id);
      };
      el.onclick = open;
      if (el.dataset.op === 'mk-open') el.onkeydown = open;
    });
    $$('[data-op="mk-review"]').forEach(b => b.onclick = async () => {
      const r = await apply('mistake_review', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
    $$('[data-op="mk-del"]').forEach(b => b.onclick = async () => {
      const m = (S.mistakes || []).find(x => x.id === b.dataset.id);
      const label = m ? mistakeKindLabel(m) : '记录';
      if (!confirm('删掉这条' + label + '？')) return;
      const r = await apply('mistake_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
  }
  function openMistakeDetail(id) {
    const m = (S.mistakes || []).find(x => x.id === id);
    if (!m) { toast('这条记录找不到了'); return; }
    const kind = mistakeKind(m), label = mistakeKindLabel(m), tags = mistakeTags(m);
    const status = m.archived ? '<span class="tag ok">已记住</span>'
      : `<span class="tag${m.due ? ' warn' : ''}">${m.due ? '今天该过' : (m.next ? esc(m.next) + ' 再过' : '待排')}</span>`;
    modal(`<h3>${label}详情</h3>
      <div class="mk-detail-hero"><span class="tag${kind === 'doubt' ? ' warn' : ''}">${label}</span>
        <span class="tag">${esc(m.subject || '未分类')}</span><span class="tag cat">${esc(mistakeCategory(m))}</span>${status}</div>
      <div class="spread-book">
        <section class="spread-page left">
          <div class="mk-section-t">${ICON(kind === 'doubt' ? 'shell' : 'starfish')}${kind === 'doubt' ? '疑惑内容' : '题目 / 错处'}</div>
          <div class="mk-detail-block mk-md">${mdBlock(m.text || '')}</div>
          <div class="field"><label>标签</label><div class="mk-detail-tags">${tags.length ? tags.map(t => `<span class="tag">#${esc(t)}</span>`).join('') : '<span class="muted">暂无标签</span>'}</div></div>
        </section>
        <section class="spread-page right">
          <div class="mk-section-t">${ICON('magic')}${kind === 'doubt' ? '疑问 / 卡点' : '错因 / 正确思路'}</div>
          <div class="mk-detail-block mk-md${m.why ? '' : ' muted'}">${m.why ? mdBlock(m.why) : '还没写'}</div>
          <div class="field"><label>复习进度</label><div class="mk-detail-progress"><span>第 ${Number(m.stage) || 0} 档</span><span>过了 ${Number(m.hits) || 0} 次</span>${m.next ? `<span>下次 ${esc(m.next)}</span>` : ''}${m.at ? `<span>记于 ${esc(String(m.at).slice(0, 10))}</span>` : ''}${m.lastAt ? `<span>上次 ${esc(String(m.lastAt).replace('T', ' ').slice(0, 16))}</span>` : ''}</div></div>
        </section>
      </div>
      <div class="foot mk-detail-foot">
        ${m.archived ? '' : `<button class="btn" id="mkd-review">${ICON('refresh')}过一遍</button>`}
        <button class="btn" id="mkd-edit">${ICON('edit')}编辑</button>
        <button class="btn danger" id="mkd-del">${ICON('trash')}删除</button>
        <button class="btn" id="mkd-close">关闭</button></div>`, 'modal-wide spread-modal');
    $('#mkd-close').onclick = closeModal;
    $('#mkd-edit').onclick = () => openMistakeEdit(id);
    $('#mkd-del').onclick = async () => {
      if (!confirm('删掉这条' + label + '？')) return;
      const r = await apply('mistake_delete', { id });
      if (r.ok) { closeModal(); toast(r.summary); await refresh(); }
    };
    if ($('#mkd-review')) $('#mkd-review').onclick = async () => {
      const r = await apply('mistake_review', { id });
      if (r.ok) { toast(r.summary); await refresh(); openMistakeDetail(id); }
    };
  }
  function openMistakeEdit(id) {
    const m = (S.mistakes || []).find(x => x.id === id);
    if (!m) { toast('这条记录找不到了'); return; }
    const kind = mistakeKind(m), label = mistakeKindLabel(m), tags = mistakeTags(m);
    modal(`<h3>编辑${label}</h3>
      <div class="f2"><div class="field"><label>类型</label><select id="mke-kind">
          <option value="mistake"${kind === 'mistake' ? ' selected' : ''}>错题</option>
          <option value="doubt"${kind === 'doubt' ? ' selected' : ''}>疑惑</option></select></div>
        <div class="field"><label>科目</label><input id="mke-subject" value="${esc(m.subject || '')}" placeholder="未分类"></div></div>
      <div class="f2"><div class="field"><label>分类</label><input id="mke-cat" list="mke-cat-list" value="${esc(m.category || '')}" placeholder="未分类"><datalist id="mke-cat-list">${mkCatOptions(m.category || '')}</datalist></div>
        <div class="field"><label>标签（逗号分隔）</label><input id="mke-tags" value="${esc(tags.join(', '))}" placeholder="如 极限, 易错"></div></div>
      <div class="field"><label>${kind === 'doubt' ? '疑惑内容' : '题目 / 错处'}</label><textarea id="mke-text" placeholder="写清内容">${esc(m.text || '')}</textarea></div>
      <div class="field"><label>${kind === 'doubt' ? '疑问 / 想查什么（可选）' : '错因 / 正确思路（可选）'}</label><textarea id="mke-why" placeholder="可选">${esc(m.why || '')}</textarea></div>
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">保存修改</button></div>`);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      const text = $('#mke-text').value.trim();
      if (!text) { toast('内容不能空着'); return; }
      const r = await apply('mistake_update', {
        id, text, why: $('#mke-why').value.trim(),
        subject: $('#mke-subject').value.trim() || '未分类',
        item_kind: $('#mke-kind').value, category: $('#mke-cat').value.trim(),
        tags: $('#mke-tags').value.trim()
      });
      if (r.ok) { toast(r.summary || '已保存'); await refresh(); openMistakeDetail(id); }
      else if (r) toast(r.err || r.summary || '保存失败');
    };
  }

export { renderMistake };
