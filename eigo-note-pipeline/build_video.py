"""Scene clips and the final concat.

build_clip: state PNGs (held per out/audio/scene_XX.json) + subtitle PNG overlays + scene audio -> out/clips/scene_XX.mp4,
with HEAD/TAIL padding and a short fade (FAST_FADE for scenes marked fastCut).
concat: joins clips and normalizes loudness to -14 LUFS (YouTube's reference) with one fixed gain plus a peak limiter.
"""
import json
import os
import subprocess

HEAD, TAIL, FADE, FAST_FADE, FPS = 0.3, 0.5, 0.25, 0.12, 30
TARGET_LUFS, LIMIT = -14.0, 0.84  # 0.84 linear ~ -1.5 dBFS


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def build_clip(scene, proj_out):
    sid = scene["id"]
    tag = f"scene_{sid:02d}"
    meta = json.load(open(os.path.join(proj_out, "audio", f"{tag}.json"), encoding="utf-8"))
    wav = os.path.join(proj_out, "audio", f"{tag}.wav")
    total = HEAD + meta["duration"] + TAIL
    # Image sequence: state k shows from HEAD + t_k (the first one from 0) until the next state.
    starts = [0.0] + [HEAD + s["t"] for s in meta["states"][1:]] + [total]
    listing = os.path.join(proj_out, "clips", f"{tag}_images.txt")
    with open(listing, "w") as f:
        for s, a, b in zip(meta["states"], starts, starts[1:]):
            f.write(f"file '{os.path.join(proj_out, 'png', f'{tag}_{s['img']}.png')}'\nduration {b - a:.3f}\n")
        f.write(f"file '{os.path.join(proj_out, 'png', f'{tag}_{meta['states'][-1]['img']}.png')}'\n")
    inputs = ["-f", "concat", "-safe", "0", "-i", listing]
    graph, last = [f"[0:v]fps={FPS},format=rgba[v0]"], "v0"
    for i, c in enumerate(meta["cues"]):
        inputs += ["-i", os.path.join(proj_out, "subs", f"{tag}_c{i:02d}.png")]
        a, b = HEAD + c["start"], HEAD + c["end"]
        graph.append(f"[{last}][{i + 1}:v]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[v{i + 1}]")
        last = f"v{i + 1}"
    fade = scene.get("fade", FAST_FADE if scene.get("fastCut") else FADE)
    color = f":c=0x{scene['fadeColor']}" if scene.get("fadeColor") else ""  # fade through paper colour, not black
    graph.append(f"[{last}]fade=t=in:st=0:d={fade}{color},fade=t=out:st={total - fade:.3f}:d={fade}{color},format=yuv420p[v]")
    n = len(meta["cues"]) + 1
    inputs += ["-i", wav]
    graph.append(f"[{n}:a]adelay={int(HEAD * 1000)}:all=1,apad,atrim=0:{total:.3f},aresample=48000,"
                 f"aformat=channel_layouts=stereo[a]")
    out = os.path.join(proj_out, "clips", f"{tag}.mp4")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
         "-t", f"{total:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out])
    return out


def black_clip(secs, out):
    """Silent black clip with the same stream format as scene clips, so concat can copy streams."""
    if not os.path.exists(out):
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=black:s=1920x1080:r={FPS}", "-f", "lavfi",
             "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{secs:.3f}", "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", out])
    return out


def make_bgm(seconds, out):
    """Original low-key ambient bed: slowly breathing sine partials of a C-major pentatonic chord plus soft
    filtered noise, with long fades. Generated here, so there is no licensing question."""
    notes = [130.81, 196.00, 220.00, 293.66, 329.63, 392.00]
    rates = [0.031, 0.043, 0.027, 0.052, 0.037, 0.023]
    expr = "+".join(f"0.06*(0.55+0.45*sin(2*PI*{r}*t+{i}))*sin(2*PI*{f}*t)" for i, (f, r) in enumerate(zip(notes, rates)))
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={seconds:.2f}",
         "-f", "lavfi", "-i", f"anoisesrc=c=pink:r=48000:a=0.02:d={seconds:.2f}",
         "-filter_complex", "[1:a]lowpass=f=500,volume=0.5[n];[0:a][n]amix=inputs=2:normalize=0,"
         "lowpass=f=2400,aecho=0.8:0.7:120|260:0.25|0.18,"
         f"afade=t=in:d=4,afade=t=out:st={max(seconds - 6, 0):.2f}:d=6,aformat=channel_layouts=stereo",
         "-c:a", "pcm_s16le", out])
    return out


def concat(clips, out, bgm=None):
    """Join clips; optional bgm {"style": "ambient", "gainDb": -24} is mixed under the voice before normalizing."""
    listing = os.path.join(os.path.dirname(out), "concat.txt")
    with open(listing, "w") as f:
        f.writelines(f"file '{c}'\n" for c in clips)
    joined = os.path.join(os.path.dirname(out), "joined.mp4")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", joined])
    src, mix = ["-i", joined], "[0:a]anull[m]"
    if bgm:
        bed = make_bgm(duration(joined), os.path.join(os.path.dirname(out), "bgm.wav"))
        src += ["-i", bed]
        mix = f"[1:a]volume={bgm.get('gainDb', -24)}dB[b];[0:a][b]amix=inputs=2:duration=first:normalize=0[m]"
    # Measure once, then apply one fixed gain + limiter. (Single-pass loudnorm rides the gain and pumps quiet
    # openings, e.g. the silent chip intro, up to full level.)
    r = subprocess.run(["ffmpeg", "-hide_banner", *src, "-filter_complex",
                        f"{mix};[m]loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json[o]", "-map", "[o]",
                        "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    measured = float(json.loads(r[r.rindex("{"):r.rindex("}") + 1])["input_i"])
    af = f"{mix};[m]volume={TARGET_LUFS - measured:.2f}dB,alimiter=limit={LIMIT}:level=false:attack=2:release=50[o]"
    run(["ffmpeg", "-y", *src, "-filter_complex", af, "-map", "0:v", "-map", "[o]", "-c:v", "copy",
         "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    return out
