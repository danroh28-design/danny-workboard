// Renders scene states to out/png/scene_XX_<img>.png and subtitle cues to out/subs/scene_XX_cNN.png (1920x1080).
// Needs out/audio/scene_XX.json (google_tts.py) for the state list and cues.
// Usage: node render.js [--batch] [ids...]   (EIGO_PROJECT selects the project folder)
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const ROOT = __dirname;
const PROJ = path.resolve(process.env.EIGO_PROJECT || ROOT);
const scenes = JSON.parse(fs.readFileSync(path.join(PROJ, 'scenes.json'), 'utf8'));
const cfgPath = path.join(PROJ, 'config.json');
const CFG = fs.existsSync(cfgPath) ? JSON.parse(fs.readFileSync(cfgPath, 'utf8')) : {};
const pad = (n) => String(n).padStart(2, '0');
const out = (...p) => path.join(PROJ, 'out', ...p);

// Brand (final canvas): ground, ink, rule, margin, highlighter; sub grey only at >= 24px.
const FONTS = 'https://fonts.googleapis.com/css2?family=BIZ+UDPGothic:wght@400;700&family=Shippori+Antique+B1&family=DotGothic16&family=Yomogi&display=swap';
const CSS = `
:root{--bg:#FBF6EC;--ink:#2B2320;--rule:#D7E3F0;--margin:#E8A0A0;--hl:#FFE066;--sub:#8A8276;--soft:#5E564C}
*{box-sizing:border-box}
body{margin:0;width:1920px;height:1080px;overflow:hidden;font-family:'BIZ UDPGothic',sans-serif;color:var(--ink)}
.page{position:absolute;inset:0;background-color:var(--bg);
  background-image:repeating-linear-gradient(to bottom,transparent 0,transparent 56px,var(--rule) 56px,var(--rule) 58px)}
.page::before{content:'';position:absolute;left:144px;top:0;bottom:0;width:3px;background:var(--margin)}
.page::after{content:'';position:absolute;right:0;bottom:0;width:84px;height:84px;background:linear-gradient(135deg,transparent 50%,#E9DFC9 50%)}
.foot{position:absolute;top:30px;left:190px;display:flex;align-items:center;gap:12px;font-size:34px;font-weight:700}
.pageno{position:absolute;top:44px;right:72px;font-family:'DotGothic16';font-size:34px;color:var(--sub)}
.content{position:absolute;left:220px;right:150px;top:130px;bottom:110px}
.shippori{font-family:'Shippori Antique B1',serif;font-weight:400}
.dot{font-family:'DotGothic16'}
.yomogi{font-family:'Yomogi',cursive}
.hl{position:relative;z-index:0;padding:0 8px}
.hl::after{content:'';position:absolute;z-index:-1;left:-6px;right:-14px;bottom:0.02em;height:0.36em;background:var(--hl);transform:skewX(-14deg) rotate(-0.8deg)}
.tag{display:inline-block;background:var(--hl);padding:8px 28px;font-family:'Shippori Antique B1',serif;font-size:44px;box-shadow:4px 4px 0 #E9DFC9}
.frame{font-weight:700;background:linear-gradient(transparent 52%,var(--hl) 52%,var(--hl) 94%,transparent 94%);padding:0 4px}
.card{background:#FFFFFF;border:4px solid var(--ink);border-radius:24px;box-shadow:0 10px 0 rgba(43,35,32,.08)}
.sub{position:absolute;left:0;right:0;margin:0 auto;width:fit-content;bottom:44px;max-width:1720px;background:#FFFFFF;border:3px solid var(--ink);
  border-radius:18px;padding:16px 44px;font-size:48px;font-weight:700;line-height:1.35;text-align:center;text-wrap:balance;
  box-shadow:0 6px 0 rgba(43,35,32,.08)}
`;

