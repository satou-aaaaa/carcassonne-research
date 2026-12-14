// カルカソンヌ模試の結果発表ページのリンクのカード（og:image・twitter:card）の画像 docs/exam/<id>-results.png（1200×630）を作る。
//
//   node scripts/make_exam_result_card.mjs exam1
//
// 中身は data/exam/<id>_results.json（scripts/exam.py score の結果）の受験者数・平均点・満点の人数・ランクの人数と、
// data/exam/<id>.json の問題ごとの正解率の低い3問。名前は入れない。
// 画像は手で作り直すもの（build_pages.py では作らない: 描画の環境で画素が変わり「docs が最新でない」にならないように）。
// できた画像があれば、scripts/exam.py が結果のページの og:image をこの画像にする。

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const id = process.argv[2] || "exam1";
const exam = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "exam", `${id}.json`), "utf8"));
const res = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "exam", `${id}_results.json`), "utf8"));
const out = path.join(ROOT, "docs", "exam", `${id}-results.png`);

function loadPlaywright() {
  const require = createRequire(import.meta.url);
  const tries = ["playwright"];
  try {
    tries.push(path.join(require("child_process").execSync("npm root -g", { encoding: "utf8" }).trim(), "playwright"));
  } catch {}
  for (const t of tries) {
    try {
      return require(t);
    } catch {}
  }
  console.error("playwright が見つかりません（npm i -g playwright）");
  process.exit(2);
}

// 正解率（scripts/exam.py の page_data と同じ: 一番の手との差が1点未満の手を選んだ人の割合）
function correctRate(p) {
  const best = Math.max(...p.moves.map((m) => m.diff));
  const key = (mv) => mv.map((v) => (v === null ? "n" : String(v))).join(",");
  const ok = new Set(p.moves.filter((m) => Math.round((best - m.diff) * 10) / 10 < 1).map((m) => key(m.move)));
  const share = res.share[p.id] || {};
  const n = Math.max(1, res.answered[p.id] || 0);
  const hit = Object.entries(share).reduce((s, [k, c]) => s + (ok.has(k) ? c : 0), 0);
  return Math.round((100 * hit) / n);
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const perfect = res.ranking.filter((e) => e.points === 100).length;
const grades = Object.entries(res.grades);
const maxG = Math.max(1, ...grades.map(([, n]) => n));
const hard = exam.puzzles
  .map((p, i) => ({ i, title: p.title, rate: correctRate(p) }))
  .sort((a, b) => a.rate - b.rate || a.i - b.i)
  .slice(0, 3);

const html = `<!doctype html><html lang="ja"><head><meta charset="utf-8"><style>
* { box-sizing: border-box; margin: 0; }
body { width: 1200px; height: 630px; font-family: "Noto Sans CJK JP", "Hiragino Sans", "WenQuanYi Zen Hei", sans-serif; background: #f4efe4; color: #1d2820; }
.card { position: absolute; inset: 0; padding: 36px 56px 40px; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: auto 1fr auto; gap: 18px 48px; }
.head { grid-column: 1 / 3; display: flex; align-items: baseline; gap: 24px; border-bottom: 6px solid #d99a1e; padding-bottom: 14px; }
.head h1 { font-size: 50px; font-weight: 900; letter-spacing: .02em; }
.head .tag { font-size: 30px; font-weight: 900; background: #d99a1e; color: #1d2820; padding: 4px 18px; border-radius: 10px; }
.stats { display: grid; gap: 4px; align-content: start; }
.stat { display: flex; align-items: baseline; gap: 14px; font-size: 28px; font-weight: 700; }
.stat b { font-size: 56px; font-weight: 900; font-variant-numeric: tabular-nums; }
.hard { font-size: 22px; line-height: 1.5; margin-top: 8px; }
.hard div { font-weight: 700; }
.grades { display: grid; gap: 14px; align-content: start; }
.grades h2 { font-size: 28px; }
.g { display: grid; grid-template-columns: 52px 1fr 92px; align-items: center; gap: 14px; font-size: 34px; font-weight: 900; }
.g .bar { height: 40px; background: #e3dccb; border-radius: 8px; overflow: hidden; }
.g .bar i { display: block; height: 100%; background: #2f6b4f; }
.g .n { text-align: end; font-variant-numeric: tabular-nums; }
.foot { grid-column: 1 / 3; display: flex; justify-content: space-between; font-size: 24px; color: #4b5a50; font-weight: 700; }
</style></head><body><div class="card">
<div class="head"><h1>${esc(exam.title)}</h1><span class="tag">結果発表</span></div>
<div class="stats">
  <div class="stat">受験者 <b>${res.count}</b>人</div>
  <div class="stat">平均 <b>${Number(res.mean).toFixed(1)}</b>点</div>
  <div class="stat">満点 <b>${perfect}</b>人</div>
  <div class="hard">正解率が低かった問題<div>${hard.map((h) => `問題${h.i + 1}「${esc(h.title)}」${h.rate}%`).join("<br>")}</div></div>
</div>
<div class="grades"><h2>ランクの人数</h2>
${grades.map(([g, n]) => `<div class="g"><span>${g}</span><span class="bar"><i style="width:${(100 * n) / maxG}%"></i></span><span class="n">${n}人</span></div>`).join("")}
</div>
<div class="foot"><span>全国順位と10問の答え・解説はサイトで</span><span>カルカソンヌ入門</span></div>
</div></body></html>`;

const { chromium } = loadPlaywright();
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
await page.setContent(html);
await page.screenshot({ path: out });
await browser.close();
console.log(`書き出しました: ${path.relative(ROOT, out)}`);
