"""Generate a Listen-and-Repeat practice project (videos 6+) from projects/<name>/spec.json.

Structure (10 scenes): silent chip intro -> scenario -> 7 sentences -> outro. No difficulty callouts.
spec.json: {name, title, sub, scenarioNarr, thumbSub, sentences: [[en, ja, zoneLabel] x7], zones: [...]}
Writes scenes.json and config.json next to spec.json.
Usage: python3 gen_practice.py projects/video9
"""
import json
import os
import sys

OUTRO = "英語力ノートでは、こうした実践的な練習を定期的に投稿しています。次の実践編もお楽しみに。チャンネル登録してお待ちください。"


def rec_secs(en):
    """Response window grows with sentence length: 8 s at 8 words up to 12 s (iBT range)."""
    return max(8, min(12, round(8 + (len(en.split()) - 8) * 4 / 14)))


def build(spec):
    # Scene 1: no narration; three chips pop in 0.3 s apart (UI pop only); held 2.0 s so the scene runs ~4.6 s.
    chips = {"id": 1, "layout": "chips", "fastCut": True, "narration": "", "head": "本番の条件",
             "chapter": "本番の条件とシナリオ",
             "items": [{"icon": "doc", "text": "1シナリオ×7文"}, {"icon": "timer", "text": "8〜12秒で解答"},
                       {"icon": "once", "text": "音声は1回のみ"}],
             "states": [{"shown": k} for k in range(4)],
             "timeline": [{"hold": 0.8, "state": 0}, {"hold": 0.3, "state": 1, "sfx": "pop"},
                          {"hold": 0.3, "state": 2, "sfx": "pop"}, {"hold": 2.0, "state": 3, "sfx": "pop"}]}
    scenario = {"id": 2, "layout": "scenario", "narration": spec["scenarioNarr"], "tag": "シナリオ", "kicker": "今日の練習",
                "title": spec["title"], "sub": spec["sub"], "note": "※練習用の例です。実際の試験問題ではありません。"}
    scenes = [chips, scenario]
    for i, (en, ja, zone) in enumerate(spec["sentences"]):
        rec = rec_secs(en)
        scenes.append({"id": i + 3, "layout": "practice", "fastCut": True, "n": i + 1, "text": en, "ja": ja,
                       "zoneLabel": zone, "recSecs": rec, "narration": "",
                       "states": [{"phase": p} for p in ("ready", "listen", "repeat", "text", "trans")],
                       "timeline": [{"hold": 0.8, "state": 0}, {"hold": 0.4, "state": 1}, {"en": en, "state": 1},
                                    {"hold": rec, "rec": True, "state": 2}, {"hold": 0.3, "state": 3},
                                    {"en": en, "state": 3}, {"hold": 0.8, "state": 3},
                                    {"hold": 5.0 if i == 6 else 3.5, "state": 4}],
                       "chapter": f"文{i + 1} {zone}"})
    scenes.append({"id": 10, "layout": "outro", "narration": OUTRO, "sub": "実践的な練習を定期的に投稿中", "next": "実践編",
                   "states": [{"pressed": False}, {"pressed": True}],
                   "timeline": [{"jp": OUTRO, "state": 0, "reveals": [{"at": "お待ちください", "state": 1}]}],
                   "chapter": "次回予告"})
    return scenes


def main():
    d = sys.argv[1]
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    assert len(spec["sentences"]) == 7
    scenes = build(spec)
    json.dump(scenes, open(os.path.join(d, "scenes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    config = {"name": spec["name"], "loudness": "linear", "floorPlan": {"zones": spec["zones"]}}
    json.dump(config, open(os.path.join(d, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(spec["name"], "recSecs", [s["recSecs"] for s in scenes if s["layout"] == "practice"])


if __name__ == "__main__":
    main()
