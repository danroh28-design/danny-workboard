"""Scene timeline -> audio (WAV), subtitle cues and state change times, using Google Cloud TTS.

Timeline items (scene["timeline"], played in order):
  {"jp": text, "state": k, "reveals": [{"at": substring, "state": k2}]}  Japanese narration; reveals switch state mid-line
  {"en": text, "state": k}                                              English sentence (no subtitles)
  {"hold": secs, "state": k, "rec": true}                               recording window: beep, then a 1 s countdown
  {"hold": secs, "state": k, "sfx": "pop"}                              silent hold that opens with a UI pop
  {"hold": secs, "state": k}                                            silent hold
Writes out/audio/scene_XX.wav and scene_XX.json {duration, cues[{start,end,text}], states[{t,state,img,timer?}]}.
Synthesis results are cached in tts_cache/ (Google returns slightly different audio per request).
Auth: the environment's network secret adds x-goog-api-key for texttospeech.googleapis.com.
"""
import argparse
import base64
import hashlib
import json
import math
import os
import re
import struct
import sys
import wave

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.environ.get("EIGO_PROJECT", ROOT))
RATE = 24000
API = "https://texttospeech.googleapis.com/v1/text:synthesize"

DEFAULTS = {"voice": "ja-JP-Chirp3-HD-Aoede", "rate": 1.0, "enVoice": "en-US-Chirp3-HD-Aoede", "enRate": 1.0,
            "pre": 0.2, "gap": 0.3, "post": 0.4,
            "beepGap": 1.0, "beepHz": 1000, "beepSec": 0.3, "beepAttack": 0.04}
BEEP_KEYS = ("beepGap", "beepHz", "beepSec", "beepAttack")
MAX_CUE_CHARS = 30
# Google reads English natively; only fix terms Japanese speakers say differently.
READINGS = {"TOEFL": "トーフル"}


