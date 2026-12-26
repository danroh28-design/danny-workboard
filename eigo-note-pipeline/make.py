"""Incremental build of one project (EIGO_PROJECT=projects/<name>).

Stages per scene, each skipped when its input hash is unchanged (hashes in out/cache/):
  tts (google_tts.py) -> render (render.js, all changed scenes in one browser) -> clip (build_video.py, 3 in parallel)
then concat -> out/<name>.mp4.

  python3 make.py                 build everything that changed
  python3 make.py --preview 3 4   build only these scenes; out/preview/scene_XX.mp4 + a contact sheet of their states
  python3 make.py --force 2       redo every stage of scene 2
  python3 make.py --release       also copy to out/<name>_vN.mp4, log md5/duration in out/releases.json, write chapters
Chapters come from scenes' "chapter" fields; YouTube wants the first at 0:00 and each at least 10 s.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import sys

import build_video
import google_tts

ROOT = os.path.dirname(os.path.abspath(__file__))
PROJ = google_tts.PROJ
ENCODE_WORKERS = 3


def out(*p):
    return os.path.join(PROJ, "out", *p)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def h(*parts):
    m = hashlib.sha256()
    for p in parts:
        m.update(p if isinstance(p, bytes) else str(p).encode())
        m.update(b"\0")
    return m.hexdigest()


def code(*names):
    return h(*[read(os.path.join(ROOT, n)) for n in names])


class Cache:
    def __init__(self, sid):
        self.path = out("cache", f"scene_{sid:02d}.json")
        self.d = json.load(open(self.path)) if os.path.exists(self.path) else {}

    def fresh(self, stage, digest, force=False):
        return not force and self.d.get(stage) == digest

    def save(self, stage, digest):
        self.d[stage] = digest
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        json.dump(self.d, open(self.path, "w"), indent=1)


def run(cmd):
    env = {**os.environ, "EIGO_PROJECT": PROJ}
    subprocess.run(cmd, check=True, cwd=ROOT, env=env)


def clip_inputs(sid):
    tag = f"scene_{sid:02d}"
    files = sorted(f for d in ("png", "subs") for f in [os.path.join(out(d), x) for x in os.listdir(out(d))]
                   if os.path.basename(f).startswith(tag + "_"))
    files += [out("audio", f"{tag}.wav"), out("audio", f"{tag}.json")]
    return h(*[read(f) for f in files], code("build_video.py"))


def build(scenes, force_ids):
    config = google_tts.project_config()
    caches = {s["id"]: Cache(s["id"]) for s in scenes}
    did = {s["id"]: [] for s in scenes}
    sj = {s["id"]: json.dumps(s, ensure_ascii=False, sort_keys=True) for s in scenes}

    for s in scenes:  # 1) TTS (network; cached per sentence)
        sid = s["id"]
        digest = h(sj[sid], json.dumps(google_tts.tts_params(s, config), sort_keys=True), code("google_tts.py"))
        if not caches[sid].fresh("tts", digest, sid in force_ids):
            run([sys.executable, "google_tts.py", str(sid)])
            caches[sid].save("tts", digest)
            did[sid].append("tts")

    todo, digests = [], {}  # 2) render changed scenes in one browser session
    for s in scenes:
        sid = s["id"]
        digests[sid] = h(sj[sid], code("render.js"), read(out("audio", f"scene_{sid:02d}.json")),
                         json.dumps(config.get("floorPlan"), sort_keys=True))
        if not caches[sid].fresh("render", digests[sid], sid in force_ids or "tts" in did[sid]):
            todo.append(sid)
    if todo:
        run(["node", "render.js", "--batch", *map(str, todo)])
        for sid in todo:
            caches[sid].save("render", digests[sid])
            did[sid].append("render")

    os.makedirs(out("clips"), exist_ok=True)  # 3) encode changed clips in parallel
    jobs = {s["id"]: clip_inputs(s["id"]) for s in scenes}
    jobs = {sid: d for sid, d in jobs.items() if not caches[sid].fresh("clip", d, sid in force_ids)}
    by_id = {s["id"]: s for s in scenes}
    with concurrent.futures.ThreadPoolExecutor(ENCODE_WORKERS) as pool:
        futs = {pool.submit(build_video.build_clip, by_id[sid], out()): sid for sid in jobs}
        for f in concurrent.futures.as_completed(futs):
            f.result()
            caches[futs[f]].save("clip", jobs[futs[f]])
            did[futs[f]].append("clip")

    for s in scenes:
        print(f"scene_{s['id']:02d}: {', '.join(did[s['id']]) or 'cached'}")
    return {s["id"]: out("clips", f"scene_{s['id']:02d}.mp4") for s in scenes}


def playlist(scenes, config, clips):
    """[(clip path, chapter title or None)]; config "playlist" may list ids, {"black": secs}, {"chapter": "..."}."""
    by_id = {s["id"]: s for s in scenes}
    items, pending = [], None
    for e in config.get("playlist") or [s["id"] for s in scenes]:
        if isinstance(e, dict) and "chapter" in e:
            pending = e["chapter"]
        elif isinstance(e, dict) and "black" in e:
            items.append((build_video.black_clip(e["black"], out("clips", f"black_{e['black']}.mp4")), pending))
            pending = None
        else:
            items.append((clips[e], pending or by_id[e].get("chapter")))
            pending = None
    return items


def fmt(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def chapters(items):
    t, rows = 0.0, []
    for path, title in items:
        if title:
            rows.append((t, title))
        t += build_video.duration(path)
    if rows and rows[0][0] > 0.5:
        print("warning: first chapter is not at 0:00")
    for (a, title), (b, _) in zip(rows, rows[1:] + [(t, None)]):
        if b - a < 10:
            print(f"warning: chapter '{title}' is {b - a:.1f}s (< 10 s)")
    return [f"{fmt(a)} {title}" for a, title in rows]


def release(final, name, chapter_lines):
    log_path = out("releases.json")
    log = json.load(open(log_path)) if os.path.exists(log_path) else []
    v = max([r["version"] for r in log], default=0) + 1
    versioned = out(f"{name}_v{v}.mp4")
    shutil.copyfile(final, versioned)
    md5 = hashlib.md5(read(versioned)).hexdigest()
    dur = build_video.duration(versioned)
    log.append({"version": v, "file": os.path.basename(versioned), "md5": md5, "duration_sec": round(dur, 2)})
    json.dump(log, open(log_path, "w"), indent=1)
    with open(out(f"{name}_v{v}_chapters.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(chapter_lines) + "\n")
    print(f"release: {versioned}\nmd5: {md5}\nlength: {int(dur // 60)}:{dur % 60:05.2f}\nchapters:")
    print("\n".join(chapter_lines))


def contact_sheet(sid, path):
    from PIL import Image
    meta = json.load(open(out("audio", f"scene_{sid:02d}.json")))
    imgs = [Image.open(out("png", f"scene_{sid:02d}_{s['img']}.png")) for s in meta["states"] if "timer" not in s]
    sheet = Image.new("RGB", (480 * len(imgs), 270), "white")
    for i, im in enumerate(imgs):
        sheet.paste(im.convert("RGB").resize((480, 270)), (480 * i, 0))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", nargs="+", type=int)
    ap.add_argument("--force", nargs="+", type=int, default=[])
    ap.add_argument("--release", action="store_true")
    args = ap.parse_args()
    scenes = google_tts.load_scenes()
    config = google_tts.project_config()
    name = config.get("name") or os.path.basename(PROJ)
    if args.preview:
        sel = [s for s in scenes if s["id"] in args.preview]
        clips = build(sel, set(args.force))
        os.makedirs(out("preview"), exist_ok=True)
        for sid, c in clips.items():
            shutil.copyfile(c, out("preview", f"scene_{sid:02d}.mp4"))
            contact_sheet(sid, out("preview", f"scene_{sid:02d}_states.png"))
            print(f"preview: out/preview/scene_{sid:02d}.mp4, out/preview/scene_{sid:02d}_states.png")
        return
    clips = build(scenes, set(args.force))
    items = playlist(scenes, config, clips)
    final = build_video.concat([p for p, _ in items], out(f"{name}.mp4"), config.get("bgm"))
    lines = chapters(items)
    print(f"done: {final}")
    if args.release:
        release(final, name, lines)


if __name__ == "__main__":
    main()
