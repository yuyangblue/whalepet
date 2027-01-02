/* 聊天页：模型读取/切换与「模型配置」小框（接口地址 / API Key / 模型 / 测试 / 清除）。 */
import { computed, ref } from 'vue';
import { getJson, postJson } from '../../shared/api';
import { openFeature } from '../../shared/nav';

interface ModelView {
  ok: boolean;
  model?: string;
  base?: string;
  keySet?: boolean;
  defaultBase?: string;
  defaultModel?: string;
}

export function useModelConfig() {
  const modelName = ref('');
  const modelOptions = ref<string[]>(['deepseek-chat', 'deepseek-reasoner', 'deepseek-flash']);
  const modelBase = ref('');
  const modelKeySet = ref(false);
  const modelLoaded = ref(false);
  const modelDefaultBase = ref('');
  const modelDefaultModel = ref('');

  // 「没配 Key」引导气泡
  const needSetup = computed(() => modelLoaded.value && !modelKeySet.value);

  // 输入条旁边内置的模型配置小框
  const cfgOpen = ref(false);
  const cfgBase = ref('');
  const cfgKey = ref('');
  const cfgModel = ref('');
  const cfgBusy = ref(false);
  const cfgMsg = ref('');
  const cfgMsgBad = ref(false);
  const cfgPop = ref<HTMLElement | null>(null);
  const cfgBtn = ref<HTMLElement | null>(null);

  async function loadModel() {
    try {
      const data = await getJson<ModelView>('/api/settings/model');
      if (data && data.ok) {
        if (data.model) {
          modelName.value = data.model;
          if (!modelOptions.value.includes(data.model)) modelOptions.value.unshift(data.model);
        }
        modelBase.value = data.base || '';
        modelKeySet.value = !!data.keySet;
        modelDefaultBase.value = data.defaultBase || '';
        modelDefaultModel.value = data.defaultModel || '';
        modelLoaded.value = true;
      }
    } catch {
      // 模型读取失败静默
    }
  }
  async function applyModel() {
    try {
      await postJson('/api/settings/model', { model: modelName.value });
    } catch {
      // 切换模型失败静默
    }
  }

  function openSettings() {
    cfgOpen.value = false;
    openFeature('settings', 'model');
  }
  function openModelConfig() {
    cfgBase.value = modelBase.value || modelDefaultBase.value || 'https://api.deepseek.com';
    cfgModel.value = modelName.value || modelDefaultModel.value || 'deepseek-chat';
    cfgKey.value = '';
    cfgMsg.value = '';
    cfgMsgBad.value = false;
    cfgOpen.value = true;
  }
  function toggleModelConfig() {
    if (cfgOpen.value) {
      cfgOpen.value = false;
      return;
    }
    openModelConfig();
  }
  function notifyModelChanged() {
    window.dispatchEvent(new CustomEvent('whalepet:model-changed'));
  }
  async function saveModelConfig() {
    if (cfgBusy.value) return;
    cfgBusy.value = true;
    cfgMsg.value = '';
    cfgMsgBad.value = false;
    const payload: Record<string, string> = {
      base: cfgBase.value.trim(),
      model: cfgModel.value.trim(),
    };
    const key = cfgKey.value.trim();
    if (key) payload.key = key;
    try {
      const data = await postJson<{ ok: boolean; err?: string }>('/api/settings/model', payload);
      if (data && data.ok) {
        cfgKey.value = '';
        cfgMsg.value = key ? '已保存，Key 已加密保存' : '已保存';
        await loadModel();
        if (modelBase.value && !cfgBase.value) cfgBase.value = modelBase.value;
        notifyModelChanged();
      } else {
        cfgMsg.value = '保存失败：' + ((data && data.err) || '未知错误');
        cfgMsgBad.value = true;
      }
    } catch (reason) {
      cfgMsg.value = '保存失败：' + (reason instanceof Error ? reason.message : reason);
      cfgMsgBad.value = true;
    } finally {
      cfgBusy.value = false;
    }
  }
  async function testModelConfig() {
    if (cfgBusy.value) return;
    cfgBusy.value = true;
    cfgMsg.value = '正在连接…';
    cfgMsgBad.value = false;
    const payload: Record<string, string> = { base: cfgBase.value.trim() };
    const key = cfgKey.value.trim();
    if (key) payload.key = key;
    try {
      const data = await postJson<{ ok: boolean; err?: string }>('/api/settings/model/test', payload);
      if (data && data.ok) {
        cfgMsg.value = '连接正常，可以聊天了';
      } else {
        cfgMsg.value = '连接失败：' + ((data && data.err) || '检查 Key / 地址');
        cfgMsgBad.value = true;
      }
    } catch (reason) {
      cfgMsg.value = '连接失败：' + (reason instanceof Error ? reason.message : reason);
      cfgMsgBad.value = true;
    } finally {
      cfgBusy.value = false;
    }
  }
  async function clearModelKey() {
    if (cfgBusy.value) return;
    cfgBusy.value = true;
    cfgMsg.value = '';
    cfgMsgBad.value = false;
    try {
      const data = await postJson<{ ok: boolean }>('/api/settings/model/clear', {});
      if (data && data.ok) {
        cfgKey.value = '';
        cfgMsg.value = '已清除密钥';
        await loadModel();
        notifyModelChanged();
      } else {
        cfgMsg.value = '清除失败';
        cfgMsgBad.value = true;
      }
    } catch (reason) {
      cfgMsg.value = '清除失败：' + (reason instanceof Error ? reason.message : reason);
      cfgMsgBad.value = true;
    } finally {
      cfgBusy.value = false;
    }
  }

  function onDocMouseDown(event: MouseEvent) {
    if (!cfgOpen.value) return;
    const target = event.target as Node | null;
    if (!target) return;
    if (cfgPop.value && cfgPop.value.contains(target)) return;
    if (cfgBtn.value && cfgBtn.value.contains(target)) return;
    cfgOpen.value = false;
  }
  function onDocKeydown(event: KeyboardEvent) {
    if (event.key === 'Escape' && cfgOpen.value) cfgOpen.value = false;
  }
  function onModelChanged() {
    void loadModel();
  }
  function bindModelEvents() {
    document.addEventListener('mousedown', onDocMouseDown);
    document.addEventListener('keydown', onDocKeydown);
    window.addEventListener('whalepet:model-changed', onModelChanged);
  }
  function unbindModelEvents() {
    document.removeEventListener('mousedown', onDocMouseDown);
    document.removeEventListener('keydown', onDocKeydown);
    window.removeEventListener('whalepet:model-changed', onModelChanged);
  }

  return {
    modelName, modelOptions, modelBase, modelKeySet, modelLoaded, modelDefaultBase, modelDefaultModel,
    needSetup, loadModel, applyModel, openSettings,
    cfgOpen, cfgBase, cfgKey, cfgModel, cfgBusy, cfgMsg, cfgMsgBad, cfgPop, cfgBtn,
    toggleModelConfig, saveModelConfig, testModelConfig, clearModelKey,
    bindModelEvents, unbindModelEvents,
  };
}
