"""Contradiction & Liquidity Stress Agent — the 4 analysis layers.

Every number comes from the data layer (CoinGecko / GeckoTerminal).
Nothing is invented, mocked or hallucinated. When a data point is missing,
the layer says so instead of guessing.

Layer 1 — Multi-dimensional divergence (price vs volume vs on-chain flow)
Layer 2 — Liquidity stress simulation (AMM constant-product slippage)
Layer 3 — Regime-shift & rhythm-break detection (30-day baseline vs recent)
Layer 4 — Internal debate (Bullish case vs Fragility case, judged on the data)

AMM note (Layer 2): Solana DEXes are AMMs — there is no central order
book. Liquidity is measured from pool reserves. The stress test assumes a
constant-product pool (x*y=k) with reserves split 50/50 by value, the
standard approximation for a two-token pool. A market sell of S USD of the
token then moves the price by approximately S / (R/2 + S), where R is the
pool's reserve in USD. The assumption is stated in the output.
"""

import math
import statistics

import coingecko


def _f(x, default=None):
    try:
        if x is None:
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def _pct(x):
    if x is None:
        return "n/a"
    return f"{x:+.2f}%"


def _usd(x):
    if x is None:
        return "n/a"
    if abs(x) >= 1_000_000_000:
        return f"${x / 1e9:.2f}B"
    if abs(x) >= 1_000_000:
        return f"${x / 1e6:.2f}M"
    if abs(x) >= 1_000:
        return f"${x / 1e3:.1f}K"
    return f"${x:,.2f}"


def _sig(side, weight, text, evidence=""):
    return {"side": side, "weight": weight, "text": text, "evidence": evidence}


# ------------------------------------------------------------------ Layer 1

