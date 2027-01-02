import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const api = vi.hoisted(() => ({
  getJson: vi.fn(),
  postJson: vi.fn(),
  appVersion: vi.fn(async () => '0.2.1'),
}));
vi.mock('../src/shared/api', () => api);
vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(async () => false) }));

import SettingsView from '../src/features/settings/SettingsView.vue';

function fixtures(): Record<string, unknown> {
  return {
    '/api/settings/model': {
      ok: true, base: 'https://api.deepseek.com', model: 'deepseek-chat', keySet: false,
      defaultBase: 'https://api.deepseek.com', defaultModel: 'deepseek-chat',
    },
    '/api/settings/companion': {
      ok: true, enabled: true, mode: 'active', quietStart: '23:00', quietEnd: '07:00',
      greetMorning: true, greetNight: false,
    },
    '/api/settings/chatopts': { ok: true, think: false, autoCompress: true },
    '/api/settings/rest': { ok: true, sit: true, night: true, idle: false, weather: true },
    '/api/settings/approval': {
      ok: true, mode: 'safe', warning: '放行有风险',
      catalog: [{ key: 'shell', label: '执行命令', on: false }],
    },
    '/api/settings/schedules': {
      ok: true, items: [{ id: 's1', title: '每天晚上复盘', when: '每天 21:00', enabled: true }],
    },
    '/api/settings/files': {
      ok: true,
      cfg: { roots: ['C:/docs'], searx: 'http://127.0.0.1:8080', vault: '', autoApprove: false, deepseekSearch: true },
    },
    '/api/settings/update': { ok: true, version: '0.2.1', manifest: 'https://example.test/tauri-latest.json' },
  };
}

beforeEach(() => {
  const table = fixtures();
  api.getJson.mockImplementation((path: string) => Promise.resolve(table[path] ?? { ok: true }));
  api.postJson.mockReset();
  api.postJson.mockResolvedValue({ ok: true });
});

describe('SettingsView（主窗设置页）', () => {
  it('真实渲染出全部 10 组设置卡片，并回填接口数据', async () => {
    const wrapper = mount(SettingsView);
    await flushPromises();

    const titles = wrapper.findAll('.panel-title h2').map((n) => n.text());
    expect(titles).toEqual([
      '模型与连接', '陪伴节奏', '对话设置', '休息提醒', '权限设置',
      '定时任务', '文件与搜索', '备份与诊断', '其他', '应用更新',
    ]);
    // 没配 Key 时模型卡高亮 + 徽标
    expect(wrapper.find('.panel-model').classes()).toContain('st-need-key');
    expect(wrapper.find('.st-need-badge').text()).toBe('还没配 Key');
    expect((wrapper.find('#setBase').element as HTMLInputElement).value).toBe('https://api.deepseek.com');
    // 陪伴节奏：主动模式 + 总开关
    expect(wrapper.findAll('.panel')[1].findAll('.st-seg button.on').map((b) => b.text())).toEqual(['主动']);
    // 授权清单 / 定时任务 / 更新清单地址
    expect(wrapper.findAll('.st-cat-item')).toHaveLength(1);
    expect(wrapper.text()).toContain('每天晚上复盘');
    expect((wrapper.find('#setUpdUrl').element as HTMLInputElement).value).toBe('https://example.test/tauri-latest.json');
    expect(wrapper.text()).toContain('v0.2.1');
  });

  it('填写 API Key 保存：POST /api/settings/model 并携带 key，保存后松开 Key 输入框', async () => {
    const table = fixtures();
    let saved = false;
    api.getJson.mockImplementation((path: string) => {
      if (path === '/api/settings/model' && saved) {
        return Promise.resolve({ ...(table['/api/settings/model'] as object), keySet: true });
      }
      return Promise.resolve(table[path] ?? { ok: true });
    });
    api.postJson.mockImplementation((path: string) => {
      if (path === '/api/settings/model') saved = true;
      return Promise.resolve({ ok: true });
    });
    const events: string[] = [];
    const listener = (e: Event) => events.push((e as CustomEvent).type);
    window.addEventListener('whalepet:model-changed', listener);

    const wrapper = mount(SettingsView);
    await flushPromises();
    await wrapper.find('#setKey').setValue('sk-test-123');
    await wrapper.find('#setModelName').setValue('deepseek-reasoner');
    await wrapper.find('.panel-model .st-btn.pri').trigger('click');
    await flushPromises();

    expect(api.postJson).toHaveBeenCalledWith('/api/settings/model', {
      base: 'https://api.deepseek.com',
      model: 'deepseek-reasoner',
      key: 'sk-test-123',
    });
    expect((wrapper.find('#setKey').element as HTMLInputElement).value).toBe('');
    expect(wrapper.find('.panel-model').classes()).not.toContain('st-need-key');
    expect(events).toContain('whalepet:model-changed');
    expect(wrapper.find('.panel-model .st-msg').text()).toContain('已保存');
    window.removeEventListener('whalepet:model-changed', listener);
  });

  it('关掉「主动找我」会把 enabled:false 写进陪伴节奏', async () => {
    const wrapper = mount(SettingsView);
    await flushPromises();
    const companion = wrapper.findAll('.panel')[1];
    const master = companion.findAll('.st-check input')[0];
    await master.setValue(false);
    await flushPromises();
    expect(api.postJson).toHaveBeenCalledWith('/api/settings/companion', expect.objectContaining({ enabled: false }));
  });

  it('检查更新：显示新版本、更新说明并启用一键更新', async () => {
    api.postJson.mockResolvedValueOnce({
      ok: true, version: '0.2.2', currentVersion: '0.2.1', newer: true, signed: true,
      size: 15240000, notes: '测试版本', changelog: ['第一条更新点', '第二条更新点'],
    });
    const wrapper = mount(SettingsView);
    await flushPromises();
    const checkBtn = wrapper.findAll('.panel-update button').find((b) => b.text().includes('检查更新'))!;
    await checkBtn.trigger('click');
    await flushPromises();

    expect(api.postJson).toHaveBeenCalledWith('/api/settings/update/check', {
      url: 'https://example.test/tauri-latest.json',
    });
    expect(wrapper.find('.panel-update .st-msg').text()).toContain('发现新版本 v0.2.2');
    expect(wrapper.find('.st-notes').text()).toContain('第一条更新点');
    expect(wrapper.find('.panel-update').text()).toContain('清单签名有效');
    const applyBtn = wrapper.findAll('.panel-update button').find((b) => b.text().includes('一键更新'))!;
    expect((applyBtn.element as HTMLButtonElement).disabled).toBe(false);
  });

  it('提示音开关写入本地偏好，并能在重新进入后保持关闭', async () => {
    localStorage.removeItem('whalepet.sound');
    const first = mount(SettingsView);
    await flushPromises();
    const other = first.findAll('.panel')[8];
    const soundBox = other.findAll('.st-check input')[1];
    expect((soundBox.element as HTMLInputElement).checked).toBe(true);
    await soundBox.setValue(false);
    expect(localStorage.getItem('whalepet.sound')).toBe('0');
    first.unmount();

    const second = mount(SettingsView);
    await flushPromises();
    const again = second.findAll('.panel')[8].findAll('.st-check input')[1];
    expect((again.element as HTMLInputElement).checked).toBe(false);
    localStorage.removeItem('whalepet.sound');
  });
});
