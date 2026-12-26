# 英語力ノート video pipeline

Builds the channel's 1920x1080 explainer/practice videos from a `scenes.json` per project.

- `google_tts.py` — timeline → narration/English audio (Google Cloud TTS, cached in `tts_cache/`), subtitle cues, state times.
- `render.js` — HTML/CSS layouts → state PNGs and subtitle PNGs (Node + Playwright Chromium).
- `build_video.py` — per-scene clips (images + subtitles + audio), concat, loudness -14 LUFS.
- `make.py` — incremental build; `--preview ids`, `--force ids`, `--release` (versioned file, md5, chapters).
- `gen_practice.py` — Listen-and-Repeat project (silent chip intro → scenario → 7 sentences → outro) from a spec JSON.
- `thumb.py` — practice thumbnail (1280x720).

Projects live in `projects/<name>/` (`spec.json`, generated `scenes.json`, `config.json`); select one with
`EIGO_PROJECT=projects/video9`. Google TTS auth comes from the environment's network secret for
texttospeech.googleapis.com (header `x-goog-api-key`), so no key is stored here.
