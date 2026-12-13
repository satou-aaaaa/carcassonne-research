// 対戦ページの網のAI（シャラクソンヌ・シャラクソンヌLite）が動かせないときの切り替えを、node で確かめる（tests/test_play_fallback.py から呼ぶ）。
//
//   node tests/play_fallback_harness.js '{"gpu": true, "workers": ["error", "error", "ok"], "steps": [{"api": "/api/new", "body": {...}}]}'
//
// 公開ページの play_local.js を、ブラウザに似せた入れ物（vm）の中で読み込む。網の Worker（deep/deep_worker.js）は偽物で、
// 作られた順に args.workers の振る舞いをする:
//   "ok"     頼まれた計算に、合法手（AIの手は最初の合法手、おすすめの手は合法手の先頭3つ）で答える
//   "error"  { id, error } を返す（網の読み込み・GPU の失敗）
//   "crash"  Worker の onerror（スクリプトを読めない）
//   "silent" 何も返さない（iOS で GPU が落ちたときの「音沙汰なし」）
// 盤の計算用の Worker（play_worker.js）は作れないことにする（画面側で計算する）。args.play_worker が "crash" なら作れて、頼むと落ちる。
// 時刻は入れ物の中だけ進められる（{"tick": ミリ秒} で Date.now を進め、setInterval の見張りを1回まわす）。
// args.storage / args.session は localStorage / sessionStorage の最初の中身。args.now は始めの時刻（ミリ秒）。
// args.other_tab_busy が "deep" などなら、同じ網を計算中の別のタブ（別の入れ物）を用意する。
// {"api": "/api/move", "first": true} は直前の画面の最初の置き場所に置く。
// 結果: 各手順の { level, events, player, over, error, unavailable }、偽 Worker の記録、最後の localStorage
"use strict";
const path = require("path");
const vm = require("vm");
const fs = require("fs");
const DOCS = path.join(__dirname, "..", "docs");
const C = require(path.join(DOCS, "carcassonne_engine.js"));
const DATA = require(path.join(DOCS, "play_data.js"));

const args = JSON.parse(process.argv[2]);
const SRC = fs.readFileSync(path.join(DOCS, "play_local.js"), "utf8");
const eng = new C.Engine(DATA.tables);
// 小江戸くん（JS の「強い」）は軽くして速く回す（替わったことを見るだけなので強さは要らない）
for (const k of ["strong", "standard"]) if (DATA.levels[k]) Object.assign(DATA.levels[k], { sims: 40, eg: 0 });

