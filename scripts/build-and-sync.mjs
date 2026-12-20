// scripts/build-and-sync.mjs  (run from the workflow root that contains studio/ and portfolio/)
// Reads studio/site-data/insights, then in the portfolio repo writes:
//   insights/<key>/index.html    standalone page = the exact URL used in LinkedIn posts
//   site-data/insights/*.json    feed the homepage "Frontline Voice" section reads
//   sitemap.xml
import fs from 'node:fs';
import path from 'node:path';

const SITE = 'https://deepakkondappa.codes';
const MARKER = '<!-- generated:content-studio -->';
const SRC = path.resolve('studio/site-data/insights');
const PORTFOLIO = path.resolve('portfolio');
const OUT_DATA = path.join(PORTFOLIO, 'site-data/insights');
const OUT_PAGES = path.join(PORTFOLIO, 'insights');
const KEY_RE = /^[a-z0-9][a-z0-9-]*$/;

const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

if (!fs.existsSync(path.join(SRC, 'index.json'))) {
  console.error('::error::studio/site-data/insights/index.json not found. Did the feed build step run?');
  process.exit(1);
}
const index = readJson(path.join(SRC, 'index.json'));
if (!Array.isArray(index)) { console.error('::error::index.json must be a list'); process.exit(1); }

// ---- load + validate every article -------------------------------------------------
const articles = [];
for (const entry of index) {
  const key = String(entry.slug || '');
  const file = path.join(SRC, `${key}.json`);
  if (!KEY_RE.test(key)) { console.error(`::error::Bad slug "${key}"`); process.exit(1); }
  if (!fs.existsSync(file)) { console.error(`::error::Missing article file ${key}.json`); process.exit(1); }
  const a = { ...entry, ...readJson(file) };
  if (!a.title || !a.summary || !Array.isArray(a.sections) || !a.sections.length) {
    console.error(`::error::${key} is incomplete (needs title, summary, sections). Not publishing anything.`);
    process.exit(1);
  }
  articles.push(a);
}
articles.sort((a, b) => String(a.date || '').localeCompare(String(b.date || '')));   // oldest -> newest

// ---- body rendering ------------------------------------------------------------------
function renderSection(text) {
  const s = String(text).trim();
  const m = s.match(/^([A-Z][A-Za-z0-9 &./\-]{1,40}):\s+([\s\S]+)$/);
  const rest = m ? m[2] : s;
  const items = /^1\.\s/.test(rest)
    ? rest.split(/\s+(?=\d+\.\s)/).map((x) => x.replace(/^\d+\.\s*/, '').trim()).filter(Boolean)
    : null;
  const head = m ? `<h2>${esc(m[1])}</h2>` : '';
  const body = items
    ? `<ol>${items.map((li) => `<li>${esc(li)}</li>`).join('')}</ol>`
    : `<p>${esc(rest).replace(/\n/g, '<br>')}</p>`;
  return `${head}\n${body}`;
}

