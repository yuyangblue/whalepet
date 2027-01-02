import { reactive, ref } from 'vue';
import { getJson, postJson } from '../../shared/api';

/* ---------- 陪伴节奏 / 对话设置 / 休息提醒 ---------- */
export function useCompanionSettings() {
  /* 陪伴节奏 */
  const comp = reactive({ enabled: true, mode: 'normal', quietStart: '23:00', quietEnd: '07:00', greetMorning: true, greetNight: true });
  const companionModes = [
    { id: 'quiet', label: '安静' },
    { id: 'normal', label: '普通' },
    { id: 'active', label: '主动' },
  ];
  async function loadCompanion() {
    try {
      const d = await getJson<{
        ok: boolean; enabled?: boolean; mode?: string; quietStart?: string; quietEnd?: string;
        greetMorning?: boolean; greetNight?: boolean;
      }>('/api/settings/companion');
      if (!d || !d.ok) return;
      comp.enabled = d.enabled !== false;
      comp.mode = ['quiet', 'normal', 'active'].includes(String(d.mode)) ? String(d.mode) : 'normal';
      comp.quietStart = d.quietStart || '23:00';
      comp.quietEnd = d.quietEnd || '07:00';
      comp.greetMorning = d.greetMorning !== false;
      comp.greetNight = d.greetNight !== false;
    } catch {
      // 静默
    }
  }
  async function saveCompanion(patch: Record<string, unknown>) {
    try {
      await postJson('/api/settings/companion', patch);
      await loadCompanion();
    } catch {
      // 静默
    }
  }
  function setCompanionMode(mode: string) {
    comp.mode = mode;
    void saveCompanion({ mode });
  }
  function saveCompanionForm() {
    void saveCompanion({
      enabled: comp.enabled,
      quietStart: comp.quietStart,
      quietEnd: comp.quietEnd,
      greetMorning: comp.greetMorning,
      greetNight: comp.greetNight,
    });
  }

  /* 对话设置 */
  const chatOpts = reactive({ think: false, autoCompress: true });
  async function loadChatOpts() {
    try {
      const d = await getJson<{ ok: boolean; think?: boolean; autoCompress?: boolean }>('/api/settings/chatopts');
      if (!d || !d.ok) return;
      chatOpts.think = !!d.think;
      chatOpts.autoCompress = d.autoCompress !== false;
    } catch {
      // 静默
    }
  }
  async function saveChatOpts() {
    try {
      await postJson('/api/settings/chatopts', { think: chatOpts.think, autoCompress: chatOpts.autoCompress });
    } catch {
      // 静默
    }
  }

  /* 休息提醒 */
  const rest = reactive({ sit: true, night: true, idle: true, weather: true });
  const restMaster = ref(false);
  function loadRestMaster() {
    restMaster.value = localStorage.getItem('whalepet.rest') === '1';
  }
  function saveRestMaster() {
    localStorage.setItem('whalepet.rest', restMaster.value ? '1' : '0');
  }
  async function loadRest() {
    try {
      const d = await getJson<{ ok: boolean; sit?: boolean; night?: boolean; idle?: boolean; weather?: boolean }>('/api/settings/rest');
      if (!d || !d.ok) return;
      rest.sit = d.sit !== false;
      rest.night = d.night !== false;
      rest.idle = d.idle !== false;
      rest.weather = d.weather !== false;
    } catch {
      // 静默
    }
  }
  async function saveRest() {
    try {
      await postJson('/api/settings/rest', {
        sit: rest.sit, night: rest.night, idle: rest.idle, weather: rest.weather,
      });
    } catch {
      // 静默
    }
  }

  return {
    comp, companionModes, loadCompanion, setCompanionMode, saveCompanionForm,
    chatOpts, loadChatOpts, saveChatOpts,
    rest, restMaster, loadRestMaster, saveRestMaster, loadRest, saveRest,
  };
}