// Final logo: notebook with a diagonal pen, pen masked out of the notebook strokes. Unique mask id per use.
let maskN = 0;
function LOGO(w, stroke = 18) {
  const id = `mk${++maskN}`;
  const pen = 'M0 0 L44 -18 L210 -18 Q222 -18 222 -6 L222 6 Q222 18 210 18 L44 18 Z';
  return `<svg viewBox="0 0 320 320" width="${w}" height="${w}" aria-hidden="true">
<defs><mask id="${id}" maskUnits="userSpaceOnUse" x="0" y="0" width="320" height="320"><rect width="320" height="320" fill="#fff"/><path transform="translate(132 262) rotate(-45)" d="${pen}" fill="#000" stroke="#000" stroke-width="34" stroke-linejoin="round"/></mask></defs>
<g mask="url(#${id})" fill="none" stroke="#2B2320" stroke-width="${stroke}" stroke-linecap="round"><rect x="24" y="20" width="206" height="270" rx="30"/><line x1="68" y1="78" x2="182" y2="78"/><line x1="68" y1="116" x2="182" y2="116"/><line x1="68" y1="154" x2="182" y2="154"/></g>
<g transform="translate(132 262) rotate(-45)" fill="none" stroke="#2B2320" stroke-width="${stroke}" stroke-linejoin="round" stroke-linecap="round"><path d="${pen}"/><line x1="44" y1="-18" x2="44" y2="18"/><line x1="188" y1="-18" x2="188" y2="18"/></g></svg>`;
}

const ICONS = {
  doc: `<svg viewBox="0 0 120 120" fill="none" stroke="#2B2320" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M30 12h44l20 20v76H30z"/><path d="M74 12v20h20"/><path d="M44 54h36M44 70h36M44 86h24"/></svg>`,
  timer: `<svg viewBox="0 0 120 120" fill="none" stroke="#2B2320" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><circle cx="60" cy="66" r="40"/><path d="M60 66V44M48 12h24M60 12v14M92 34l8-8"/></svg>`,
  once: `<svg viewBox="0 0 120 120" fill="none" stroke="#2B2320" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M22 46h18l24-20v68L40 74H22z"/><path d="M80 44c8 8 8 24 0 32M92 32c16 16 16 40 0 56"/></svg>`,
  ear: `<svg viewBox="0 0 120 120" fill="none" stroke="#2B2320" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M40 52a26 26 0 1 1 46 16c-8 9-14 13-14 24a14 14 0 0 1-26 6"/><path d="M54 54a10 10 0 1 1 18 6"/><path d="M18 40c-5 10-5 22 0 32" opacity=".5"/><path d="M8 32c-8 16-8 32 0 48" opacity=".3"/></svg>`,
  mic: `<svg viewBox="0 0 120 120" fill="none" stroke="#2B2320" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><rect x="44" y="12" width="32" height="58" rx="16"/><path d="M28 56a32 32 0 0 0 64 0M60 88v18M44 106h32"/></svg>`,
};

const vis = (on) => (on ? '' : 'visibility:hidden;');

// ---- Floor plan (zones from config.json floorPlan.zones; visited in sentence order 1..7) ----
function floorPlan(current, width) {
  const zones = (CFG.floorPlan && CFG.floorPlan.zones) || [];
  const zone = (z) => {
    const on = z.n && z.n === current, done = z.n && current && z.n < current;
    const fill = on ? '#FFE066' : done ? '#FFF6CF' : '#FFFFFF';
    let deco = '';
    if (z.tables) for (let r = 0; r < 2; r++) for (let c = 0; c < 3; c++)
      deco += `<circle cx="${z.x + z.w * (c + 1) / 4}" cy="${z.y + z.h * (r ? 0.8 : 0.2)}" r="13" fill="#FFFFFF" stroke="#2B2320" stroke-width="3" opacity=".5"/>`;
    if (z.counter) deco += `<line x1="${z.x + 24}" y1="${z.y + 22}" x2="${z.x + z.w - 24}" y2="${z.y + 22}" stroke="#2B2320" stroke-width="7" stroke-linecap="round" opacity=".35"/>`;
    const lines = z.label.split('<br>');
    const ty = z.y + z.h / 2 - (lines.length - 1) * 17 + 10;
    const badge = z.n && current && z.n <= current
      ? `<circle cx="${z.x + 2}" cy="${z.y + 2}" r="${on ? 22 : 17}" fill="${on ? '#2B2320' : '#FFFFFF'}" stroke="#2B2320" stroke-width="3"/>
         <text x="${z.x + 2}" y="${z.y + 2 + (on ? 9 : 7)}" text-anchor="middle" font-family="DotGothic16" font-size="${on ? 26 : 20}" fill="${on ? '#FFFFFF' : '#2B2320'}">${z.n}</text>` : '';
    return `<rect x="${z.x}" y="${z.y}" width="${z.w}" height="${z.h}" rx="10" fill="${fill}" stroke="#2B2320" stroke-width="${on ? 5 : 3}" ${z.dashed ? 'stroke-dasharray="12 9"' : ''}/>
      ${deco}
      ${lines.map((l, i) => `<text x="${z.x + z.w / 2}" y="${ty + i * 34}" text-anchor="middle" font-family="BIZ UDPGothic" font-weight="700" font-size="27" fill="#2B2320">${l}</text>`).join('')}
      ${badge}`;
  };
  return `<svg viewBox="0 0 800 610" width="${width}" fill="none" aria-hidden="true">
    <rect x="20" y="20" width="760" height="570" rx="18" fill="#FFFFFF" stroke="#2B2320" stroke-width="5"/>
    ${zones.map(zone).join('')}
  </svg>`;
}