function pageHtml(a, prev, next) {
  const url = `${SITE}${a.route}`;
  const title = a.title;
  const ld = JSON.stringify({
    '@context': 'https://schema.org', '@type': 'Article', headline: title, description: a.summary,
    datePublished: a.date || undefined, mainEntityOfPage: url,
    author: { '@type': 'Person', name: 'Deepak Kondappa', url: SITE },
    image: `${SITE}/og-image.png`
  }).replace(/</g, '\\u003c');
  return `<!DOCTYPE html>
${MARKER}
<html lang="en" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="color-scheme" content="dark light">
<title>${esc(title)} | Deepak Kondappa</title>
<meta name="description" content="${esc(a.summary)}">
<link rel="canonical" href="${url}">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(a.summary)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Deepak Kondappa">
<meta property="og:url" content="${url}">
<meta property="og:image" content="${SITE}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${esc(title)}">
<meta name="twitter:description" content="${esc(a.summary)}">
<meta name="twitter:image" content="${SITE}/og-image.png">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='16' fill='%230d1017'/%3E%3Crect x='2' y='2' width='60' height='60' rx='14' fill='none' stroke='%23e5a93c' stroke-opacity='0.6' stroke-width='2'/%3E%3Ctext x='31' y='41' text-anchor='middle' font-family='system-ui,-apple-system,sans-serif' font-weight='900' font-size='25' fill='%23ffffff'%3ED%3Ctspan fill='%23e5a93c'%3EK%3C/tspan%3E%3C/text%3E%3C/svg%3E">
<script type="application/ld+json">${ld}</script>
<script>
(function () {
  try {
    var saved = localStorage.getItem('dk_theme');
    var light = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
    document.documentElement.setAttribute('data-theme', saved || (light ? 'light' : 'dark'));
  } catch (e) {}
})();
</script>
<style>
:root, [data-theme="dark"] { --bg-page:#07080b; --bg-elevated:#0d1017; --bg-card:#11141c; --bg-nav:rgba(7,8,11,.88); --border-subtle:rgba(255,255,255,.09); --text-title:#fff; --text-body:#d5d9e2; --text-muted:#949ba9; --accent:#e5a93c; --accent-contrast:#07080b; --sage-text:#9db6a5; --sage-dim:rgba(124,144,130,.16); --font-sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Inter,sans-serif; --font-mono:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace; }
[data-theme="light"] { --bg-page:#f5f6f8; --bg-elevated:#fff; --bg-card:#fff; --bg-nav:rgba(245,246,248,.9); --border-subtle:rgba(15,23,42,.1); --text-title:#0f172a; --text-body:#334155; --text-muted:#5b6678; --accent:#b87a14; --accent-contrast:#fff; --sage-text:#3d5445; --sage-dim:rgba(75,99,83,.12); }
* { box-sizing:border-box; margin:0; padding:0; }
body { font-family:var(--font-sans); background:var(--bg-page); color:var(--text-body); line-height:1.75; }
#progress { position:fixed; top:0; left:0; height:3px; width:0; background:var(--accent); z-index:200; }
header { position:sticky; top:0; z-index:100; background:var(--bg-nav); backdrop-filter:blur(14px); border-bottom:1px solid var(--border-subtle); padding-top:env(safe-area-inset-top,0px); }
.nav-inner { max-width:820px; margin:0 auto; padding:14px 20px; display:flex; justify-content:space-between; align-items:center; }
.brand { display:inline-flex; align-items:center; gap:10px; text-decoration:none; color:var(--text-title); font-weight:800; font-size:.88rem; }
.monogram { width:36px; height:36px; border-radius:10px; background:var(--bg-elevated); border:1px solid rgba(229,169,60,.48); display:inline-flex; align-items:center; justify-content:center; font-weight:900; }
.monogram span { color:var(--accent); }
.icon-btn { background:var(--bg-card); border:1px solid var(--border-subtle); color:var(--text-title); min-height:40px; padding:0 12px; border-radius:10px; cursor:pointer; font-weight:700; }
main { max-width:760px; margin:0 auto; padding:clamp(36px,6vw,64px) 20px 80px; }
.meta-row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:16px; font-family:var(--font-mono); font-size:.74rem; }
.pill { background:var(--sage-dim); color:var(--sage-text); padding:4px 10px; border-radius:6px; font-weight:700; text-transform:uppercase; }
h1 { font-size:clamp(1.8rem,4vw,2.65rem); font-weight:900; color:var(--text-title); line-height:1.18; letter-spacing:-.8px; margin-bottom:16px; }
.lead { font-size:1.12rem; color:var(--text-muted); margin-bottom:32px; padding-bottom:24px; border-bottom:1px solid var(--border-subtle); }
article h2 { font-size:1.32rem; font-weight:800; color:var(--text-title); margin:32px 0 12px; }
article p { margin-bottom:18px; font-size:1.02rem; }
article ol { margin:0 0 18px 1.3em; display:flex; flex-direction:column; gap:8px; }
.cta { margin-top:44px; padding:22px; background:var(--bg-card); border:1px solid var(--border-subtle); border-radius:14px; }
.cta h3 { color:var(--text-title); font-size:1.1rem; margin-bottom:6px; }
.cta p { color:var(--text-muted); margin-bottom:14px; font-size:.95rem; }
.cta .row, .post-nav { display:flex; flex-wrap:wrap; gap:10px; }
.post-nav { margin-top:32px; padding-top:24px; border-top:1px solid var(--border-subtle); justify-content:space-between; }
.btn { display:inline-flex; align-items:center; min-height:44px; padding:10px 18px; border-radius:999px; border:1px solid var(--accent); color:var(--accent); text-decoration:none; font-size:.8rem; font-weight:700; text-transform:uppercase; }
.btn:hover, .btn.solid { background:var(--accent); color:var(--accent-contrast); }
</style>
</head>
<body>
<div id="progress"></div>
<header><div class="nav-inner">
  <a href="/" class="brand"><span class="monogram">D<span>K</span></span> ← Back to Portfolio</a>
  <button type="button" class="icon-btn" id="themeBtn" aria-label="Toggle Theme">☀</button>
</div></header>
<main>
  <div class="meta-row"><span class="pill">${esc(a.tag || 'The Frontline Voice')}</span><span style="color:var(--text-muted)">${esc(a.date || '')} • The Frontline Voice</span></div>
  <h1>${esc(title)}</h1>
  <p class="lead">${esc(a.summary)}</p>
  <article>${a.sections.map(renderSection).join('\n')}</article>
  <section class="cta" aria-label="Next steps">
    <h3>Working on something similar?</h3>
    <p>I build and govern enterprise AEM content supply chains. If this note matches a problem on your side, let's talk.</p>
    <div class="row"><a class="btn solid" href="/#contact">Start a conversation</a><a class="btn" href="/#insights">More field notes</a></div>
  </section>
  <nav class="post-nav" aria-label="Article navigation">
    <a href="${prev}" class="btn">← Previous</a>
    <a href="${next}" class="btn">Next →</a>
  </nav>
</main>
<script>
var btn = document.getElementById('themeBtn');
function setTheme(t) { document.documentElement.setAttribute('data-theme', t); btn.textContent = t === 'light' ? '☾' : '☀'; try { localStorage.setItem('dk_theme', t); } catch (e) {} }
setTheme(document.documentElement.getAttribute('data-theme') || 'dark');
btn.addEventListener('click', function () { setTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light'); });
window.addEventListener('scroll', function () { var h = document.documentElement.scrollHeight - window.innerHeight; document.getElementById('progress').style.width = h > 0 ? (window.scrollY / h * 100) + '%' : '0%'; }, { passive: true });
</script>
</body>
</html>
`;
}

