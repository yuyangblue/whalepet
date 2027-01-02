import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import { nextTick } from 'vue';

const chatApi = vi.hoisted(() => ({
  fetchChatPage: vi.fn(async () => ({ rows: [], hasMore: false, oldest: '' })),
  fetchChatCount: vi.fn(async () => 0),
  searchChatMessages: vi.fn(async () => ({ rows: [] })),
  streamChatMessage: vi.fn(async () => {}),
  applyAgentAction: vi.fn(async () => ({ ok: true, summary: '' })),
  chatHideAfter: vi.fn(async () => {}),
}));
const studyApi = vi.hoisted(() => ({
  fetchStudyState: vi.fn(async () => ({ ok: true, state: { courses: [], todos: [] } })),
  fetchStudyTodos: vi.fn(async () => ({ ok: true, items: [] })),
}));
const shared = vi.hoisted(() => ({
  getJson: vi.fn(),
  postJson: vi.fn(async () => ({ ok: true })),
  appVersion: vi.fn(async () => '0.2.1'),
}));
const nav = vi.hoisted(() => ({ openFeature: vi.fn() }));

vi.mock('../src/features/chat/api', () => chatApi);
vi.mock('../src/features/study/api', () => studyApi);
vi.mock('../src/shared/api', () => shared);
vi.mock('../src/shared/nav', () => nav);
vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(async () => undefined) }));

import ChatView from '../src/features/chat/ChatView.vue';

function modelInfo(keySet: boolean) {
  return {
    ok: true, base: 'https://api.deepseek.com', model: 'deepseek-chat', keySet,
    defaultBase: 'https://api.deepseek.com', defaultModel: 'deepseek-chat',
  };
}

beforeEach(() => {
  chatApi.fetchChatPage.mockClear();
  shared.getJson.mockReset();
  shared.postJson.mockReset();
  shared.postJson.mockResolvedValue({ ok: true });
  nav.openFeature.mockReset();
});

describe('ChatView（聊天页引导与模型配置小框）', () => {
  it('没配 API Key：显示糯米引导气泡，点链接跳主窗设置并定位模型卡', async () => {
    shared.getJson.mockImplementation((path: string) => Promise.resolve(
      path === '/api/settings/model' ? modelInfo(false) : { ok: true, items: [] },
    ));
    const wrapper = mount(ChatView);
    await flushPromises();
    await nextTick();

    const tip = wrapper.find('.chat-setup-tip');
    expect(tip.exists()).toBe(true);
    expect(tip.text()).toContain('去设置里填 API Key');
    await wrapper.find('.chat-setup-link').trigger('click');
    expect(nav.openFeature).toHaveBeenCalledWith('settings', 'model');
    wrapper.unmount();
  });

  it('已配 Key：不显示引导气泡', async () => {
    shared.getJson.mockImplementation((path: string) => Promise.resolve(
      path === '/api/settings/model' ? modelInfo(true) : { ok: true, items: [] },
    ));
    const wrapper = mount(ChatView);
    await flushPromises();
    expect(wrapper.find('.chat-setup-tip').exists()).toBe(false);
    wrapper.unmount();
  });

  it('输入条旁的小框可以保存模型配置，Esc 可关闭', async () => {
    shared.getJson.mockImplementation((path: string) => Promise.resolve(
      path === '/api/settings/model' ? modelInfo(false) : { ok: true, items: [] },
    ));
    const wrapper = mount(ChatView);
    await flushPromises();
    expect(wrapper.find('.chat-model-pop').exists()).toBe(false);

    await wrapper.find('.chat-model-cfg').trigger('click');
    const pop = wrapper.find('.chat-model-pop');
    expect(pop.exists()).toBe(true);
    const inputs = pop.findAll('.chat-model-field input');
    expect(inputs).toHaveLength(3);
    expect((inputs[0].element as HTMLInputElement).value).toBe('https://api.deepseek.com');
    expect(pop.text()).toContain('还没配置 API Key');

    await inputs[1].setValue('sk-abc');
    await inputs[2].setValue('deepseek-reasoner');
    await pop.find('.chat-model-pop-actions .pri').trigger('click');
    await flushPromises();

    expect(shared.postJson).toHaveBeenCalledWith('/api/settings/model', {
      base: 'https://api.deepseek.com',
      model: 'deepseek-reasoner',
      key: 'sk-abc',
    });
    expect(wrapper.find('.chat-model-pop-msg').text()).toContain('已保存');

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await nextTick();
    expect(wrapper.find('.chat-model-pop').exists()).toBe(false);
    wrapper.unmount();
  });
});