def project_config():
    p = os.path.join(PROJ, "config.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def load_scenes():
    return json.load(open(os.path.join(PROJ, "scenes.json"), encoding="utf-8"))


def tts_params(scene, config=None):
    """Effective tunables for a scene, limited to the ones it actually uses (so caches stay narrow)."""
    p = {**DEFAULTS, **(config if config is not None else project_config()).get("tts", {}), **scene.get("tts", {})}
    timeline = scene.get("timeline") or []
    if not any(i.get("rec") for i in timeline):
        p = {k: v for k, v in p.items() if k not in BEEP_KEYS}
    if not any("en" in i for i in timeline):
        p = {k: v for k, v in p.items() if k not in ("enVoice", "enRate")}
    return p


def synth(text, lang, voice, rate):
    """Return (pcm_bytes, seconds) for one sentence, from tts_cache/ when available."""
    spoken = text
    if lang.startswith("ja"):
        for k, v in READINGS.items():
            spoken = spoken.replace(k, v)
    key = hashlib.sha256(json.dumps([spoken, lang, voice, rate], ensure_ascii=False).encode()).hexdigest()[:24]
    path = os.path.join(ROOT, "tts_cache", f"{key}.wav")
    if not os.path.exists(path):
        body = {"input": {"text": spoken}, "voice": {"languageCode": lang, "name": voice},
                "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE, "speakingRate": rate}}
        r = requests.post(API, json=body, timeout=60)
        if r.status_code != 200:
            sys.exit(f"TTS {r.status_code}: {r.text[:300]}")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(base64.b64decode(r.json()["audioContent"]))
    with wave.open(path) as w:
        assert w.getframerate() == RATE and w.getnchannels() == 1 and w.getsampwidth() == 2, path
        frames = w.readframes(w.getnframes())
    return frames, len(frames) / (2 * RATE)


def tone(seconds, fn):
    return b"".join(struct.pack("<h", int(max(-1, min(1, fn(i))) * 32767)) for i in range(int(RATE * seconds)))


def beep(cfg):
    """Short sine tone like the iBT recording cue; soft attack so it doesn't startle."""
    n, attack, release = RATE * cfg["beepSec"], RATE * cfg["beepAttack"], RATE * 0.02
    return tone(cfg["beepSec"], lambda i: 0.35 * min(1.0, i / attack, (n - i) / release)
                * math.sin(2 * math.pi * cfg["beepHz"] * i / RATE))


def pop():
    """Soft UI pop for chips appearing: quick downward pitch sweep with a fast decay."""
    n, phase, out = int(RATE * 0.07), 0.0, bytearray()
    for i in range(n):
        phase += 2 * math.pi * (1400 - 800 * i / n) / RATE
        env = min(1.0, i / (RATE * 0.004)) * math.exp(-i / (RATE * 0.018))
        out += struct.pack("<h", int(0.15 * 32767 * env * math.sin(phase)))
    return bytes(out)


def silence(seconds):
    return b"\0\0" * int(RATE * seconds)


def split_sentences(text):
    return [s for s in re.findall(r"[^。！？!?]+[。！？!?」』）]*", text) if s.strip()]


def weight(s):
    """Rough spoken length of a piece of Japanese text (punctuation is short, readings replace terms)."""
    for k, v in READINGS.items():
        s = s.replace(k, v)
    return sum(0.3 if c in "、。，．・「」『』（）！？ " else 1.0 for c in s)


def chunk_cues(sentence, start, end):
    """Split a sentence into subtitle cues of at most MAX_CUE_CHARS, at 、 where possible, timed by spoken weight."""
    parts, cur = [], ""
    for piece in re.findall(r"[^、]+、?", sentence):
        if cur and len(cur) + len(piece) > MAX_CUE_CHARS:
            parts.append(cur)
            cur = ""
        while len(piece) > MAX_CUE_CHARS:
            parts.append(piece[:MAX_CUE_CHARS])
            piece = piece[MAX_CUE_CHARS:]
        cur += piece
    if cur:
        parts.append(cur)
    total, t, cues = sum(weight(p) for p in parts), start, []
    for p in parts:
        d = (end - start) * weight(p) / total
        cues.append({"start": round(t, 3), "end": round(t + d, 3), "text": p.rstrip("、。")})
        t += d
    return cues


def reveal_time(sentence, start, end, pos):
    return start + (end - start) * weight(sentence[:pos]) / max(weight(sentence), 1e-6)


def build_scene(s, cfg):
    timeline = s.get("timeline") or [{"jp": s["narration"], "state": 0}]
    chunks, cues, states = [], [], []
    t, last_state = 0.0, None

    def add(pcm):
        nonlocal t
        chunks.append(pcm)
        t += len(pcm) / (2 * RATE)

    def set_state(k, at, timer=None):
        img = f"s{k}" if not timer else f"s{k}_t{timer[0]}of{timer[1]}"
        if not states or states[-1]["img"] != img:
            states.append({"t": round(at, 3), "state": k, "img": img, **({"timer": timer} if timer else {})})

    for item in timeline:
        k = item.get("state", 0)
        if "jp" in item:
            set_state(k, t)
            text = item["jp"]
            pending = sorted((text.index(r["at"]), r["state"]) for r in item.get("reveals", []))
            offset = 0
            for sent in split_sentences(text):
                pcm, dur = synth(sent, "ja-JP", cfg["voice"], cfg["rate"])
                if not chunks:
                    add(silence(cfg["pre"]))
                cues += chunk_cues(sent, t, t + dur)
                for pos, k2 in [x for x in pending if offset <= x[0] < offset + len(sent)]:
                    set_state(k2, reveal_time(sent, t, t + dur, pos - offset))
                offset += len(sent)
                add(pcm)
                add(silence(cfg["gap"]))
        elif "en" in item:
            set_state(k, t)
            add(synth(item["en"], "en-US", cfg["enVoice"], cfg["enRate"])[0])
        elif item.get("rec"):
            secs = math.ceil(float(item["hold"]))
            add(silence(cfg["beepGap"]))  # breath between the English audio and the beep
            for left in range(secs, 0, -1):
                set_state(k, t, [left, secs])
                add(beep(cfg) + silence(1 - cfg["beepSec"]) if left == secs else silence(1.0))
        else:
            set_state(k, t)
            secs = float(item["hold"])
            sfx = pop() if item.get("sfx") == "pop" else b""
            add(sfx + silence(secs - len(sfx) / (2 * RATE)))
    tail = cfg["post"] - (cfg["gap"] if "jp" in timeline[-1] else 0)
    if tail > 0:
        add(silence(tail))
    return b"".join(chunks), {"duration": round(t, 3), "cues": cues, "states": states}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*", type=int)
    args = ap.parse_args()
    config = project_config()
    os.makedirs(os.path.join(PROJ, "out", "audio"), exist_ok=True)
    for s in load_scenes():
        if args.ids and s["id"] not in args.ids:
            continue
        pcm, meta = build_scene(s, {**DEFAULTS, **tts_params(s, config)})
        base = os.path.join(PROJ, "out", "audio", f"scene_{s['id']:02d}")
        with wave.open(base + ".wav", "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
        json.dump(meta, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"scene_{s['id']:02d}: {meta['duration']:.2f}s, {len(meta['states'])} states, {len(meta['cues'])} cues")


if __name__ == "__main__":
    main()
