import { reactive, ref } from 'vue';
import { getJson, postJson } from '../../shared/api';
import type { Msg } from './types';

/* ---------- 模型与连接 ---------- */
export function useModelSettings() {
  const model = reactive({ base: '', model: '', keySet: false, defaultBase: '', defaultModel: '' });
  const modelKeyInput = ref('');
  const modelBusy = ref(false);
  const modelMsg = ref<Msg>({ text: '', bad: false });
  const modelLoaded = ref(false);

  async function loadModel() {
    try {
      const d = await getJson<{
        ok: boolean; base?: string; model?: string; keySet?: boolean;
        defaultBase?: string; defaultModel?: string;
      }>('/api/settings/model');
      if (!d || !d.ok) return;
      model.base = d.base || '';
      model.model = d.model || '';
      model.keySet = !!d.keySet;
      model.defaultBase = d.defaultBase || '';
      model.defaultModel = d.defaultModel || '';
      modelLoaded.value = true;
    } catch {
      // 读取失败静默，页面仍可填写并保存
    }
  }
  async function saveModel() {
    if (modelBusy.value) return;
    modelBusy.value = true;
    const payload: Record<string, string> = { base: model.base.trim(), model: model.model.trim() };
    const key = modelKeyInput.value.trim();
    if (key) payload.key = key;
    try {
      const d = await postJson<{ ok: boolean; err?: string }>('/api/settings/model', payload);
      if (d && d.ok) {
        modelKeyInput.value = '';
        modelMsg.value = { text: key ? '已保存，API Key 已加密保存在本机' : '已保存', bad: false };
        await loadModel();
        window.dispatchEvent(new CustomEvent('whalepet:model-changed'));
      } else {
        modelMsg.value = { text: '保存失败：' + ((d && d.err) || '未知错误'), bad: true };
      }
    } catch (reason) {
      modelMsg.value = { text: '保存失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
    } finally {
      modelBusy.value = false;
    }
  }
  async function testModel() {
    if (modelBusy.value) return;
    modelBusy.value = true;
    modelMsg.value = { text: '正在连接模型服务…', bad: false };
    const payload: Record<string, string> = { base: model.base.trim() };
    const key = modelKeyInput.value.trim();
    if (key) payload.key = key;
    try {
      const d = await postJson<{ ok: boolean; err?: string }>('/api/settings/model/test', payload);
      modelMsg.value = d && d.ok
        ? { text: '连接正常，可以聊天了', bad: false }
        : { text: '连接失败：' + ((d && d.err) || '检查 Key / 地址'), bad: true };
    } catch (reason) {
      modelMsg.value = { text: '连接失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
    } finally {
      modelBusy.value = false;
    }
  }
  async function clearKey() {
    if (modelBusy.value) return;
    modelBusy.value = true;
    try {
      const d = await postJson<{ ok: boolean }>('/api/settings/model/clear', {});
      if (d && d.ok) {
        modelMsg.value = { text: '已清除密钥', bad: false };
        await loadModel();
        window.dispatchEvent(new CustomEvent('whalepet:model-changed'));
      }
    } catch {
      modelMsg.value = { text: '清除失败', bad: true };
    } finally {
      modelBusy.value = false;
    }
  }

  return {
    model, modelKeyInput, modelBusy, modelMsg, modelLoaded,
    loadModel, saveModel, testModel, clearKey,
  };
}
