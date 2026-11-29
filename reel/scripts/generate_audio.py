import math
import os
import random
import struct
import wave

SAMPLE_RATE = 44100
DURATION_SEC = 61.0
NUM_SAMPLES = int(SAMPLE_RATE * DURATION_SEC)

OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "audio"))
os.makedirs(OUT_DIR, exist_ok=True)
OUT_WAV = os.path.join(OUT_DIR, "track.wav")


def add_pluck(buf_l, buf_r, start_sec, freq, amp=0.12, dur=0.55, pan=0.0):
    """Warm felt-like sine + soft harmonic pluck (no harsh synth edge)."""
    s0 = int(start_sec * SAMPLE_RATE)
    n = int(dur * SAMPLE_RATE)
    gain_l = amp * math.cos((pan + 1.0) * math.pi * 0.25)
    gain_r = amp * math.sin((pan + 1.0) * math.pi * 0.25)
    for i in range(n):
        idx = s0 + i
        if idx >= NUM_SAMPLES:
            break
        t = i / SAMPLE_RATE
        # Soft 6ms attack, clean exponential decay
        env = min(1.0, t / 0.006) * math.exp(-t * 6.5)
        sig = (
            0.78 * math.sin(2.0 * math.pi * freq * t)
            + 0.17 * math.sin(2.0 * math.pi * freq * 2.0 * t) * math.exp(-t * 11.0)
            + 0.05 * math.sin(2.0 * math.pi * freq * 3.0 * t) * math.exp(-t * 16.0)
        )
        val = sig * env
        buf_l[idx] += val * gain_l
        buf_r[idx] += val * gain_r


def add_stamp_thud(buf_l, buf_r, start_sec, amp=0.38):
    """Tactile rubber-on-paper stamp slam."""
    s0 = int(start_sec * SAMPLE_RATE)
    n = int(0.24 * SAMPLE_RATE)
    rng = random.Random(42)
    lp = 0.0
    for i in range(n):
        idx = s0 + i
        if idx >= NUM_SAMPLES:
            break
        t = i / SAMPLE_RATE
        # Pitch drop from 125 Hz to 46 Hz
        f = 46.0 + 79.0 * math.exp(-t * 36.0)
        body = math.sin(2.0 * math.pi * f * t) * math.exp(-t * 18.0)
        # Brief paper-snap noise transient
        noise = (rng.random() * 2.0 - 1.0) * math.exp(-t * 85.0)
        lp = lp * 0.65 + noise * 0.35
        val = (body * 0.72 + lp * 0.38) * amp
        buf_l[idx] += val
        buf_r[idx] += val


def add_tick(buf_l, buf_r, start_sec, freq=880.0, amp=0.14):
    """Crisp mechanical typewriter / ledger tick."""
    s0 = int(start_sec * SAMPLE_RATE)
    n = int(0.055 * SAMPLE_RATE)
    rng = random.Random(int(start_sec * 1000))
    for i in range(n):
        idx = s0 + i
        if idx >= NUM_SAMPLES:
            break
        t = i / SAMPLE_RATE
        env = math.exp(-t * 75.0)
        sig = 0.65 * math.sin(2.0 * math.pi * freq * t) + 0.35 * (rng.random() * 2.0 - 1.0) * math.exp(-t * 120.0)
        val = sig * env * amp
        buf_l[idx] += val
        buf_r[idx] += val


def add_page_turn(buf_l, buf_r, start_sec, amp=0.13):
    """Soft crisp paper slide / turn."""
    s0 = int(start_sec * SAMPLE_RATE)
    n = int(0.18 * SAMPLE_RATE)
    rng = random.Random(int(start_sec * 997))
    prev = 0.0
    lp = 0.0
    for i in range(n):
        idx = s0 + i
        if idx >= NUM_SAMPLES:
            break
        t = i / SAMPLE_RATE
        env = math.sin(math.pi * min(1.0, t / 0.18)) ** 1.4
        white = rng.random() * 2.0 - 1.0
        hp = white - prev
        prev = white
        lp = lp * 0.72 + hp * 0.28
        val = lp * env * amp
        pan = -0.3 + 0.6 * (t / 0.18)
        buf_l[idx] += val * (0.6 - 0.3 * pan)
        buf_r[idx] += val * (0.6 + 0.3 * pan)


def add_alert_chime(buf_l, buf_r, start_sec, amp=0.18):
    """Clean editorial two-note alert (serious, understated, never harsh alarm)."""
    add_pluck(buf_l, buf_r, start_sec, 329.63, amp=amp, dur=0.65, pan=-0.15)  # E4
    add_pluck(buf_l, buf_r, start_sec + 0.14, 293.66, amp=amp * 1.05, dur=0.95, pan=0.15)  # D4


