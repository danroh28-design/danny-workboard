"""Generate a Take an Interview practice project (video 12 format) from projects/<name>/spec.json.

Scenes: silent two-chip intro -> key points (narrated) -> interview theme (+ practice notice) -> questions 1..4
(question audio once, then a recording window: mic, red REC light, level meter, numeric countdown, no on-screen
claim about the time limit) -> "模範解答" card -> model answers (English TTS sentence by sentence, the spoken
sentence in bold with its Japanese translation below) -> outro.
spec.json: {name, keyNarr, themeNarr, theme{tag,kicker,title,sub}, answerSecs,
            questions: [{en, ja, answer: [[en_sentence, ja_sentence], ...]}], thumb}
Usage: python3 gen_interview.py projects/video12
"""
import json
import os
import sys

GAP = 0.3  # pause between model-answer sentences
OUTRO = "英語力ノートでは、こうした実践的な練習を定期的に投稿しています。次の実践編もお楽しみに。チャンネル登録してお待ちください。"


def build(spec):
    qs = spec["questions"]
    scenes = [
        {"id": 1, "layout": "chips", "fastCut": True, "narration": "", "head": "本番の条件",
         "chapter": "本番の条件とテーマ",
         "items": [{"icon": "doc", "text": f"1インタビュー×{len(qs)}問"}, {"icon": "once", "text": "音声は1回のみ"}],
         "states": [{"shown": k} for k in range(3)],
         "timeline": [{"hold": 0.8, "state": 0}, {"hold": 0.3, "state": 1, "sfx": "pop"},
                      {"hold": 1.2, "state": 2, "sfx": "pop"}]},
        {"id": 2, "layout": "keypoints", "fastCut": True, "narration": spec["keyNarr"], "head": "Take an Interview",
         "items": [{"icon": "interview", "big": "模擬対話", "text": "事前録音された<br>面接官と"},
                   {"icon": "doc", "big": f"1インタビュー×{len(qs)}問", "text": "1つのテーマで<br>4つの質問"},
                   {"icon": "score", "big": "AI＋採点者", "text": "AIの分析と<br>ETS公認の採点者"}],
         "states": [{"shown": k} for k in range(4)],
         "timeline": [{"jp": spec["keyNarr"], "state": 0, "reveals": [
             {"at": "事前録音", "state": 1}, {"at": "1つのインタビュー", "state": 2}, {"at": "採点は", "state": 3}]},
             {"hold": 0.6, "state": 3}]},
        {"id": 3, "layout": "theme", "narration": spec["themeNarr"], **spec["theme"],
         "note": "※練習用の例です。実際の試験問題ではありません。",
         "timeline": [{"jp": spec["themeNarr"], "state": 0}]},
    ]
    for i, q in enumerate(qs):
        scenes.append({"id": len(scenes) + 1, "layout": "interview", "fastCut": True, "n": i + 1, "of": len(qs),
                       "question": q["en"], "questionJa": q["ja"], "answerSecs": spec["answerSecs"], "narration": "",
                       "chapter": f"Q{i + 1}",
                       "states": [{"phase": p} for p in ("ready", "listen", "answer", "done")],
                       "timeline": [{"hold": 0.6, "state": 0}, {"hold": 0.3, "state": 1}, {"en": q["en"], "state": 1},
                                    {"hold": spec["answerSecs"], "rec": True, "state": 2}, {"hold": 1.0, "state": 3}]})
    scenes.append({"id": len(scenes) + 1, "layout": "answersTitle", "narration": "", "title": "模範解答",
                   "sub": f"{len(qs)}つの質問の解答例", "chapter": "模範解答 Q1",
                   "timeline": [{"hold": 1.6, "state": 0}]})
    for i, q in enumerate(qs):
        words = sum(len(e.split()) for e, _ in q["answer"])
        # Sentence by sentence (so the spoken one can be bold), with a short breath between sentences.
        tl = [{"hold": 0.6, "state": 0}]
        for k, (e, _) in enumerate(q["answer"]):
            tl += ([{"hold": GAP, "state": k + 1}] if k else []) + [{"en": e, "state": k + 1}]
        tl.append({"hold": 1.2, "state": len(q["answer"])})
        scenes.append({"id": len(scenes) + 1, "layout": "answer", "n": i + 1, "question": q["en"],
                       "sentences": q["answer"], "big": words > 140, "narration": "", "pageno": False,
                       **({"chapter": f"模範解答 Q{i + 1}"} if i else {}),
                       "states": [{"k": -1}] + [{"k": k} for k in range(len(q["answer"]))], "timeline": tl})
    scenes.append({"id": len(scenes) + 1, "layout": "outro", "pageno": False, "narration": OUTRO, "sub": "実践的な練習を定期的に投稿中",
                   "next": "実践編", "chapter": "おわりに", "states": [{"pressed": False}, {"pressed": True}],
                   "timeline": [{"jp": OUTRO, "state": 0, "reveals": [{"at": "お待ちください", "state": 1}]}]})
    return scenes


def main():
    d = sys.argv[1]
    spec = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    scenes = build(spec)
    json.dump(scenes, open(os.path.join(d, "scenes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"name": spec["name"], "loudness": "linear"},
              open(os.path.join(d, "config.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(spec["name"], len(scenes), "scenes")


if __name__ == "__main__":
    main()
