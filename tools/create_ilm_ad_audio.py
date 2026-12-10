import wave

import numpy as np
from scipy.signal import butter, sosfilt


RATE = 44100
SECONDS = 30
count = RATE * SECONDS
t = np.arange(count, dtype=np.float64) / RATE
rng = np.random.default_rng(42)

# A restrained, warm synth bed that rises into each visual transition.
music = np.zeros(count, dtype=np.float64)
for frequency, amplitude, phase in (
    (55.0, 0.045, 0.0),
    (110.0, 0.024, 0.2),
    (164.81, 0.020, 0.6),
    (220.0, 0.014, 1.3),
    (329.63, 0.009, 0.4),
):
    music += amplitude * np.sin(2 * np.pi * frequency * t + phase)
    music += amplitude * 0.16 * np.sin(4 * np.pi * frequency * t + phase)

slow_pulse = 0.82 + 0.18 * np.sin(2 * np.pi * 0.16 * t - 0.6)
music *= slow_pulse

noise = rng.normal(0, 1, count)
filtered_noise = sosfilt(butter(3, [500, 9000], btype="bandpass", fs=RATE, output="sos"), noise)
whoosh = np.zeros(count, dtype=np.float64)
impact = np.zeros(count, dtype=np.float64)

for index, start in enumerate((3.35, 7.0, 12.15, 17.0, 22.0, 27.0)):
    duration = 0.85 if index in (0, 2, 5) else 0.65
    a = int(start * RATE)
    b = min(count, a + int(duration * RATE))
    local_t = np.arange(b - a) / RATE
    phase = local_t / duration
    envelope = np.sin(np.pi * phase) ** 1.7
    whoosh[a:b] += filtered_noise[a:b] * envelope * 0.105

    hit_start = min(count, a + int(duration * 0.42 * RATE))
    hit_end = min(count, hit_start + int(0.55 * RATE))
    hit_t = np.arange(hit_end - hit_start) / RATE
    decay = np.exp(-hit_t * 8.5)
    impact[hit_start:hit_end] += 0.16 * np.sin(2 * np.pi * 68 * hit_t) * decay
    impact[hit_start:hit_end] += 0.045 * np.sin(2 * np.pi * 42 * hit_t) * decay

# Airy opening and closing swells.
for start, duration, level in ((0.0, 3.2, 0.42), (26.4, 3.6, 0.34)):
    a, b = int(start * RATE), min(count, int((start + duration) * RATE))
    phase = np.linspace(0, np.pi, b - a, endpoint=False)
    whoosh[a:b] += filtered_noise[a:b] * (np.sin(phase) ** 1.5) * level * 0.08

mix = music + whoosh + impact
fade = np.minimum(1.0, t / 1.0) * np.minimum(1.0, (SECONDS - t) / 2.4)
mix *= np.clip(fade, 0, 1)
peak = max(1e-9, np.max(np.abs(mix)))
mix *= 0.88 / peak
pcm = np.asarray(np.clip(mix * 32767, -32768, 32767), dtype="<i2")

with wave.open("C:/Users/wasay/persona-llm/tmp_ad_premium/ilm-cinematic-mix.wav", "wb") as audio:
    audio.setnchannels(1)
    audio.setsampwidth(2)
    audio.setframerate(RATE)
    audio.writeframes(pcm.tobytes())