def layer1(mkt, pools_agg, token_onchain):
    """Divergence: CoinGecko price vs pool volume/flow."""
    metrics, signals = [], []

    price24 = _f((mkt or {}).get("price_change_percentage_24h"))
    if price24 is None and token_onchain:
        price24 = _f(token_onchain.get("usd_24h_change"))
    price7 = _f((mkt or {}).get("price_change_percentage_7d_in_currency"))
    mcap = _f((mkt or {}).get("market_cap"))
    if mcap is None and token_onchain:
        mcap = _f(token_onchain.get("usd_market_cap"))
    vol24 = _f((mkt or {}).get("total_volume"))
    if vol24 is None and token_onchain:
        vol24 = _f(token_onchain.get("usd_24h_vol"))

    pool_vol24 = pools_agg.get("volume_h24")
    pool_vol_h6 = pools_agg.get("volume_h6")
    buys = pools_agg.get("buys_h24", 0)
    sells = pools_agg.get("sells_h24", 0)
    pool_chg24 = pools_agg.get("price_change_h24")
    reserve = pools_agg.get("reserve_usd")

    metrics.append({"label": "Harga 24j (CoinGecko)", "value": _pct(price24), "source": "CoinGecko /coins/markets"})
    metrics.append({"label": "Harga 7h (CoinGecko)", "value": _pct(price7), "source": "CoinGecko /coins/markets"})
    metrics.append({"label": "Harga 24j (pool utama)", "value": _pct(pool_chg24), "source": "GeckoTerminal pool"})
    metrics.append({"label": "Volume 24j (pasar)", "value": _usd(vol24), "source": "CoinGecko /coins/markets"})
    metrics.append({"label": "Volume 24j (pool Solana)", "value": _usd(pool_vol24), "source": "GeckoTerminal pools"})
    metrics.append({"label": "Transaksi pool 24j: beli / jual", "value": f"{buys} / {sells}", "source": "GeckoTerminal pools"})
    metrics.append({"label": "Market cap", "value": _usd(mcap), "source": "CoinGecko"})

    turnover = None
    if pool_vol24 and mcap:
        turnover = pool_vol24 / mcap
        tval = f"{turnover:.2f}x" if turnover >= 0.01 else f"{turnover:.4f}x"
        metrics.append({"label": "Turnover pool 24j / market cap", "value": tval, "source": "dihitung dari data di atas"})

    # --- divergence signals ---
    if price24 is not None and buys + sells > 0:
        sell_dom = sells > buys
        if price24 > 5 and sell_dom:
            signals.append(_sig("fragile", 2,
                "Harga naik >5% tapi transaksi jual lebih banyak dari beli — kenaikan tidak didukung arus beli.",
                f"harga {_pct(price24)}, jual {sells} vs beli {buys}"))
        elif price24 > 5 and not sell_dom:
            signals.append(_sig("bull", 2,
                "Harga naik >5% dan transaksi beli mendominasi — arus mendukung kenaikan.",
                f"harga {_pct(price24)}, beli {buys} vs jual {sells}"))
        elif price24 < -5 and not sell_dom:
            signals.append(_sig("bull", 1,
                "Harga turun >5% tapi beli lebih banyak dari jual — ada yang menampung penurunan.",
                f"harga {_pct(price24)}, beli {buys} vs jual {sells}"))
        elif price24 < -5 and sell_dom:
            signals.append(_sig("fragile", 1,
                "Harga turun >5% dan jual mendominasi — tekanan jual searah dengan harga.",
                f"harga {_pct(price24)}, jual {sells} vs beli {buys}"))

    if turnover is not None:
        if turnover > 3:
            signals.append(_sig("fragile", 2,
                "Volume pool 24j lebih dari 3x market cap — perputaran ekstrem, ciri churn/rotasi cepat, bukan akumulasi tenang.",
                f"turnover {turnover:.2f}x"))
        elif turnover > 1 and price24 is not None and abs(price24) < 2:
            signals.append(_sig("fragile", 2,
                "Arus pool agresif (volume > market cap) tapi harga hampir tidak bergerak — aliran besar terserap tanpa menggerakkan harga.",
                f"turnover {turnover:.2f}x, harga {_pct(price24)}"))
        elif turnover < 0.05 and price24 is not None and abs(price24) > 5:
            signals.append(_sig("fragile", 1,
                "Harga bergerak >5% di volume yang sangat tipis relatif terhadap market cap — pergerakan rapuh.",
                f"turnover {turnover:.2f}x"))

    if price24 is not None and pool_chg24 is not None and abs(price24 - pool_chg24) > 5:
        signals.append(_sig("fragile", 1,
            "Harga pasar CoinGecko dan harga pool Solana tidak sinkron (selisih >5 poin) — salah satu sisi pasar tertinggal.",
            f"pasar {_pct(price24)} vs pool {_pct(pool_chg24)}"))
    elif price24 is not None and pool_chg24 is not None:
        signals.append(_sig("bull", 1,
            "Harga pasar dan harga pool bergerak searah — tidak ada divergensi harga antar venue.",
            f"pasar {_pct(price24)} vs pool {_pct(pool_chg24)}"))

    if not signals:
        signals.append(_sig("neutral", 0,
            "Tidak ada divergensi kuat yang terdeteksi dari data yang tersedia.",
            "semua metrik dalam rentang biasa"))

    score = sum(s["weight"] if s["side"] == "bull" else -s["weight"] for s in signals)
    verdict = ("Divergensi terdeteksi — harga dan arus tidak sejalan." if score < 0
               else "Harga dan arus on-chain bergerak sejalan." if score > 0
               else "Tidak ada divergensi yang menonjol.")
    return {"title": "Lapisan 1 — Divergensi Multi-Dimensi",
            "verdict": verdict, "metrics": metrics, "signals": signals, "score": score}


# ------------------------------------------------------------------ Layer 2

def _amm_impact(sell_usd, reserve_usd):
    """Price impact of selling `sell_usd` into a 50/50 constant-product pool
    with `reserve_usd` total liquidity. Returns fraction (0..1)."""
    if not reserve_usd or reserve_usd <= 0:
        return None
    half = reserve_usd / 2.0
    return sell_usd / (half + sell_usd)


