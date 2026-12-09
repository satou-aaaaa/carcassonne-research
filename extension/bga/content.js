// BGA（Board Game Arena）の「終わった対局のリプレイ」のページ（/gamereview）にだけ、
// 「AIで振り返る」ボタンを足す。押したときだけ、その対局の記録を BGA から1回読み、
// 名前を消した短い形にして、カルカソンヌ入門の対戦ページ（振り返り）を新しいタブで開く。
// 対局中のページ（/<番号>/carcassonne?table=…）では動かない（manifest.json の matches が /gamereview だけ）。
// 説明: docs/BGA_IMPORT.md
(function () {
  "use strict";
  const SITE = "https://satou-aaaaa.github.io/carcassonne-research/play.html";
  const LABEL = { ja: "AIで振り返る（カルカソンヌ入門）", en: "Review with AI (Carcassonne guide)" };
  const lang = (document.documentElement.lang || navigator.language || "en").slice(0, 2) === "ja" ? "ja" : "en";
  const table = new URLSearchParams(location.search).get("table");
  if (!/^[1-9]\d*$/.test(table || "")) return;
  // カルカソンヌ（基本）の対局のときだけ（ページの題・ゲームへのリンクで確かめる）
  const isCarc = () => /carcassonne/i.test(document.title) || !!document.querySelector("a[href*='game=carcassonne'], a[href*='/carcassonne']");

  async function getJson(path, headers) {
    const r = await fetch(path, { credentials: "same-origin", headers });
    if (!r.ok) throw new Error("BGA HTTP " + r.status);
    return r.json();
  }
  async function fetchLogs() {
    // BGA のページの要求の印（ページの中の設定に書かれている）。BGA の外へは送らない
    const token = [...document.querySelectorAll("script:not([src])")]
      .map(s => (s.textContent.match(/requestToken["']?\s*:\s*["']([^"']+)/) || [])[1]).find(Boolean);
    const headers = { "X-Requested-With": "XMLHttpRequest" };
    if (token) headers["X-Request-Token"] = token;
    const path = `/archive/archive/logs.html?table=${table}&translated=true`;
    let res = await getJson(path, headers);
    if (String(res.status) === "0" && /gamenotifs/i.test(String(res.error))) {
      await getJson(`/gamereview/gamereview/requestTableArchive.html?table=${table}`, headers);
      res = await getJson(path, headers);
    }
    if (String(res.status) === "0") throw new Error(String(res.error || "BGA error"));
    return res;
  }
  async function onClick(btn) {
    btn.disabled = true;
    try {
      const cm = self.BgaImport.compactOf(await fetchLogs());
      if (!Object.keys(cm.final).length) throw new Error(lang === "ja" ? "終局した対局だけ振り返れます" : "Only finished games can be reviewed");
      for (const p of cm.players) p.name = "";  // 名前は渡さない
      const bytes = new TextEncoder().encode(JSON.stringify(cm));
      let bin = "";
      for (const b of bytes) bin += String.fromCharCode(b);
      const hash = "bga=" + btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
      window.open(`${SITE}#${hash}`, "_blank", "noopener");
    } catch (err) {
      btn.title = String(err.message || err);
      btn.textContent = (lang === "ja" ? "読み込めませんでした: " : "Could not load: ") + btn.title;
    } finally { btn.disabled = false; }
  }
  function addButton() {
    if (document.getElementById("koedo-bga-review") || !isCarc()) return false;
    const btn = document.createElement("button");
    btn.id = "koedo-bga-review";
    btn.type = "button";
    btn.textContent = LABEL[lang];
    btn.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:9999;padding:10px 14px;border-radius:8px;border:0;background:#2f6fd6;color:#fff;font-size:14px;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.25)";
    btn.addEventListener("click", () => onClick(btn));
    document.body.appendChild(btn);
    return true;
  }
  if (!addButton()) {
    const mo = new MutationObserver(() => { if (addButton()) mo.disconnect(); });
    mo.observe(document.body, { childList: true, subtree: true });
    setTimeout(() => mo.disconnect(), 20000);
  }
})();
