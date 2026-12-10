const $ = (s) => document.querySelector(s);
const resultsEl = $("#results"), statusEl = $("#status"), errorEl = $("#error");

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function fmtUsd(x) {
  if (x == null) return "n/a";
  if (Math.abs(x) > 0 && Math.abs(x) < 0.01) return "$" + x.toFixed(6);
  if (Math.abs(x) >= 1e9) return "$" + (x / 1e9).toFixed(2) + "B";
  if (Math.abs(x) >= 1e6) return "$" + (x / 1e6).toFixed(2) + "M";
  if (Math.abs(x) >= 1e3) return "$" + (x / 1e3).toFixed(1) + "K";
  return "$" + x.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function sigHtml(s) {
  const cls = s.side === "bull" ? "bull" : s.side === "fragile" ? "fragile" : "";
  const tag = s.side === "bull" ? "Bullish" : s.side === "fragile" ? "Rapuh" : "Netral";
  return `<div class="sig ${cls}"><span class="tag">${tag} · bobot ${s.weight}</span><br>${esc(s.text)}` +
    (s.evidence ? `<br><span class="ev">Bukti: ${esc(s.evidence)}</span>` : "") + `</div>`;
}

function layerHtml(layer) {
  let rows = (layer.metrics || []).map((m) =>
    `<tr><td>${esc(m.label)}</td><td>${esc(m.value)}</td><td class="src">${esc(m.source || "")}</td></tr>`).join("");
  let sigs = (layer.signals || []).map(sigHtml).join("");
  return `<section class="layer"><h3>${esc(layer.title)}</h3>
    <p class="verdict">${esc(layer.verdict)}</p>
    ${rows ? `<table class="metrics">${rows}</table>` : ""}${sigs}</section>`;
}

function render(data) {
  const t = data.token;
  let html = `<section class="token-head"><h2>${esc(t.symbol)} — ${esc(t.name)}</h2>
    <div class="price">${t.price_usd != null ? fmtUsd(t.price_usd) : "harga n/a"}</div>
    <div class="meta">Mint: ${esc(t.mint)}<br>
    Market cap: ${t.market_cap_usd != null ? fmtUsd(t.market_cap_usd) : "n/a"} ·
    Pool utama: ${esc(t.primary_pool || "tidak ditemukan")} (${esc(t.primary_dex || "")}) ·
    ${t.pool_count} pool terlacak</div></section>`;

  html += data.layers.map(layerHtml).join("");

  const d = data.debate;
  const bullItems = d.bull_case.map((c) =>
    `<li>${esc(c.text)}<br><small>${esc(c.evidence)} · bobot ${c.weight} · dari ${esc(c.from)}</small></li>`).join("") ||
    "<li>Tidak ada argumen bullish dari data.</li>";
  const fragItems = d.frag_case.map((c) =>
    `<li>${esc(c.text)}<br><small>${esc(c.evidence)} · bobot ${c.weight} · dari ${esc(c.from)}</small></li>`).join("") ||
    "<li>Tidak ada argumen fragilitas dari data.</li>";
  html += `<section class="layer debate"><h3>${esc(d.title)}</h3>
    <p class="verdict">${esc(d.verdict)}</p>
    <div class="debate-cols">
      <div class="case bull"><h4>Bullish / Momentum Case — skor ${d.bull_score}</h4><ul>${bullItems}</ul></div>
      <div class="case frag"><h4>Fragility / Divergence Case — skor ${d.frag_score}</h4><ul>${fragItems}</ul></div>
    </div>
    <p class="score-line">Skor akhir: <b>Bullish ${d.bull_score} — ${d.frag_score} Fragilitas</b> · Lean: <b>${esc(d.lean)}</b></p>
  </section>`;

  if (data.notes && data.notes.length) {
    html += `<div class="notes">${data.notes.map((n) => `<p>⚠ ${esc(n)}</p>`).join("")}</div>`;
  }
  resultsEl.innerHTML = html;
  resultsEl.classList.remove("hidden");
}

async function analyze(q) {
  errorEl.style.display = "none";
  resultsEl.classList.add("hidden");
  statusEl.textContent = "Mengambil data CoinGecko & pool Solana… (beberapa detik)";
  $("#go").disabled = true;
  try {
    const res = await fetch("/api/analyze?q=" + encodeURIComponent(q));
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
    statusEl.textContent = "";
    render(data);
  } catch (e) {
    statusEl.textContent = "";
    errorEl.textContent = "Gagal: " + e.message;
    errorEl.style.display = "block";
  } finally {
    $("#go").disabled = false;
  }
}

$("#go").addEventListener("click", () => analyze($("#q").value.trim()));
$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter") analyze($("#q").value.trim()); });
document.querySelectorAll(".chip").forEach((c) =>
  c.addEventListener("click", () => { $("#q").value = c.dataset.q; analyze(c.dataset.q); }));