def layer2(pools_agg, mcap, total_reserve=None):
    """Liquidity stress simulation on the primary (deepest) pool.

    Two views: (a) single-pool execution against the deepest pool
    (conservative — one swap hits one pool), (b) aggregate reserve across
    all tracked pools (best case if a router splits the trade)."""
    metrics, signals = [], []
    reserve = pools_agg.get("reserve_usd")
    vol24 = pools_agg.get("volume_h24")

    if not reserve:
        return {"title": "Lapisan 2 — Simulasi Stres Likuiditas",
                "verdict": "Tidak ada data likuiditas pool — simulasi tidak dapat dijalankan (bukan nol, melainkan tidak diketahui).",
                "metrics": [], "signals": [_sig("neutral", 0, "Data reserve pool tidak tersedia.")], "score": 0}

    metrics.append({"label": "Likuiditas pool terdalam (reserve)", "value": _usd(reserve), "source": "GeckoTerminal pool"})
    if total_reserve:
        metrics.append({"label": "Total reserve agregat — sisi token saja (CoinGecko onchain)", "value": _usd(total_reserve), "source": "CoinGecko /onchain token"})
    if mcap:
        base = total_reserve or pools_agg.get("reserve_total") or reserve
        metrics.append({"label": "Total reserve / market cap", "value": f"{base / mcap * 100:.2f}%", "source": "dihitung dari data di atas"})

    sizes = [1_000, 10_000, 100_000, 1_000_000]
    rows = []
    for s in sizes:
        imp = _amm_impact(s, reserve)
        rows.append({"size_usd": s, "impact_pct": (imp * 100 if imp is not None else None)})
    metrics.append({"label": "Model slippage", "value": "constant-product AMM (x*y=k), reserve diasumsikan 50/50 — Solana DEX tidak punya order book",
                    "source": "asumsi model, dinyatakan eksplisit"})
    for r in rows:
        metrics.append({"label": f"Jual ${_usd(r['size_usd']).replace('$', '')} ke pool terdalam → dampak harga",
                        "value": f"-{r['impact_pct']:.2f}%" if r["impact_pct"] is not None else "n/a",
                        "source": "simulasi AMM dari reserve pool terdalam"})
    if total_reserve and total_reserve > reserve:
        imp_agg = _amm_impact(100_000, total_reserve)
        metrics.append({"label": "Jual $100K bila router membagi ke semua pool → dampak harga",
                        "value": f"-{imp_agg * 100:.2f}%" if imp_agg is not None else "n/a",
                        "source": "simulasi AMM dari total reserve agregat"})

    # Max sell before -10% impact: S = 0.10 * (R/2) / 0.9
    max10 = 0.10 * (reserve / 2.0) / 0.9
    metrics.append({"label": "Maks. jual sebelum dampak -10%", "value": _usd(max10), "source": "simulasi AMM dari reserve pool"})
    if vol24:
        days = 100_000 / vol24
        exit_val = f"{days:.2f} hari" if days >= 0.1 else f"{days * 1440:.1f} menit"
        metrics.append({"label": "Waktu volume 24j untuk menyerap keluar $100K",
                        "value": exit_val if vol24 > 0 else "n/a",
                        "source": "dihitung dari volume pool 24j"})

    imp10k = _amm_impact(10_000, reserve)
    imp100k = _amm_impact(100_000, reserve)
    if imp10k is not None and imp10k > 0.05:
        signals.append(_sig("fragile", 3,
            "Sangat rapuh: jual $10K saja sudah menggerakkan harga lebih dari 5%.",
            f"dampak jual $10K = -{imp10k * 100:.2f}%"))
    elif imp10k is not None and imp10k > 0.02:
        signals.append(_sig("fragile", 2,
            "Likuiditas tipis: jual $10K menggerakkan harga lebih dari 2%.",
            f"dampak jual $10K = -{imp10k * 100:.2f}%"))
    if imp100k is not None and imp100k < 0.01:
        signals.append(_sig("bull", 2,
            "Likuiditas dalam: jual $100K menggerakkan harga kurang dari 1%.",
            f"dampak jual $100K = -{imp100k * 100:.2f}%"))
    elif imp100k is not None and imp100k > 0.20:
        signals.append(_sig("fragile", 2,
            "Jual $100K menghantam harga lebih dari 20% — keluar besar hampir mustahil tanpa merugikan diri sendiri.",
            f"dampak jual $100K = -{imp100k * 100:.2f}%"))
    if mcap and (total_reserve or reserve) / mcap < 0.01:
        base = total_reserve or reserve
        signals.append(_sig("fragile", 2,
            "Total reserve kurang dari 1% market cap — likuiditas tidak sebanding dengan valuasi.",
            f"total reserve/mcap = {base / mcap * 100:.2f}%"))
    elif mcap and (total_reserve or reserve) / mcap > 0.10:
        base = total_reserve or reserve
        signals.append(_sig("bull", 1,
            "Total reserve lebih dari 10% market cap — bantalan likuiditas tebal relatif terhadap valuasi.",
            f"total reserve/mcap = {base / mcap * 100:.2f}%"))
    if vol24 and reserve and vol24 / reserve > 10:
        signals.append(_sig("fragile", 1,
            "Volume 24j lebih dari 10x reserve — pool berputar jauh lebih cepat dari kedalamannya.",
            f"vol/reserve = {vol24 / reserve:.1f}x"))

    if not signals:
        signals.append(_sig("neutral", 0, "Stres likuiditas dalam batas wajar pada ukuran yang diuji."))
    score = sum(s["weight"] if s["side"] == "bull" else -s["weight"] for s in signals)
    verdict = ("Likuiditas rapuh — guncangan kecil sudah menggerakkan harga besar." if score <= -3
               else "Likuiditas cukup dalam untuk ukuran perdagangan biasa." if score >= 2
               else "Likuiditas menengah — waspadai ukuran besar.")
    return {"title": "Lapisan 2 — Simulasi Stres Likuiditas",
            "verdict": verdict, "metrics": metrics, "signals": signals, "score": score,
            "stress_table": rows, "max_sell_10pct": max10}


