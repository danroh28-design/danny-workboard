"""Practice-episode thumbnail (1280x720, final canvas template ThumbPractice) -> out/thumb_<name>.png.
Usage: EIGO_PROJECT=projects/video9 python3 thumb.py   (practice: spec "thumbSub"; other formats: spec "thumb")"""
import json
import os
import subprocess

import google_tts

PROJ = google_tts.PROJ

HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=BIZ+UDPGothic:wght@400;700&family=Shippori+Antique+B1&family=Yomogi&display=swap" rel="stylesheet">
<style>body{margin:0}.hlt{background:linear-gradient(transparent 56%,#FFE066 56%,#FFE066 94%,transparent 94%);padding:0 6px}</style></head><body>
<div style="width:1280px;height:720px;box-sizing:border-box;position:relative;overflow:hidden;background-color:#FBF6EC;background-image:repeating-linear-gradient(to bottom,transparent 0px,transparent 58px,#D7E3F0 58px,#D7E3F0 60px);font-family:'BIZ UDPGothic',sans-serif;color:#2B2320">
<div style="position:absolute;left:132px;top:0;bottom:0;width:3px;background:#E8A0A0"></div>
<div style="position:absolute;left:196px;top:84px;right:64px;display:flex;flex-direction:column;align-items:flex-start;gap:34px">
<div style="display:flex;align-items:center;gap:14px;font-size:28px;font-weight:700;padding:10px 22px;border:3px solid #2B2320;border-radius:999px;background:#FBF6EC">%TAG%</div>
<h1 style="margin:0;font-family:'Shippori Antique B1',serif;font-weight:400;font-size:112px;line-height:1.22;letter-spacing:0.01em">%H1%</h1>
<div style="font-size:42px;font-weight:700;background:#FBF6EC;padding:2px 4px">%SUB%</div>
</div>
<div style="position:absolute;right:72px;top:100px;font-family:'Yomogi',cursive;font-size:38px;transform:rotate(-6deg);background:#FBF6EC;padding:0 6px">%ASIDE%</div>
<div style="position:absolute;right:64px;bottom:40px;display:flex;align-items:center;gap:14px;background:#FBF6EC;padding:6px 10px">%LOGO%
<div style="font-family:'Shippori Antique B1',serif;font-size:36px;white-space:nowrap">英語力ノート</div></div>
</div></body></html>"""

SHOT = """const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY } : undefined });
  const p = await b.newPage({ viewport: { width: 1280, height: 720 } });
  await p.goto('file://' + process.argv[2], { waitUntil: 'networkidle' });
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: process.argv[3] });
  await b.close();
})();"""


def main():
    spec = json.load(open(os.path.join(PROJ, "spec.json"), encoding="utf-8"))
    logo = subprocess.run(["node", "-e", "const s=require('fs').readFileSync('render.js','utf8');"
                           "eval(s.slice(s.indexOf('let maskN'), s.indexOf('const ICONS')));process.stdout.write(LOGO(58))"],
                          capture_output=True, text=True, check=True, cwd=os.path.dirname(os.path.abspath(__file__))).stdout
    os.makedirs(os.path.join(PROJ, "out"), exist_ok=True)
    html = os.path.join(PROJ, "out", f"thumb_{spec['name']}.html")
    png = os.path.join(PROJ, "out", f"thumb_{spec['name']}.png")
    # Practice episodes use the defaults; other formats give spec "thumb": {tag, h1, sub, aside}.
    th = {"tag": 'SPEAKING<span style="color:#6E675C">／</span>Listen and Repeat',
          "h1": '本番形式で<br><span class="hlt">7文 実践練習</span>', "sub": spec.get("thumbSub", ""),
          "aside": "一語一句そのまま！", **spec.get("thumb", {})}
    page = HTML
    for k in ("tag", "h1", "sub", "aside"):
        page = page.replace(f"%{k.upper()}%", th[k])
    open(html, "w", encoding="utf-8").write(page.replace("%LOGO%", logo))
    js = os.path.join(PROJ, "out", "shot.js")
    open(js, "w").write(SHOT)
    subprocess.run(["node", js, html, png], check=True, env={**os.environ, "NODE_PATH": subprocess.run(
        ["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()})
    print(png)


if __name__ == "__main__":
    main()
