// 対戦ページの採点の揺れを測る（docs/PLAY_DEEP.md「採点の揺れ」、web/play_local.js の NOISE の元）。
// 同じ局面をおすすめの手と同じ探索で乱数だけ変えて runs 回採点し、どの回にも出た手について、損（その回の一番の手との差）の
// 標準偏差を、その手を読んだ回数（visits）ごとにまとめる。一番の手が入れ替わった局面の数も出す。
//   node scripts/grade_noise.mjs '{"ai":"js","positions":70,"runs":4}'      # 小江戸くん（1局面 約2秒）
//   node scripts/grade_noise.mjs '{"ai":"deep","positions":36,"runs":3}'    # シャラクソンヌ（onnxruntime-node が要る。1局面 約1分）
// 局面は、山札 100+k を貪欲な手で 4〜59 手進めたもの。結果は標準出力に JSON で1行ずつ（visits の区間ごと）
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const args = { ai: "js", positions: 20, runs: 3, ...JSON.parse(process.argv[2] || "{}") };
const api = require("../web/carcassonne_engine.js");
const data = require("../docs/play_data.js");
const eng = new api.Engine(data.tables);

let analyze;
if (args.ai === "deep") {
  const ort = require("onnxruntime-node");
  const { loadCcarcassonne } = await import("../web/deep/ccarcassonne.mjs");
  const { DeepPlayer } = await import("../web/deep/deep_player.mjs");
  const model = require("../docs/deep/model.json");
  const session = await ort.InferenceSession.create(fileURLToPath(new URL("../docs/deep/model.onnx", import.meta.url)), { executionProviders: ["cpu"], graphOptimizationLevel: "all" });
  const infer = async (b) => {
    const out = await session.run({
      tokens: new ort.Tensor("float32", b.tokens, [b.n, b.t, 88]), coords: new ort.Tensor("int32", b.coords, [b.n, b.t, 2]),
      n_tokens: new ort.Tensor("int32", b.nTokens, [b.n]), globals: new ort.Tensor("float32", b.globals, [b.n, 60]),
    });
    return { policy: out.policy.data, value: out.value.data };
  };
  const deep = new DeepPlayer({ cc: await loadCcarcassonne(), api, engine: new api.Engine(data.tables), search: model.search, infer });
  // 対戦ページの採点と同じ回数（build_play_page.py の analyzeSims）。時間では打ち切らない（遅い機械でも同じ回数読む）
  analyze = (deck, history, seed) => deep.analyze({ deck, history, seed }, { maxSims: data.levels.deep.deep.analyzeSims, maxMs: 1e9 });
} else {
  const { analyzeMoves } = require("../web/play_local.js");
  analyze = async (deck, history, seed) => {
    const S = eng.newGame(deck);
    for (const m of history) eng.applyMove(S, m[0], m[1], m[2]);
    return analyzeMoves(eng, data, S, seed);
  };
}

const rows = [];  // [平均 visits, 損の標準偏差]
let flipped = 0, n = 0;
const sd = (xs) => { const m = xs.reduce((a, b) => a + b, 0) / xs.length; return Math.sqrt(xs.reduce((a, x) => a + (x - m) ** 2, 0) / (xs.length - 1)); };
for (let p = 0; p < args.positions; p++) {
  const deck = eng.shuffledDeck(100 + p), S = eng.newGame(deck), history = [];
  eng.rng.seed(p);
  for (let k = 0; k < 4 + (p * 7) % 56 && !S.sc[api.SC_OVER]; k++) { const m = eng.greedy(S); history.push(m); eng.applyMove(S, m[0], m[1], m[2]); }
  if (S.sc[api.SC_OVER] || eng.legalMoves(S).length < 2) continue;
  const runs = [];
  for (let r = 0; r < args.runs; r++) runs.push(new Map((await analyze(deck, history, 1000 * p + r)).map((o, i) => [`${o.cell},${o.g},${o.piece}`, { ...o, first: i === 0 }])));
  const bests = runs.map(m => [...m.values()].find(o => o.first));
  n++;
  if (new Set(bests.map(b => `${b.cell},${b.g},${b.piece}`)).size > 1) flipped++;
  for (const k of runs[0].keys()) {
    if (!runs.every(m => m.has(k))) continue;
    rows.push([runs.reduce((a, m) => a + m.get(k).visits, 0) / runs.length, sd(runs.map((m, i) => bests[i].diff - m.get(k).diff))]);
  }
}
console.log(JSON.stringify({ ai: args.ai, positions: n, runs: args.runs, best_changed: flipped }));
const bins = [1, 4, 16, 64, 256, 1024, 4096, Infinity];
for (let i = 0; i + 1 < bins.length; i++) {
  const xs = rows.filter(([v]) => v >= bins[i] && v < bins[i + 1]);
  if (!xs.length) continue;
  const rms = Math.sqrt(xs.reduce((a, [, s]) => a + s * s, 0) / xs.length);
  console.log(JSON.stringify({ visits: [bins[i], bins[i + 1]], moves: xs.length, mean_visits: Math.round(xs.reduce((a, [v]) => a + v, 0) / xs.length), loss_sd: +rms.toFixed(2) }));
}