# ------------------------------------------------------------------ Layer 3

def layer3(chart, mkt, sol_mkt, pools_agg):
    """Regime shift: 30-day baseline volatility vs recent rhythm."""
    metrics, signals = [], []
    rets = []
    if chart and len(chart) >= 8:
        closes = [p for _, p in chart]
        rets = [(closes[i] / closes[i - 1] - 1) * 100 for i in range(1, len(closes))]
    if len(rets) >= 10:
        baseline = rets[:-7]
        recent = rets[-7:]
        b_std = statistics.pstdev(baseline) if len(baseline) > 1 else 0
        r_std = statistics.pstdev(recent) if len(recent) > 1 else 0
        b_mean_abs = sum(abs(x) for x in baseline) / len(baseline)
        r_mean_abs = sum(abs(x) for x in recent) / len(recent)
        last_ret = rets[-1]
        metrics.append({"label": "Volatilitas harian baseline (23 hari pertama)", "value": f"{b_std:.2f}% std", "source": "CoinGecko market_chart 30d"})
        metrics.append({"label": "Volatilitas harian 7 hari terakhir", "value": f"{r_std:.2f}% std", "source": "CoinGecko market_chart 30d"})
        metrics.append({"label": "Gerakan harian rata-rata: baseline vs 7 hari terakhir",
                        "value": f"{b_mean_abs:.2f}% vs {r_mean_abs:.2f}%", "source": "CoinGecko market_chart 30d"})
        metrics.append({"label": "Pergerakan hari terakhir", "value": _pct(last_ret), "source": "CoinGecko market_chart 30d"})
        if b_std > 0 and abs(last_ret) > 2.5 * b_std:
            signals.append(_sig("fragile", 2,
                "Pergerakan hari terakhir mematahkan pola baseline (>2,5x standar deviasi) — regime break.",
                f"hari terakhir {_pct(last_ret)} vs baseline std {b_std:.2f}%"))
        if b_std > 0 and r_std > 1.8 * b_std:
            signals.append(_sig("fragile", 2,
                "Volatilitas 7 hari terakhir >1,8x baseline — ritme token sedang tidak normal.",
                f"recent std {r_std:.2f}% vs baseline {b_std:.2f}%"))
        elif b_std > 0 and r_std < 0.7 * b_std:
            signals.append(_sig("bull", 1,
                "Volatilitas 7 hari terakhir justru lebih tenang dari baseline — ritme stabil.",
                f"recent std {r_std:.2f}% vs baseline {b_std:.2f}%"))
    else:
        metrics.append({"label": "Riwayat harga 30 hari", "value": "tidak tersedia untuk token ini (tidak ada data pasar CoinGecko)",
                        "source": "CoinGecko market_chart"})

    # Token vs SOL benchmark (ecosystem reference)
    tok7 = _f((mkt or {}).get("price_change_percentage_7d_in_currency"))
    sol7 = _f((sol_mkt or {}).get("price_change_percentage_7d_in_currency"))
    if tok7 is not None and sol7 is not None:
        diff = tok7 - sol7
        metrics.append({"label": "Perubahan 7h: token vs SOL", "value": f"{_pct(tok7)} vs {_pct(sol7)} (selisih {diff:+.2f} poin)", "source": "CoinGecko /coins/markets"})
        if diff > 15:
            signals.append(_sig("bull", 1,
                "Token mengungguli SOL >15 poin dalam 7 hari — momentum relatif kuat.",
                f"selisih {diff:+.2f} poin"))
        elif diff < -15:
            signals.append(_sig("fragile", 1,
                "Token tertinggal dari SOL >15 poin dalam 7 hari — kelemahan relatif terhadap ekosistem.",
                f"selisih {diff:+.2f} poin"))

    # Pool transaction rhythm: last-hour pace vs 24h average
    tx_h1 = pools_agg.get("txns_h1", 0)
    tx_h24 = pools_agg.get("txns_h24", 0)
    if tx_h24 > 0:
        pace = (tx_h1 * 24) / tx_h24
        metrics.append({"label": "Ritme transaksi: kecepatan jam terakhir vs rata-rata 24j",
                        "value": f"{pace:.2f}x", "source": "GeckoTerminal pools"})
        if pace > 2:
            signals.append(_sig("fragile", 1,
                "Aktivitas jam terakhir >2x rata-rata 24j — lonjakan ritme mendadak, periksa apakah ini awal tren atau spike sesaat.",
                f"pace {pace:.2f}x"))
        elif pace < 0.3:
            signals.append(_sig("fragile", 1,
                "Aktivitas jam terakhir <0,3x rata-rata 24j — ritme transaksi sedang mengering.",
                f"pace {pace:.2f}x"))

    if not signals:
        signals.append(_sig("neutral", 0, "Tidak ada perubahan rezim yang terdeteksi — ritme dalam batas baseline."))
    score = sum(s["weight"] if s["side"] == "bull" else -s["weight"] for s in signals)
    verdict = ("Rezim berubah — ritme/volatilitas baru saja mematahkan pola baseline." if score <= -2
               else "Ritme normal — token bergerak dalam pola baseline." if score >= 0
               else "Ada tanda-tanda perubahan ritme, belum konklusif.")
    return {"title": "Lapisan 3 — Deteksi Perubahan Rezim",
            "verdict": verdict, "metrics": metrics, "signals": signals, "score": score}