class Store {
  constructor(init) { this.m = new Map(Object.entries(init || {})); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
  removeItem(k) { this.m.delete(k); }
  dump() { return Object.fromEntries(this.m); }
}

function makeBox(opts) {
  let offset = 0;
  const base = opts.now || 1.8e12;
  const RealDate = Date;
  class FakeDate extends RealDate {
    static now() { return base + offset; }
  }
  const intervals = new Map();
  let nextInterval = 1;
  const log = [], workers = [], playWorkers = [];
  const behaviors = (opts.workers || []).slice();
  const box = {
    Carcassonne: C, PLAY_DATA: DATA, console, setTimeout, clearTimeout, queueMicrotask, setImmediate, URLSearchParams, URL, atob,
    WebAssembly, BroadcastChannel, Date: FakeDate,
    document: {},
    localStorage: opts.storage, sessionStorage: opts.session,
    navigator: opts.gpu ? { gpu: { requestAdapter: async () => ({}) }, userAgent: "node" } : { userAgent: "node" },
    setInterval: (fn) => { const id = nextInterval++; intervals.set(id, fn); return id; },
    clearInterval: (id) => { intervals.delete(id); },
  };
  box.self = box;
  box.Worker = class FakeWorker {
    constructor(url) {
      if (!String(url).includes("deep_worker.js")) {
        // 盤の計算用の Worker: 既定は作れない。args.play_worker が "crash" なら作れるが、頼むと読み込みに失敗する（onerror）
        if (opts.playWorker !== "crash") throw new Error("no worker for " + url);
        this.play = true;
        playWorkers.push(this);
        return;
      }
      this.n = workers.length;
      this.how = behaviors.length ? behaviors.shift() : "ok";
      this.terminated = false;
      workers.push(this);
    }
    postMessage(msg) {
      if (this.play) return setImmediate(() => this.onerror && this.onerror({ message: "play_worker failed" }));
      log.push({ worker: this.n, how: this.how, mode: msg.mode, threads: msg.threads, kind: msg.kind, reread: msg.reread });
      const reply = (data) => setImmediate(() => { if (!this.terminated && this.onmessage) this.onmessage({ data }); });
      if (this.how === "error") return reply({ id: msg.id, error: "gpu lost" });
      if (this.how === "crash") return setImmediate(() => { if (!this.terminated && this.onerror) this.onerror({ message: "script failed" }); });
      if (this.how === "silent") return;
      const S = eng.newGame(msg.deck);
      for (const m of msg.history) eng.applyMove(S, m[0], m[1], m[2]);
      const legal = eng.legalMoves(S);
      if (msg.kind === "move") return reply({ id: msg.id, result: { move: legal[0], opts: null }, rate: 100 });
      const opts = legal.slice(0, 3).map((m, i) => ({ cell: m[0], g: m[1], piece: m[2], diff: -i, visits: 10 }));
      return reply({ id: msg.id, result: opts, rate: 100 });
    }
    terminate() { this.terminated = true; }
  };
  vm.runInNewContext(SRC, box);
  const tick = (ms) => { offset += ms; for (const fn of Array.from(intervals.values())) fn(); };
  return { box, log, workers, playWorkers, tick };
}

(async () => {
  const storage = new Store(args.storage), session = new Store(args.session);
  // 別のタブ: 同じ localStorage を共有し、同じ網で計算中（答えない Worker で AI の手を考えている）
  if (args.other_tab_busy) {
    const other = makeBox({ gpu: true, storage, session: new Store(), workers: ["silent", "silent", "silent"], now: args.now });
    const level = args.other_tab_busy;
    other.box.LOCAL_API("/api/new", { seed: 5, human_seat: 1, level, name: "", coach: false }).catch(() => {});
    await new Promise(r => setTimeout(r, 50));
  }
  const { box, log, workers, playWorkers, tick } = makeBox({ gpu: args.gpu, storage, session, workers: args.workers, now: args.now, playWorker: args.play_worker });
  const out = { steps: [] };
  const pending = [];
  const summarize = (v) => v && { level: v.level, events: v.events.map(e => e.text), player: v.player, over: v.over, human_seat: v.human_seat, hint: v.hint, last_coach: v.last_coach, n_board: v.board.length };
  let last = null;  // 最後の画面のデータ（{"api": "/api/move", "first": true} は、その最初の置き場所にミープルなしで置く）
  const call = async (st) => {
    try {
      let body = st.body || {};
      if (st.first) { const p = last.placements[0]; body = { x: p.x, y: p.y, variant: p.v, piece: null }; }
      const v = await box.LOCAL_API(st.api, body);
      if (v && v.placements) last = v;
      if (st.api === "/api/tiles") return { unavailable: v.unavailable, levels: Object.keys(v.levels) };
      return summarize(v);
    } catch (err) {
      return { error: String(err && err.message || err) };
    }
  };
  for (const st of args.steps) {
    if (st.visibility) { box.document.visibilityState = st.visibility; continue; }
    if (st.tick) { tick(st.tick); continue; }
    if (st.sleep) { await new Promise(r => setTimeout(r, st.sleep)); continue; }
    if (st.join) { out.steps.push(...(await Promise.all(pending.splice(0)))); continue; }
    if (st.bg) { pending.push(call(st)); continue; }
    out.steps.push(await call(st));
  }
  out.log = log;
  out.workers = workers.map(w => ({ how: w.how, terminated: w.terminated }));
  out.play_workers = playWorkers.length;
  out.storage = storage.dump();
  process.stdout.write(JSON.stringify(out));
  process.exit(0);
})().catch(err => { console.error(err); process.exit(1); });
