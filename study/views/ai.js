/* 视图 7：AI 与外部接入。 */
import { $, esc, ICON } from '../dom.js';
import { S, getToken } from '../state.js';
import { api, refresh } from '../api.js';
import { toast, modal, closeModal } from '../ui.js';

  function renderAI() {
    const base = S.apiBase || ('http://127.0.0.1:' + (S.port || 18761));
    let html = `<div class="card"><h2>接口与 AI 接入</h2>
      <div class="contract-hero"><span class="contract-seal">${ICON('whale')}</span><div><b>鲸鱼娘的魔法契约书</b><span>把本机接口交给值得信赖的 AI 伙伴，一起照看星海手账。</span></div></div>
      <p class="muted">学习平台和桌宠共用同一份数据。桌宠的模型可以只做简单提醒和陪伴（读「今日提醒」即可），不用根据笔记生成整份计划；所有功能也都能通过本机 REST / MCP 接口读写。</p>
      <div class="field" style="margin-top:12px"><label>MCP 地址（支持 MCP 的客户端直接挂这个）</label><div class="code">${esc(base)}/mcp</div></div>
      <div class="field"><label>本机 token（请求头 X-Study-Token，重置后旧的立即失效）</label><div class="code">${esc(getToken())}</div></div>
      <div class="row" style="margin-top:8px"><button class="btn" id="ai-export">${ICON('download')}导出计划 JSON</button><button class="btn" id="ai-import">${ICON('upload')}粘贴导入计划</button><button class="btn" id="ai-skill">${ICON('book')}查看 AI 接入说明</button></div></div>`;
    html += `<div class="card"><h2>接口速查 <span class="hint">完整清单：GET /api/study/capabilities（REST + MCP 工具）</span></h2><div class="code">GET  ${esc(base)}/api/study/today     今日提醒汇总（待办/打卡/错题/计划/倒数日/课程/专注）
GET  ${esc(base)}/api/study/state     读取全部学习数据
GET  ${esc(base)}/api/study/review    只读学习计划（含小阶段 stages / 记录 records）
POST ${esc(base)}/api/study/review/add|update|done|delete        学习计划增改/完成/删
POST ${esc(base)}/api/study/review/plan|shift               让 AI 排计划 / 顺延逾期
POST ${esc(base)}/api/study/review/stage_add|stage_toggle|stage_delete 小阶段
GET  ${esc(base)}/api/study/todos     只读待办（含今天/逾期）
GET  ${esc(base)}/api/study/todo/detail?id=  待办详情（全部子项）
POST ${esc(base)}/api/study/todo/add|update|done|delete          待办增改/完成/删
POST ${esc(base)}/api/study/todo/entry_add|entry_toggle|entry_delete 待办子项
GET  ${esc(base)}/api/study/checkins  只读打卡（?id= 看单个详情）
POST ${esc(base)}/api/study/checkin/add|mark|rename|delete       打卡习惯
POST ${esc(base)}/api/study/checkin/focus   用打卡习惯开始专注模式（正计时）
GET  ${esc(base)}/api/study/mistakes  错题与疑惑（?kind=mistake|doubt&category=&tag=&q=&due=1）
GET  ${esc(base)}/api/study/mistake/detail?id=  或 /api/study/mistakes/&lt;id&gt; 看详情
POST ${esc(base)}/api/study/mistake/add|update|review|delete     错题/疑惑（可带 category/tags）
GET  ${esc(base)}/api/study/focus     专注状态、今日轮次与成果
POST ${esc(base)}/api/study/focus/start|pause|resume|end|cancel|result_save|decide
GET  ${esc(base)}/api/study/courses|goals|dues|daylog             其他模块只读
POST ${esc(base)}/api/study/apply     统一写入（带 op_id 幂等；也可直接走上面便捷路径）
GET  ${esc(base)}/api/study/export    导出学习计划与待办
POST ${esc(base)}/api/study/import    一键导入计划 JSON
POST ${esc(base)}/mcp                 MCP（tools/list、tools/call；含 study_today 等）
GET  ${esc(base)}/api/study/capabilities  查看所有 REST 路径和 MCP 工具说明</div>
      <p class="muted" style="margin-top:10px">只监听 127.0.0.1，不联网；token 在桌宠「更多设置 → 学习平台接口」里可重置。</p></div>`;
    $('#view').innerHTML = html;
    $('#ai-skill').onclick = async () => {
      const r = await fetch('/study_skill.md?v=10');
      const txt = r.ok ? await r.text() : '（读取失败，请确认 study_skill.md 在程序目录里）';
      modal(`<h3>AI 接入说明（可直接复制给外部 AI）</h3>
        <div class="code" style="max-height:340px">${esc(txt)}</div>
        <div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
      $('#m_cancel').onclick = closeModal;
    };
    $('#ai-export').onclick = async () => {
      const r = await api('GET', '/api/study/export');
      modal(`<h3>导出计划 JSON</h3><div class="code">${esc(JSON.stringify(r.plan, null, 2))}</div>
        <div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
      $('#m_cancel').onclick = closeModal;
    };
    $('#ai-import').onclick = () => {
      modal(`<h3>导入计划 JSON</h3><p class="muted">粘贴 AI 生成的学习平台计划 JSON，幂等合入，不会重复。</p>
        <textarea id="im-json" style="min-height:160px" placeholder='{"format":"whalepet-study-plan","reviewPlans":[...],"todos":[...]}'></textarea>
        <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">导入</button></div>`);
      $('#m_cancel').onclick = closeModal;
      $('#m_ok').onclick = async () => {
        let plan; try { plan = JSON.parse($('#im-json').value); } catch (e) { toast('JSON 格式不对'); return; }
        const r = await api('POST', '/api/study/import', { plan });
        if (r.ok) { closeModal(); toast('导入完成'); await refresh(); }
        else {
          if (r.review && r.review.ok) await refresh();
          const msg = r.err || ((r.errors || []).join('；') || '导入失败');
          toast(msg.slice(0, 140));
        }
      };
    };
  }

export { renderAI };