def build():
    buf_l = [0.0] * NUM_SAMPLES
    buf_r = [0.0] * NUM_SAMPLES

    # Subtle minimal felt-pulse backdrop: D minor / Dorian calm pulse (72 BPM -> 0.8333s beat)
    beat = 60.0 / 72.0  # 0.8333s
    # Chord root & fifths: Dm9 -> Bbmaj7 -> C6 -> A7sus4
    pattern = [
        (146.83, 220.00, 329.63),  # D3, A3, E4
        (146.83, 220.00, 293.66),  # D3, A3, D4
        (116.54, 174.61, 261.63),  # Bb2, F3, C4
        (130.81, 196.00, 293.66),  # C3, G3, D4
    ]

    t = 5.2
    step = 0
    while t < 57.2:
        chord = pattern[(step // 4) % len(pattern)]
        pos = step % 4
        # Very soft background pulse so captions & clicks remain focal
        if pos == 0:
            add_pluck(buf_l, buf_r, t, chord[0], amp=0.055, dur=1.2, pan=-0.12)
        if pos in (1, 3):
            add_pluck(buf_l, buf_r, t, chord[1], amp=0.040, dur=0.75, pan=0.14)
        if pos == 2:
            add_pluck(buf_l, buf_r, t, chord[2], amp=0.036, dur=0.80, pan=-0.08)
        # Whisper-soft brushed beat tick on 0 and 2
        if pos in (0, 2):
            add_tick(buf_l, buf_r, t, freq=320.0, amp=0.022)
        t += beat * 0.5
        step += 1

    # Synced tactile editorial foley matching exact scene timestamps:
    # Seg 1: Hook masthead + Stamp slam at 2.60s
    add_tick(buf_l, buf_r, 0.25, freq=520.0, amp=0.07)
    add_stamp_thud(buf_l, buf_r, 2.60, amp=0.42)

    # Seg 2: Landing page turn (5.05s) + 4 ruled ledger lines (8.8s, 9.7s, 10.6s, 11.5s)
    add_page_turn(buf_l, buf_r, 5.05, amp=0.14)
    for i, ts in enumerate([8.80, 9.70, 10.60, 11.50]):
        add_tick(buf_l, buf_r, ts, freq=620.0 + i * 55.0, amp=0.095)

    # Seg 3: Basket entry (13.05s) + 4 flying chips locking in + Analyze button click (18.45s) + Results (19.35s)
    add_page_turn(buf_l, buf_r, 13.05, amp=0.12)
    for i, ts in enumerate([13.65, 14.80, 15.95, 17.10]):
        add_tick(buf_l, buf_r, ts, freq=740.0 + i * 40.0, amp=0.11)
        add_pluck(buf_l, buf_r, ts, 293.66 + i * 32.0, amp=0.045, dur=0.35, pan=0.1)
    add_tick(buf_l, buf_r, 18.45, freq=480.0, amp=0.14)
    add_pluck(buf_l, buf_r, 19.35, 349.23, amp=0.09, dur=0.75, pan=0.0)
    add_pluck(buf_l, buf_r, 19.45, 440.00, amp=0.08, dur=0.75, pan=0.0)

    # Seg 4: Warfarin added (25.15s) -> CRITICAL alert chime (26.20s) -> Stomach Guardian open (30.85s)
    add_tick(buf_l, buf_r, 25.15, freq=540.0, amp=0.13)
    add_alert_chime(buf_l, buf_r, 26.20, amp=0.16)
    add_page_turn(buf_l, buf_r, 30.85, amp=0.14)
    add_pluck(buf_l, buf_r, 31.10, 261.63, amp=0.075, dur=0.8, pan=-0.1)

    # Seg 5: 24-hour day plan (38.05s) + slot steps
    add_page_turn(buf_l, buf_r, 38.05, amp=0.13)
    for ts in [39.2, 40.8, 42.4, 44.0]:
        add_tick(buf_l, buf_r, ts, freq=680.0, amp=0.055)

    # Seg 6: Made for India (46.05s Phenacetin CDSCO alert, 50.55s Ascoril LS Syrup)
    add_page_turn(buf_l, buf_r, 46.05, amp=0.15)
    add_alert_chime(buf_l, buf_r, 46.30, amp=0.12)
    add_page_turn(buf_l, buf_r, 50.55, amp=0.14)
    add_pluck(buf_l, buf_r, 50.80, 329.63, amp=0.065, dur=0.7, pan=0.05)

    # Seg 7: Doctor Report (55.05s) + Close End Card (57.65s)
    add_page_turn(buf_l, buf_r, 55.05, amp=0.14)
    add_stamp_thud(buf_l, buf_r, 57.65, amp=0.22)
    add_pluck(buf_l, buf_r, 57.75, 293.66, amp=0.09, dur=1.9, pan=-0.1)
    add_pluck(buf_l, buf_r, 57.95, 440.00, amp=0.085, dur=1.9, pan=0.1)
    add_pluck(buf_l, buf_r, 58.20, 587.33, amp=0.075, dur=2.2, pan=0.0)

    # Fade out gently in final 0.5s and soft-limit
    fade_samples = int(0.5 * SAMPLE_RATE)
    for i in range(fade_samples):
        idx = NUM_SAMPLES - 1 - i
        scale = i / fade_samples
        buf_l[idx] *= scale
        buf_r[idx] *= scale

    pcm = bytearray()
    for i in range(NUM_SAMPLES):
        l = max(-0.95, min(0.95, math.tanh(buf_l[i])))
        r = max(-0.95, min(0.95, math.tanh(buf_r[i])))
        pcm.extend(struct.pack("<hh", int(l * 32767), int(r * 32767)))

    with wave.open(OUT_WAV, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(pcm))

    print(f"Audio synthesized: {OUT_WAV} ({DURATION_SEC}s)")


if __name__ == "__main__":
    build()