// ---- write pages + data into the portfolio repo ----------------------------------------
fs.mkdirSync(OUT_DATA, { recursive: true });
fs.mkdirSync(OUT_PAGES, { recursive: true });

const manifest = [];
articles.forEach((a, i) => {
  const prev = i === 0 ? '/#insights' : articles[i - 1].route;
  const next = i === articles.length - 1 ? '/#insights' : articles[i + 1].route;
  const dir = path.join(OUT_PAGES, a.slug);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'index.html'), pageHtml(a, prev, next), 'utf8');
  fs.writeFileSync(path.join(OUT_DATA, `${a.slug}.json`), JSON.stringify(a, null, 2) + '\n', 'utf8');
  const { sections, source_hook, ...entry } = a;
  manifest.push(entry);
});
manifest.reverse();   // newest first in the feed

// remove pages/data for posts that are no longer published (only files this script generated)
const keep = new Set(articles.map((a) => a.slug));
for (const name of fs.readdirSync(OUT_PAGES)) {
  const idx = path.join(OUT_PAGES, name, 'index.html');
  if (!keep.has(name) && fs.existsSync(idx) && fs.readFileSync(idx, 'utf8').includes(MARKER)) {
    fs.rmSync(path.join(OUT_PAGES, name), { recursive: true, force: true });
    console.log(`Removed unpublished page insights/${name}`);
  }
}
for (const f of fs.readdirSync(OUT_DATA)) {
  if (f.endsWith('.json') && f !== 'index.json' && !keep.has(f.replace(/\.json$/, ''))) {
    fs.rmSync(path.join(OUT_DATA, f));
  }
}
fs.writeFileSync(path.join(OUT_DATA, 'index.json'), JSON.stringify(manifest, null, 2) + '\n', 'utf8');

const urls = [`${SITE}/`, ...articles.map((a) => `${SITE}${a.route}`)];
fs.writeFileSync(path.join(PORTFOLIO, 'sitemap.xml'),
  `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.map((u) => `  <url><loc>${u}</loc></url>`).join('\n')}\n</urlset>\n`, 'utf8');

console.log(`Synced ${articles.length} article page(s) + feed to the portfolio repo.`);