// ---- Practice card ----
function recTimer(timer) {
  const [left, total] = timer || [0, 1];
  return `<div style="text-align:right">
    <div style="font-size:26px;font-weight:700">録音時間</div>
    <div class="dot" style="font-size:72px;line-height:1.1">00:${pad(left)}</div>
    <div style="width:220px;height:14px;border:3px solid var(--ink);border-radius:8px;margin-left:auto;overflow:hidden">
      <div style="width:${(100 * left) / total}%;height:100%;background:var(--hl)"></div></div>
  </div>`;
}

function promptRow(phase) {
  const [icon, word, hint] = phase === 'listen'
    ? ['ear', 'Listen', '音声を聞き取ってみよう'] : ['mic', 'Repeat', '声に出して繰り返そう'];
  return `<div style="display:flex;align-items:center;gap:34px">
    <div style="width:120px;height:120px;flex:none">${ICONS[icon]}</div>
    <div><div lang="en" style="font-size:96px;font-weight:700;line-height:1.1">${word}</div>
    <div class="yomogi" style="font-size:44px;color:var(--soft)">${hint}</div></div>
  </div>`;
}

function practiceCard(s, st) {
  const phase = st.phase || 'trans';
  let body;
  if (phase === 'ready') body = `<div class="dot" style="font-size:72px;color:var(--sub)">? ? ?</div>`;
  else if (phase === 'listen' || phase === 'repeat') body = promptRow(phase)
    + (phase === 'repeat' ? `<div style="position:absolute;right:56px;bottom:48px">${recTimer(st.timer)}</div>` : '');
  else body = `<div lang="en" style="font-size:${s.text.length > 90 ? 42 : 50}px;font-weight:700;line-height:1.4">${s.text}</div>
    ${phase === 'trans' ? `<div style="font-size:${s.ja.length > 50 ? 30 : 34}px;color:var(--soft);line-height:1.5;margin-top:20px;line-break:strict;text-wrap:pretty">${s.ja}</div>` : ''}`;
  const active = phase === 'listen' || phase === 'repeat';
  return `<div class="card" style="flex:none;position:relative;width:820px;height:660px;padding:48px 56px;display:flex;flex-direction:column;justify-content:center;${active ? 'background:#FFFBEA;' : ''}">
    <div style="display:flex;align-items:baseline;gap:14px;margin-bottom:30px">
      <span class="shippori" style="font-size:44px">文</span><span class="dot" style="font-size:64px;line-height:1">${s.n}</span>
      <span class="dot" style="font-size:36px;color:var(--sub)">/ 7</span>
      <span style="font-size:30px;font-weight:700;color:var(--soft);margin-left:auto">${s.zoneLabel}</span>
    </div>
    ${body}
  </div>`;
}

// ---- Layouts ----
// Frame phrases are marked **like this** in scene text.
const marked = (s) => s.replace(/\*\*(.+?)\*\*/g, '<span class="frame">$1</span>');

function loopBadge(s) {
  return `<div class="dot" style="font-size:34px;color:var(--sub)">${s.loop}周目 / ${s.loops}</div>`;
}

