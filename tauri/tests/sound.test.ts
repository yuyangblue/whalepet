import { beforeEach, describe, expect, it, vi } from 'vitest';

const shared = vi.hoisted(() => ({
  postJson: vi.fn(async () => ({ ok: true })),
  getJson: vi.fn(async () => ({ ok: true })),
}));
vi.mock('../src/shared/api', () => shared);

import { SOUND_STORE_KEY, playSound, setSoundEnabled, soundEnabled } from '../src/features/study/api';

beforeEach(() => {
  localStorage.removeItem(SOUND_STORE_KEY);
  shared.postJson.mockClear();
});

describe('提示音开关', () => {
  it('默认开启：playSound 会调用 /api/settings/sound', () => {
    expect(soundEnabled()).toBe(true);
    playSound('focus');
    expect(shared.postJson).toHaveBeenCalledWith('/api/settings/sound', { kind: 'focus' });
  });

  it('关掉后 playSound 不再发请求，重新打开恢复', () => {
    setSoundEnabled(false);
    expect(localStorage.getItem(SOUND_STORE_KEY)).toBe('0');
    expect(soundEnabled()).toBe(false);
    playSound('break');
    playSound('notice');
    expect(shared.postJson).not.toHaveBeenCalled();

    setSoundEnabled(true);
    expect(soundEnabled()).toBe(true);
    playSound('warn_1min');
    expect(shared.postJson).toHaveBeenCalledWith('/api/settings/sound', { kind: 'warn_1min' });
  });
});
