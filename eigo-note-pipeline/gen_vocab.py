"""Generate a vocabulary listen-through project (video 3 format; video 14 = part 2) from projects/<name>/spec.json.

Scenes: intro (Japanese narration) -> one card per word (English TTS: word, 1.0 s, definition, 1.0 s, example,
0.8 s, example again; 4.0 s between words) -> outro. The word cards play `loops` times with a `blackSecs`
blackout between loops (config "playlist"); chapters: はじめに / 30単語（1周目） / 2周目.. / おわりに.
Screen: word (Latin) + Japanese gloss + example (English only); the definition is spoken, not shown.
spec.json: {name, loops, blackSecs, introNarr, outroNarr, title, words: [{word, ja, def, ex}], thumb}
Usage: python3 gen_vocab.py projects/video14
"""
import json
import os
import sys

BETWEEN = 4.0  # silence between words; TTS tail 0.4 s + clip padding 0.8 s are part of it
PAD = 1.2


def build(spec):
    words = spec["words"]
    scenes = [{"id": 1, "layout": "listenIntro", "narration": spec["introNarr"], "pageno": False, "title": spec["title"],
               "hand": "そのまま流してください", "sub": "聞き流し用", "chapter": "はじめに",
               "timeline": [{"hold": 0.6, "state": 0}, {"jp": spec["introNarr"], "state": 0}, {"hold": 0.8, "state": 0}]}]
    for i, w in enumerate(words):
        scenes.append({"id": i + 2, "layout": "vocab", "pageno": False, "n": i + 1, "total": len(words), **w,
                       "fade": 0.25, "fadeColor": "FBF6EC", "narration": "",
                       "timeline": [{"en": w["word"], "state": 0}, {"hold": 1.0, "state": 0}, {"en": w["def"], "state": 0},
                                    {"hold": 1.0, "state": 0}, {"en": w["ex"], "state": 0}, {"hold": 0.8, "state": 0},
                                    {"en": w["ex"], "state": 0}, {"hold": round(BETWEEN - PAD, 2), "state": 0}]})
    scenes.append({"id": len(words) + 2, "layout": "outro", "pageno": False, "narration": spec["outroNarr"],
                   "sub": "聞き流し用動画を定期的に投稿中", "next": None, "states": [{"pressed": False}, {"pressed": True}],
                   "timeline": [{"jp": spec["outroNarr"], "state": 0, "reveals": [{"at": "英語力ノートでは", "state": 1}]}]})
    ids = [s["id"] for s in scenes[1:-1]]
    playlist = [1, {"chapter": f"{len(words)}単語（1周目）"}, *ids]
    for loop in range(2, spec["loops"] + 1):
        playlist += [{"black": spec["blackSecs"]}, {"chapter": f"{loop}周目"}, *ids]
    playlist += [{"chapter": "おわりに"}, scenes[-1]["id"]]
    return scenes, playlist


def main():
    d = sys.argv[1]
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    scenes, playlist = build(spec)
    json.dump(scenes, open(os.path.join(d, "scenes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"name": spec["name"], "loudness": "linear", "playlist": playlist},
              open(os.path.join(d, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(spec["name"], len(scenes), "scenes,", len(playlist), "playlist entries")


if __name__ == "__main__":
    main()