function layout(s, st) {
  switch (s.layout) {
    case 'chips':
      return `<div class="content" style="display:flex;flex-direction:column;justify-content:center">
        <div class="shippori" style="font-size:84px"><span class="hl">${s.head}</span></div>
        <div style="display:flex;flex-direction:column;gap:40px;margin-top:70px">
          ${s.items.map((it, i) => `<div class="card" style="${vis(i < st.shown)}align-self:flex-start;display:flex;align-items:center;gap:32px;padding:30px 64px 30px 44px;border-radius:999px">
            <div style="width:100px;height:100px;flex:none">${ICONS[it.icon]}</div>
            <div style="font-size:66px;font-weight:700;white-space:nowrap">${it.text}</div>
          </div>`).join('')}
        </div>
      </div>`;
    case 'scenario':
      return `<div class="content" style="display:flex;align-items:center;gap:70px">
        <div style="flex:none">${floorPlan(0, 700)}</div>
        <div style="flex:1">
          <div class="tag">${s.tag}</div>
          <div class="shippori" style="font-size:50px;color:var(--sub);margin-top:40px">${s.kicker}</div>
          <div class="shippori" style="font-size:66px;line-height:1.3;margin-top:10px;white-space:nowrap">${s.title}</div>
          <div class="yomogi" style="font-size:46px;color:var(--soft);margin-top:34px">${s.sub}</div>
          <div style="font-size:30px;color:var(--sub);margin-top:46px">${s.note}</div>
        </div>
      </div>`;
    case 'practice':
      return `<div class="content" style="display:flex;align-items:center;gap:56px">
        <div style="flex:none">${floorPlan(s.n, 660)}</div>
        ${practiceCard(s, st)}
      </div>`;
    case 'shadowTitle':
      return `<div class="content" style="display:flex;align-items:center;justify-content:space-between">
        <div>
          <div class="shippori" style="font-size:54px;color:var(--sub)">${s.kicker}</div>
          <div class="shippori" style="font-size:128px;line-height:1.2;margin-top:16px;white-space:nowrap"><span class="hl">${s.title}</span></div>
          <div class="yomogi" style="font-size:58px;color:var(--soft);margin-top:40px">${s.sub}</div>
        </div>
        <div style="flex:none;margin-right:40px">${LOGO(260)}</div>
      </div>`;
    case 'category':
      return `<div class="content" style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:40px">
        ${loopBadge(s)}
        <div class="tag" style="font-size:88px;padding:16px 64px">${s.cat}</div>
        <div class="dot" style="font-size:38px;color:var(--sub)">${s.catNo} / ${s.cats}</div>
      </div>`;
    case 'expr':
      return `<div class="content" style="display:flex;flex-direction:column">
        <div style="display:flex;align-items:center;gap:28px">
          <div class="tag" style="font-size:38px;padding:6px 26px">${s.cat}</div>
          <div class="dot" style="font-size:38px">No.${pad(s.n)}<span style="color:var(--sub)"> / ${s.total}</span></div>
          <div style="margin-left:auto">${loopBadge(s)}</div>
        </div>
        <div style="flex:1;display:flex;flex-direction:column;justify-content:center;padding:0 20px 40px">
          <div lang="en" style="font-size:${s.text.length > 90 ? 64 : 72}px;line-height:1.45;font-weight:400">${marked(s.text)}</div>
          ${s.ja ? `<div style="font-size:42px;color:var(--soft);line-height:1.55;margin-top:44px;line-break:strict;text-wrap:pretty">${s.ja}</div>` : ''}
        </div>
        <div style="position:absolute;right:20px;bottom:0;display:flex;align-items:center;gap:18px;${vis(st.phase === 'shadow')}">
          <div style="width:64px;height:64px">${ICONS.mic}</div>
          <div class="yomogi" style="font-size:46px;color:var(--soft)">声に出してくり返そう</div>
        </div>
      </div>`;
    case 'outro':
      return `<div class="content" style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:46px">
        <div style="display:flex;align-items:center;gap:36px">${LOGO(150)}<span class="shippori" style="font-size:132px">英語力ノート</span></div>
        <div class="yomogi" style="font-size:52px;color:var(--soft)">${s.sub}</div>
        <div style="display:flex;align-items:center;gap:40px;margin-top:10px">
          <div style="padding:26px 70px;border-radius:999px;font-size:52px;font-weight:700;border:4px solid var(--ink);
            ${st.pressed ? 'background:#FFFFFF;color:var(--soft)' : 'background:var(--ink);color:#FFFFFF;box-shadow:0 10px 0 rgba(43,35,32,.18)'}">
            ${st.pressed ? '登録済み ✓' : 'チャンネル登録'}</div>
          ${s.next ? `<div class="tag" style="font-size:40px">次回：${s.next}</div>` : ''}
        </div>
      </div>`;
    default:
      throw new Error(`unknown layout ${s.layout}`);
  }
}

