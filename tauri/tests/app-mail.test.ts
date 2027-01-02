import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import { nextTick } from 'vue';

const handlers: Record<string, (event: { payload?: unknown }) => void> = {};
vi.mock('@tauri-apps/api/event', () => ({
  listen: vi.fn(async (name: string, cb: (event: { payload?: unknown }) => void) => {
    handlers[name] = cb;
    return () => {};
  }),
}));
vi.mock('@tauri-apps/api/core', () => ({
  invoke: vi.fn(async (cmd: string) => {
    if (cmd === 'app_version') return '0.2.1';
    if (cmd === 'main_ready') return {};
    return false;
  }),
}));
const shared = vi.hoisted(() => ({
  appVersion: vi.fn(async () => '0.2.1'),
  sidecarStatus: vi.fn(async () => ({ ok: false })),
  restartSidecar: vi.fn(async () => ({ ok: false })),
  getJson: vi.fn(async () => ({ ok: true })),
  postJson: vi.fn(async () => ({ ok: true })),
}));
vi.mock('../src/shared/api', () => shared);
vi.mock('../src/features/registry', () => ({
  FEATURES: [{ id: 'chat', title: '聊天', caption: '对话与记忆', component: { render: () => null } }],
}));

import App from '../src/App.vue';

async function emitEvent(payload: Record<string, unknown>) {
  handlers['agent-event']?.({ payload });
  await nextTick();
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('App 邮件提醒', () => {
  it('邮件 toast 不会 12 秒自动消失；点开后展示邮件清单并移除 toast', async () => {
    const wrapper = mount(App);
    await flushPromises();
    await emitEvent({
      kind: 'mail',
      text: '📧 糯米：来自老师，主题「作业」',
      items: [{ from: 'teacher@whu.edu.cn', subject: '作业提交提醒' }],
    });
    expect(wrapper.find('.app-toast.k-mail').exists()).toBe(true);

    // 过了 60 秒仍然在，不会默认消失
    vi.advanceTimersByTime(60000);
    await nextTick();
    expect(wrapper.find('.app-toast.k-mail').exists()).toBe(true);
    expect(wrapper.find('.app-toast-hint').text()).toBe('点开看详情');

    await wrapper.find('.app-toast.k-mail').trigger('click');
    expect(wrapper.find('.app-toast.k-mail').exists()).toBe(false);
    const card = wrapper.find('.mail-detail-card');
    expect(card.exists()).toBe(true);
    expect(card.text()).toContain('来自老师，主题「作业」');
    expect(card.findAll('.mail-detail-list li')).toHaveLength(1);
    expect(card.text()).toContain('作业提交提醒');
    expect(card.text()).toContain('teacher@whu.edu.cn');

    await wrapper.find('.mail-detail-actions button').trigger('click');
    expect(wrapper.find('.mail-detail-card').exists()).toBe(false);
    wrapper.unmount();
  });

  it('邮件 toast 右上角 × 可以直接关闭，不弹详情', async () => {
    const wrapper = mount(App);
    await flushPromises();
    await emitEvent({ kind: 'mail', text: '📧 糯米：新邮件', items: [] });
    expect(wrapper.find('.app-toast.k-mail').exists()).toBe(true);
    await wrapper.find('.app-toast-x').trigger('click');
    expect(wrapper.find('.app-toast.k-mail').exists()).toBe(false);
    expect(wrapper.find('.mail-detail-card').exists()).toBe(false);
    wrapper.unmount();
  });

  it('主动陪伴 bg 消息仍是普通会自动消失的 toast', async () => {
    const wrapper = mount(App);
    await flushPromises();
    await emitEvent({ kind: 'bg', text: '刚看你在电脑前坐着，今天忙完没？' });
    expect(wrapper.find('.app-toast.k-bg').exists()).toBe(true);
    vi.advanceTimersByTime(10000);
    await nextTick();
    expect(wrapper.find('.app-toast.k-bg').exists()).toBe(false);
    wrapper.unmount();
  });
});
