import { ref } from 'vue';
import { invoke } from '@tauri-apps/api/core';
import { appVersion, getJson, postJson } from '../../shared/api';
import { setSoundEnabled, soundEnabled } from '../study/api';
import type { Msg, UpdateInfo } from './types';

/* ---------- 应用更新 / 其他（提示音、开机自启） ---------- */
export function useUpdateSettings() {
  /* 应用更新 */
  const version = ref('');
  const manifestUrl = ref('');
  const updateMsg = ref<Msg>({ text: '', bad: false });
  const updateInfo = ref<UpdateInfo | null>(null);
  const checking = ref(false);
  const updating = ref(false);
  function mb(n: unknown): string {
    return ((Number(n) || 0) / 1048576).toFixed(1);
  }
  async function loadUpdate() {
    try {
      const d = await getJson<{ ok: boolean; version?: string; manifest?: string }>('/api/settings/update');
      if (d && d.ok) {
        version.value = d.version || version.value;
        if (!manifestUrl.value) {
          manifestUrl.value = localStorage.getItem('whalepet.updateUrl') || d.manifest || '';
        }
      }
    } catch {
      // 静默
    }
    if (!version.value) {
      try {
        version.value = await appVersion();
      } catch {
        // 浏览器预览无 tauri
      }
    }
  }
  async function checkUpdate() {
    if (checking.value || updating.value) return;
    checking.value = true;
    updateInfo.value = null;
    updateMsg.value = { text: '正在读取更新清单…', bad: false };
    const url = manifestUrl.value.trim();
    if (url) localStorage.setItem('whalepet.updateUrl', url);
    try {
      const d = await postJson<UpdateInfo>('/api/settings/update/check', { url });
      if (!d || !d.ok) {
        updateMsg.value = { text: '检查失败：' + ((d && d.err) || '未知错误'), bad: true };
        return;
      }
      updateInfo.value = { ...d, changelog: Array.isArray(d.changelog) ? d.changelog : [] };
      if (d.newer) {
        updateMsg.value = {
          text: '发现新版本 v' + (d.version || '') + (d.size ? '（约 ' + mb(d.size) + ' MB）' : '')
            + (d.signed ? ' · 清单签名有效' : ''),
          bad: false,
        };
      } else {
        updateMsg.value = { text: '已是最新版本 v' + (d.version || version.value), bad: false };
      }
    } catch (reason) {
      updateMsg.value = { text: '检查失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
    } finally {
      checking.value = false;
    }
  }
  async function applyUpdate() {
    if (updating.value) return;
    const info = updateInfo.value;
    if (!info || !info.newer) {
      updateMsg.value = { text: '先点「检查更新」确认有新版本再升级', bad: false };
      return;
    }
    const url = manifestUrl.value.trim();
    if (url) localStorage.setItem('whalepet.updateUrl', url);
    if (!window.confirm(`下载 v${info.version} 并自动替换重启？课表、聊天与记忆不会丢。`)) return;
    updating.value = true;
    updateMsg.value = { text: '正在下载并校验更新包，完成后会自动退出并重启…', bad: false };
    try {
      const d = await invoke<{ ok: boolean; err?: string; version?: string }>('update_app', { url });
      if (!d || !d.ok) {
        updateMsg.value = { text: '更新失败：' + ((d && d.err) || '未知错误'), bad: true };
        updating.value = false;
      } else {
        updateMsg.value = { text: '校验通过，正在替换并重启…', bad: false };
      }
    } catch (reason) {
      updateMsg.value = { text: '更新失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
      updating.value = false;
    }
  }

  /* 其他：提示音 / 开机自启 */
  const soundOn = ref(true);
  function loadSound() {
    soundOn.value = soundEnabled();
  }
  function saveSound() {
    setSoundEnabled(soundOn.value);
  }
  const autoStart = ref(false);
  async function loadAutoStart() {
    try {
      autoStart.value = !!(await invoke<boolean>('get_autostart'));
    } catch {
      // 浏览器预览无 tauri
    }
  }
  async function saveAutoStart() {
    try {
      await invoke('set_autostart', { enabled: autoStart.value });
    } catch {
      autoStart.value = !autoStart.value;
    }
  }

  return {
    version, manifestUrl, updateMsg, updateInfo, checking, updating,
    loadUpdate, checkUpdate, applyUpdate, mb,
    soundOn, loadSound, saveSound, autoStart, loadAutoStart, saveAutoStart,
  };
}