# ------------------------------------------------------------------ Layer 4

def layer4(layers):
    """Internal debate: Bullish case vs Fragility case from the same data."""
    bull, frag = [], []
    for layer in layers:
        for s in layer.get("signals", []):
            item = {"text": s["text"], "evidence": s.get("evidence", ""), "weight": s["weight"],
                    "from": layer["title"].split("—")[0].strip()}
            if s["side"] == "bull":
                bull.append(item)
            elif s["side"] == "fragile":
                frag.append(item)
    bull.sort(key=lambda x: -x["weight"])
    frag.sort(key=lambda x: -x["weight"])
    bull_score = sum(x["weight"] for x in bull)
    frag_score = sum(x["weight"] for x in frag)
    if frag_score > bull_score:
        lean, margin = "fragile", frag_score - bull_score
        verdict = (f"Data lebih mendukung Hipotesis Fragilitas (selisih {margin} poin). "
                   "Bukan vonis — ini berarti angka-angka aktual lebih banyak bertabrakan "
                   "dengan cerita bullish daripada dengan cerita rapuh.")
    elif bull_score > frag_score:
        lean, margin = "bull", bull_score - frag_score
        verdict = (f"Data lebih mendukung Hipotesis Bullish/Momentum (selisih {margin} poin). "
                   "Likuiditas dan arus cukup menopang pergerakan harga sejauh ini.")
    else:
        lean, margin = "tie", 0
        verdict = ("Seimbang — kedua hipotesis sama kuat dari data yang ada. "
                   "Agen tidak memaksakan satu kesimpulan.")
    return {"title": "Lapisan 4 — Debat Internal (Dua Hipotesis)",
            "verdict": verdict, "lean": lean, "margin": margin,
            "bull_score": bull_score, "frag_score": frag_score,
            "bull_case": bull[:4], "frag_case": frag[:4]}


