"""Generate an expression-shadowing project (video 11 format) from projects/<name>/spec.json.

Structure: title (one Japanese line) -> loop 1 (English audio + Japanese text on screen) -> loops 2..N (English only)
-> outro. Each category opens with a short silent name card. Per item: English TTS once, then a silent window for
shadowing; no scenario, no countdown, no "practice example" notice. Frame phrases are marked **like this** in the
spec and drawn bold on a highlighter. Optional low-key BGM: spec "bgm" (passed to config).
spec.json: {name, titleNarr, outroNarr, loops, categories: [{ja, items: [[en_with_**frame**, ja], ...]}], thumb}
Usage: python3 gen_shadowing.py projects/video11
"""
import json
import os
import sys

GAP = 5.7       # default silence between the end of one English line and the next (spec "gap" overrides)
PAD = 1.2       # TTS tail 0.4 s + clip padding 0.5 + 0.3 s already inside that gap
CARD = 0.6      # category card hold (+0.8 s padding)
ITEM_FADE = 0.2  # items fade through the paper colour, not black


def build(spec):
    plain = lambda s: s.replace("**", "")
    scenes = [{"id": 1, "layout": "shadowTitle", "pageno": False, "narration": spec["titleNarr"], "chapter": "はじめに・1周目（和訳つき）",
               "kicker": "TOEFL iBT Speaking", "title": spec.get("title", "表現シャドーイング"), "sub": "スピーキングですぐ使える表現32",
               "timeline": [{"hold": 0.6, "state": 0}, {"jp": spec["titleNarr"], "state": 0}, {"hold": 0.6, "state": 0}]}]
    total = sum(len(c["items"]) for c in spec["categories"])
    for loop in range(1, spec["loops"] + 1):
        n = 0
        for ci, cat in enumerate(spec["categories"]):
            chapter = None
            if ci == 0:
                chapter = None if loop == 1 else f"{loop}周目"  # the title (< 10 s) shares loop 1's chapter
            scenes.append({"id": len(scenes) + 1, "layout": "category", "loop": loop, "loops": spec["loops"],
                           "cat": cat["ja"], "catNo": ci + 1, "cats": len(spec["categories"]), "pageno": False,
                           "fade": ITEM_FADE, "fadeColor": "FBF6EC", "narration": "",
                           "timeline": [{"hold": CARD, "state": 0}], **({"chapter": chapter} if chapter else {})})
            for en, ja in cat["items"]:
                n += 1
                scenes.append({"id": len(scenes) + 1, "layout": "expr", "loop": loop, "loops": spec["loops"],
                               "cat": cat["ja"], "n": n, "total": total, "text": en,
                               "ja": ja if loop == 1 else "", "pageno": False, "fade": ITEM_FADE, "fadeColor": "FBF6EC",
                               "narration": "", "states": [{"phase": "listen"}, {"phase": "shadow"}],
                               "timeline": [{"en": plain(en), "state": 0}, {"hold": round(spec.get("gap", GAP) - PAD, 2), "state": 1}]})
    scenes.append({"id": len(scenes) + 1, "layout": "outro", "pageno": False, "narration": spec["outroNarr"], "chapter": "おわりに",
                   "sub": "表現トレーニングを定期的に投稿中", "next": None,
                   "states": [{"pressed": False}, {"pressed": True}],
                   "timeline": [{"jp": spec["outroNarr"], "state": 0, "reveals": [{"at": "お待ちください", "state": 1}]}]})
    for s in scenes:
        assert s.get("text", "").count("**") % 2 == 0, s  # every frame marker is closed
    return scenes


def main():
    d = sys.argv[1]
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    scenes = build(spec)
    json.dump(scenes, open(os.path.join(d, "scenes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    config = {"name": spec["name"], "loudness": "linear"}
    if spec.get("bgm"):  # e.g. {"style": "ambient", "gainDb": -11}; video11 ships without BGM
        config["bgm"] = spec["bgm"]
    json.dump(config, open(os.path.join(d, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(spec["name"], len(scenes), "scenes")


if __name__ == "__main__":
    main()
