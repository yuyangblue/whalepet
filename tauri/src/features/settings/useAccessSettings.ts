import { reactive, ref } from 'vue';
import { getJson, postJson } from '../../shared/api';
import type { Msg } from './types';

/* ---------- 权限设置 / 定时任务 / 文件与搜索 / 备份与诊断 ---------- */
export function useAccessSettings() {
  /* 权限设置 */
  const approval = reactive<{ mode: string; warning: string; catalog: Array<{ key: string; label: string; on: boolean }> }>({
    mode: 'safe', warning: '', catalog: [],
  });
  async function loadApproval() {
    try {
      const d = await getJson<{
        ok: boolean; mode?: string; warning?: string;
        catalog?: Array<{ key: string; label: string; on: boolean }>;
      }>('/api/settings/approval');
      if (!d || !d.ok) return;
      approval.mode = d.mode || 'safe';
      approval.warning = d.warning || '';
      approval.catalog = Array.isArray(d.catalog) ? d.catalog : [];
    } catch {
      // 静默
    }
  }
  async function setApprovalMode(mode: 'safe' | 'all') {
    if (mode === 'all') {
      if (!window.confirm('开启全部放行后，命令、文件写入/删除、对外发送等都不会再弹确认。确定？')) return;
      try {
        await postJson('/api/settings/approval', { action: 'mode', mode: 'all', confirm: true });
        await loadApproval();
      } catch {
        // 静默
      }
    } else {
      try {
        await postJson('/api/settings/approval', { action: 'mode', mode: 'safe' });
        await loadApproval();
      } catch {
        // 静默
      }
    }
  }
  async function toggleCatalog(item: { key: string; on: boolean }) {
    try {
      await postJson('/api/settings/approval', { action: item.on ? 'revoke' : 'grant', key: item.key });
      await loadApproval();
    } catch {
      // 静默
    }
  }

  /* 定时任务 */
  const schedules = ref<Array<{ id?: string; title?: string; when?: string; enabled?: boolean }>>([]);
  const schedLoaded = ref(false);
  async function loadSchedules() {
    try {
      const d = await getJson<{ ok: boolean; items?: Array<{ id?: string; title?: string; when?: string; enabled?: boolean }> }>('/api/settings/schedules');
      schedules.value = (d && d.items) || [];
    } catch {
      schedules.value = [];
    } finally {
      schedLoaded.value = true;
    }
  }

  /* 文件与搜索 */
  const files = reactive({ rootsText: '', searx: '', vault: '', autoApprove: false, deepseekSearch: true });
  const filesMsg = ref<Msg>({ text: '', bad: false });
  const filesBusy = ref(false);
  async function loadFiles() {
    try {
      const d = await getJson<{
        ok: boolean;
        cfg?: { roots?: string[]; searx?: string; vault?: string; autoApprove?: boolean; deepseekSearch?: boolean };
      }>('/api/settings/files');
      const c = d && d.cfg;
      if (!c) return;
      files.rootsText = (c.roots || []).join('\n');
      files.searx = c.searx || '';
      files.vault = c.vault || '';
      files.autoApprove = !!c.autoApprove;
      files.deepseekSearch = c.deepseekSearch !== false;
    } catch {
      // 静默
    }
  }
  async function saveFiles() {
    if (filesBusy.value) return;
    filesBusy.value = true;
    const patch = {
      roots: files.rootsText.split('\n').map((s) => s.trim()).filter(Boolean),
      searx: files.searx.trim(),
      vault: files.vault.trim(),
      autoApprove: files.autoApprove,
      deepseekSearch: files.deepseekSearch,
    };
    try {
      const d = await postJson<{ ok: boolean; err?: string }>('/api/settings/files', { patch });
      filesMsg.value = d && d.ok
        ? { text: '已保存', bad: false }
        : { text: '保存失败：' + ((d && d.err) || '未知错误'), bad: true };
      await loadFiles();
    } catch (reason) {
      filesMsg.value = { text: '保存失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
    } finally {
      filesBusy.value = false;
    }
  }
  const fileQuery = ref('');
  const fileResults = ref<Array<{ name?: string; path?: string; size?: number }>>([]);
  const fileSearched = ref(false);
  const fileSearching = ref(false);
  async function searchFiles() {
    const q = fileQuery.value.trim();
    if (!q) {
      fileResults.value = [];
      fileSearched.value = false;
      return;
    }
    fileSearching.value = true;
    try {
      const d = await getJson<{ ok: boolean; items?: Array<{ name?: string; path?: string; size?: number }> }>(
        '/api/settings/files/search?q=' + encodeURIComponent(q),
      );
      fileResults.value = (d && d.items) || [];
    } catch {
      fileResults.value = [];
    } finally {
      fileSearching.value = false;
      fileSearched.value = true;
    }
  }
  function kb(n: unknown): string {
    const v = Number(n) || 0;
    return v > 1024 * 1024 ? (v / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(v / 1024)) + ' KB';
  }

  /* 备份与诊断 */
  const exportMsg = ref<Msg>({ text: '', bad: false });
  const exportPath = ref('');
  const exportBusy = ref('');
  async function runExport(kind: 'export' | 'diagnostics') {
    if (exportBusy.value) return;
    exportBusy.value = kind;
    exportPath.value = '';
    exportMsg.value = {
      text: kind === 'export' ? '正在打包学习记录与对话手账…' : '正在生成脱敏诊断包…',
      bad: false,
    };
    try {
      const d = await postJson<{ ok: boolean; path?: string; err?: string }>('/api/settings/' + kind, {}, 120000);
      if (!d || !d.ok) {
        exportMsg.value = { text: '生成失败：' + ((d && d.err) || '未知错误'), bad: true };
        return;
      }
      exportPath.value = d.path || '';
      const name = String(d.path || '').split(/[\\/]/).pop();
      exportMsg.value = {
        text: (kind === 'export' ? '已导出：' : '已生成诊断包：') + name,
        bad: false,
      };
    } catch (reason) {
      exportMsg.value = { text: '生成失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
    } finally {
      exportBusy.value = '';
    }
  }
  async function revealExport() {
    if (!exportPath.value) return;
    try {
      await postJson('/api/settings/export/reveal', { path: exportPath.value });
    } catch {
      // 静默
    }
  }

  return {
    approval, loadApproval, setApprovalMode, toggleCatalog,
    schedules, schedLoaded, loadSchedules,
    files, filesMsg, filesBusy, loadFiles, saveFiles,
    fileQuery, fileResults, fileSearched, fileSearching, searchFiles, kb,
    exportMsg, exportPath, exportBusy, runExport, revealExport,
  };
}