# ------------------------------------------------------------------ orchestration

def aggregate_pools(pools):
    """Aggregate top pools into one liquidity/flow picture."""
    if not pools:
        return {}
    primary = pools[0]
    agg = {
        "primary_name": primary["name"],
        "primary_dex": primary["dex"],
        "primary_created": primary.get("created_at", ""),
        "reserve_usd": primary["reserve_usd"],
        "reserve_total": sum(p["reserve_usd"] for p in pools),
        "pool_count": len(pools),
        "price_change_h24": _f(primary["price_change"].get("h24")),
        "volume_h24": sum(_f(p["volume_usd"].get("h24"), 0) for p in pools),
        "volume_h6": sum(_f(p["volume_usd"].get("h6"), 0) for p in pools),
        "buys_h24": sum((p["txns"].get("h24") or {}).get("buys", 0) for p in pools),
        "sells_h24": sum((p["txns"].get("h24") or {}).get("sells", 0) for p in pools),
        "txns_h1": sum((p["txns"].get("h1") or {}).get("buys", 0) + (p["txns"].get("h1") or {}).get("sells", 0) for p in pools),
        "txns_h24": sum((p["txns"].get("h24") or {}).get("buys", 0) + (p["txns"].get("h24") or {}).get("sells", 0) for p in pools),
    }
    return agg


def analyze(q):
    """Full 4-layer analysis for a ticker or mint. Returns a JSON-able dict."""
    token = coingecko.resolve(q)
    mkt = coingecko.market(token["coin_id"]) if token["coin_id"] else None
    chart = coingecko.chart_daily(token["coin_id"]) if token["coin_id"] else None
    token_onchain = coingecko.token_price_solana(token["mint"])
    info = coingecko.onchain_token(token["mint"])
    total_reserve = None
    if info and isinstance(info.get("data"), dict):
        total_reserve = _f(info["data"].get("attributes", {}).get("total_reserve_in_usd"))
    pools = coingecko.pools(token["mint"])
    agg = aggregate_pools(pools)
    sol = coingecko.sol_benchmark()

    mcap = _f((mkt or {}).get("market_cap"))
    if mcap is None and token_onchain:
        mcap = _f(token_onchain.get("usd_market_cap"))
    price = _f((mkt or {}).get("current_price"))
    if price is None and token_onchain:
        price = _f(token_onchain.get("usd"))

    l1 = layer1(mkt, agg, token_onchain)
    l2 = layer2(agg, mcap, total_reserve)
    l3 = layer3(chart, mkt, sol, agg)
    l4 = layer4([l1, l2, l3])

    notes = []
    if not pools:
        notes.append("Tidak ada data pool Solana yang ditemukan untuk token ini — lapisan likuiditas memakai data yang tersedia saja.")
    if not token["coin_id"]:
        notes.append("Token ini tidak punya coin id CoinGecko — riwayat harga 30 hari tidak tersedia; Lapisan 3 memakai data pool dan benchmark SOL.")
    if not chart and token["coin_id"]:
        notes.append("Riwayat harga 30 hari gagal dimuat (rate limit / API) — Lapisan 3 memakai data pool dan benchmark SOL.")

    return {
        "token": {
            "symbol": token["symbol"], "name": token["name"], "mint": token["mint"],
            "coin_id": token["coin_id"], "price_usd": price, "market_cap_usd": mcap,
            "primary_pool": agg.get("primary_name"), "primary_dex": agg.get("primary_dex"),
            "pool_count": agg.get("pool_count", 0),
        },
        "layers": [l1, l2, l3],
        "debate": l4,
        "notes": notes,
        "sources": [
            "CoinGecko API: /search, /coins/markets, /coins/{id}/market_chart, /simple/token_price, /onchain/.../tokens",
            "GeckoTerminal public API (dataset onchain CoinGecko): /networks/solana/tokens/{address}/pools",
        ],
    }
