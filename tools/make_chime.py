# -*- coding: utf-8 -*-
"""生成专注/休息完成提示音（纯标准库，无第三方依赖）。

为什么要自己合成：一段 1 秒、22kHz、16bit 单声道的 wav 只有几十 KB，
比塞 mp3 解码器（几十 MB）划算得多，音色也能自己调。

用法：python tools/make_chime.py
产出：assets/sound/focus_done.wav、assets/sound/break_done.wav
"""
import math
import struct
import wave
from pathlib import Path

RATE = 22050
OUT = Path(__file__).resolve().parents[1] / "assets" / "sound"


def tone(freq, dur, amp=0.3, decay=5.5):
    """一个带二次谐波的钟琴音，指数衰减 + 8ms 起音，避免爆音。"""
    n = int(RATE * dur)
    out = []
    for i in range(n):
        t = i / RATE
        env = math.exp(-decay * t)
        # 起音淡入，防止第一个采样从 0 直接跳到峰值
        atk = min(1.0, t / 0.008)
        s = math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t)
        out.append(amp * env * atk * s)
    return out


def mix(layers, total):
    buf = [0.0] * int(RATE * total)
    for start, data in layers:
        off = int(RATE * start)
        for i, v in enumerate(data):
            if off + i < len(buf):
                buf[off + i] += v
    return buf


def write(path, buf):
    path.parent.mkdir(parents=True, exist_ok=True)
    # 归一化到 0.85 峰值，留点余量不削波
    peak = max(1e-9, max(abs(v) for v in buf))
    k = 0.85 / peak
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, v * k)) * 32767)) for v in buf))
    return path.stat().st_size


def main():
    # 完成：A5 → C#6 → E6 上行三音，明亮但不吵
    focus = mix([(0.00, tone(880.0, 0.85, 0.30)),
                 (0.14, tone(1108.73, 0.85, 0.26)),
                 (0.28, tone(1318.51, 0.95, 0.22))], 1.25)
    # 休息结束：E6 → A5 下行两音，提醒回来但不刺激
    brk = mix([(0.00, tone(1318.51, 0.70, 0.24)),
               (0.16, tone(880.0, 0.85, 0.28))], 1.05)
    # 剩 5 分钟：一个很轻的 G5，短、闷一点，不打断思路
    warn5 = mix([(0.00, tone(784.0, 0.55, 0.20, decay=7.5))], 0.70)
    # 剩 1 分钟：A5 → E6 两个短音，比 5 分钟那声亮一点但仍轻
    warn1 = mix([(0.00, tone(880.0, 0.40, 0.19, decay=8.5)),
                 (0.11, tone(1318.51, 0.55, 0.17, decay=8.5))], 0.80)
    for name, buf in (("focus_done.wav", focus), ("break_done.wav", brk),
                      ("warn_5min.wav", warn5), ("warn_1min.wav", warn1)):
        size = write(OUT / name, buf)
        print("%s  %d bytes" % (name, size))


if __name__ == "__main__":
    main()