function page(s, st, total) {
  return `<!doctype html><html lang="ja"><head><meta charset="utf-8"><link href="${FONTS}" rel="stylesheet"><style>${CSS}</style></head>
  <body><div class="page">
    <div class="foot">${LOGO(44, 22)}<span>英語力ノート</span></div>
    ${s.pageno === false ? '' : `<div class="pageno">${pad(s.id)} / ${pad(total)}</div>`}
    ${layout(s, st)}
  </div></body></html>`;
}

function subPage(text) {
  return `<!doctype html><html lang="ja"><head><meta charset="utf-8"><link href="${FONTS}" rel="stylesheet"><style>${CSS}
  body{background:transparent}</style></head><body><div class="sub">${text}</div></body></html>`;
}

async function shoot(p, html, file, transparent = false) {
  await p.setContent(html, { waitUntil: 'networkidle' });
  await p.evaluate(() => document.fonts.ready);
  // Make sure every web font the page uses for text is loaded for that text before the shot; warn when
  // no face of the family matches at all (the browser would draw fallback glyphs).
  const missing = await p.evaluate(async () => {
    const bad = new Set();
    for (const el of document.querySelectorAll('body *')) {
      const text = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
      if (!text) continue;
      const cs = getComputedStyle(el);
      const f = cs.fontFamily.split(',')[0].replace(/["']/g, '').trim();
      if (!['BIZ UDPGothic', 'Shippori Antique B1', 'DotGothic16', 'Yomogi'].includes(f)) continue;
      const faces = await document.fonts.load(`${cs.fontWeight} 32px "${f}"`, text);
      if (!faces.length) bad.add(`${f} ${cs.fontWeight} «${text.slice(0, 12)}»`);
    }
    return [...bad];
  });
  for (const f of missing) console.warn(`  font not loaded: ${f} (${path.basename(file)})`);
  await p.screenshot({ path: file, omitBackground: transparent });
}

async function main() {
  const args = process.argv.slice(2).filter((a) => a !== '--batch');
  const ids = args.map(Number);
  fs.mkdirSync(out('png'), { recursive: true });
  fs.mkdirSync(out('subs'), { recursive: true });
  const browser = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY } : undefined });
  const p = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  for (const s of scenes) {
    if (ids.length && !ids.includes(s.id)) continue;
    const meta = JSON.parse(fs.readFileSync(out('audio', `scene_${pad(s.id)}.json`), 'utf8'));
    const tag = `scene_${pad(s.id)}`;
    for (const f of fs.readdirSync(out('png'))) if (f.startsWith(tag + '_')) fs.unlinkSync(out('png', f));
    for (const f of fs.readdirSync(out('subs'))) if (f.startsWith(tag + '_')) fs.unlinkSync(out('subs', f));
    const states = s.states || [{}];
    for (const m of meta.states) {
      const st = { ...states[m.state], ...(m.timer ? { timer: m.timer } : {}) };
      await shoot(p, page(s, st, scenes.length), out('png', `${tag}_${m.img}.png`));
    }
    for (const [i, c] of meta.cues.entries()) await shoot(p, subPage(c.text), out('subs', `${tag}_c${pad(i)}.png`), true);
    console.log(`${tag}: ${meta.states.length} states, ${meta.cues.length} subs`);
  }
  await browser.close();
}

main().catch((e) => { console.error(e); process.exit(1); });
