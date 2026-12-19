const test = require('node:test');
const assert = require('node:assert/strict');
const P = require('../../pure.js');

test('petPixelMask ignores black transparent-looking top blank when alpha is broken', () => {
  const w = 32, h = 32;
  const px = new Uint8ClampedArray(w * h * 4);
  // 模拟目标环境：清屏区也是 alpha=255、RGB=0；角色只出现在下半部。
  for (let y = 18; y < 30; y++) {
    for (let x = 10; x < 23; x++) {
      const k = (y * w + x) * 4;
      px[k] = 42; px[k + 1] = 70; px[k + 2] = 150; px[k + 3] = 255;
    }
  }
  const m = P.petPixelMask(px, w, h, 16);
  assert.ok(m.bbox);
  assert.ok(m.bbox.y >= 0.5, `bbox.y=${m.bbox.y}`);
  assert.ok(m.coverage < 0.5, `coverage=${m.coverage}`);
  assert.equal(m.bits.slice(0, 4 * 16).some(Boolean), true);
});

test('petPixelMask returns null for malformed pixels', () => {
  assert.equal(P.petPixelMask(null, 4, 4), null);
  assert.equal(P.petPixelMask(new Uint8ClampedArray(8), 4, 4), null);
});

test('hitRectVisible rejects invisible stale bubbles and zero-size nodes', () => {
  const rect = { width: 120, height: 40 };
  assert.equal(P.hitRectVisible(rect, { display: 'block', opacity: '0' }), false);
  assert.equal(P.hitRectVisible(rect, { display: 'none', opacity: '1' }), false);
  assert.equal(P.hitRectVisible({ width: 0, height: 40 }, { opacity: '1' }), false);
  assert.equal(
    P.hitRectVisible(rect, { display: 'block', opacity: '1' }, [
      { display: 'block', opacity: '0', hidden: false }
    ]),
    false
  );
  assert.equal(
    P.hitRectVisible(rect, { display: 'block', opacity: '1', pointerEvents: 'auto' }, []),
    true
  );
});
