"""Data layer: CoinGecko API (primary) + GeckoTerminal public API (fallback).

Everything here is read-only public data. No keys are required to run:
- CoinGecko Demo API works without a key for /search, /coins/markets,
  /coins/{id}/market_chart, /simple/token_price and /onchain/.../tokens/{address}.
- CoinGecko onchain *pools* and *search* endpoints DO require a key, so pool
  data comes from the GeckoTerminal public API (api.geckoterminal.com) —
  the same CoinGecko onchain dataset, exposed without a key.
- If COINGECKO_API_KEY is set in .env, it is sent as x-cg-demo-api-key
  (Analyst plan key) and the CoinGecko onchain pools endpoint is tried first.

Never invents data: every function returns None on failure and the caller
must handle the gap explicitly.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

CG_BASE = "https://api.coingecko.com/api/v3"
GT_BASE = "https://api.geckoterminal.com/api/v2"

_CACHE = {}
_CACHE_TTL = 120  # seconds


def _get_json(url, headers=None, timeout=20):
    """GET + parse JSON. Returns None on any failure (never raises)."""
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "contradiction-agent/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            return None
        except Exception:
            return None
    return None


def _cached(key, fn):
    now = time.time()
    if key in _CACHE and now - _CACHE[key][0] < _CACHE_TTL:
        return _CACHE[key][1]
    val = fn()
    _CACHE[key] = (now, val)
    return val


def _api_key():
    return os.environ.get("COINGECKO_API_KEY", "").strip()


def _cg_headers():
    h = {"User-Agent": "contradiction-agent/1.0"}
    key = _api_key()
    if key:
        h["x-cg-demo-api-key"] = key
    return h


def cg(path, params=None):
    url = CG_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return _get_json(url, headers=_cg_headers())


def gt(path, params=None):
    url = GT_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return _get_json(url, headers={"User-Agent": "contradiction-agent/1.0"})


# ---------------------------------------------------------------- resolution

def _looks_like_mint(q):
    q = q.strip()
    if not (32 <= len(q) <= 44):
        return False
    return all(c.isalnum() for c in q)


def onchain_token(mint):
    """CoinGecko onchain token info; falls back to the GeckoTerminal public
    API (same CoinGecko onchain dataset) when the CoinGecko endpoint
    requires a key / rate-limits (it 401s intermittently without a key)."""
    def fetch():
        res = cg(f"/onchain/networks/solana/tokens/{mint}")
        if res and isinstance(res.get("data"), dict):
            return res
        res = gt(f"/networks/solana/tokens/{mint}")
        if res and isinstance(res.get("data"), dict):
            return res
        return None
    return _cached(f"onchain_token:{mint}", fetch)


def gt_token(mint):
    """GeckoTerminal token info (no key). Same fields as onchain_token."""
    return _cached(f"gt_token:{mint}", lambda: gt(f"/networks/solana/tokens/{mint}"))


def resolve(q):
    """Resolve a ticker or a Solana mint address to token metadata.

    Returns dict: {mint, symbol, name, coin_id (or None), source}
    Raises ValueError with a human message when it cannot be resolved.
    """
    q = (q or "").strip()
    if not q:
        raise ValueError("Masukkan ticker (mis. SOL, BONK) atau alamat mint Solana.")

    if _looks_like_mint(q):
        info = onchain_token(q)
        if not info or "data" not in info:
            raise ValueError(f"Mint {q} tidak ditemukan di data onchain CoinGecko.")
        attr = info["data"]["attributes"]
        return {
            "mint": q,
            "symbol": attr.get("symbol", "?"),
            "name": attr.get("name", "?"),
            "coin_id": attr.get("coingecko_coin_id"),
            "source": "onchain token (CoinGecko)",
        }

    # Ticker -> CoinGecko coin id via /search (free, no key).
    res = _cached(f"search:{q.lower()}", lambda: cg("/search", {"query": q}))
    coins = (res or {}).get("coins") or []
    if not coins:
        raise ValueError(f"Ticker '{q}' tidak ditemukan di CoinGecko.")
    pick = None
    for c in coins:
        if c.get("symbol", "").lower() == q.lower():
            pick = c
            break
    pick = pick or coins[0]
    coin_id = pick["id"]

    # Coin -> Solana mint via /coins/{id} platforms.
    detail = _cached(f"coin:{coin_id}", lambda: cg(f"/coins/{coin_id}", {
        "localization": "false", "tickers": "false", "market_data": "false",
        "community_data": "false", "developer_data": "false",
    }))
    mint = (detail or {}).get("platforms", {}).get("solana")
    if not mint and coin_id in ("solana", "wrapped-solana"):
        # SOL is the native asset, so /coins/solana lists no Solana token
        # contract. Wrapped SOL is the onchain representation used by pools.
        mint = "So11111111111111111111111111111111111111112"
    if not mint:
        raise ValueError(
            f"'{pick.get('symbol', q)}' ({pick.get('name', coin_id)}) tidak punya "
            "alamat mint Solana di CoinGecko."
        )
    return {
        "mint": mint,
        "symbol": pick.get("symbol", "?").upper(),
        "name": pick.get("name", "?"),
        "coin_id": coin_id,
        "source": "CoinGecko /search + /coins platforms",
    }


# ---------------------------------------------------------------- market data

def market(coin_id):
    """/coins/markets: price, mcap, 24h volume, 24h/7d/30d changes."""
    if not coin_id:
        return None
    res = _cached(f"market:{coin_id}", lambda: cg("/coins/markets", {
        "vs_currency": "usd", "ids": coin_id,
        "price_change_percentage": "24h,7d,30d",
    }))
    if isinstance(res, list) and res:
        return res[0]
    return None


def chart_daily(coin_id, days=30):
    """/coins/{id}/market_chart -> list of (date, close) sampled once per day."""
    if not coin_id:
        return None
    res = _cached(f"chart:{coin_id}:{days}", lambda: cg(
        f"/coins/{coin_id}/market_chart", {"vs_currency": "usd", "days": days}))
    prices = (res or {}).get("prices") or []
    if len(prices) < 5:
        return None
    # prices are [ms, price] hourly for 30d; sample one per calendar day.
    daily = {}
    for ms, p in prices:
        day = time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))
        daily[day] = p  # last price of the day wins
    return sorted(daily.items())


def token_price_solana(mint):
    """Fallback price/mcap/vol for tokens without a coin id."""
    res = _cached(f"tp:{mint}", lambda: cg("/simple/token_price/solana", {
        "contract_addresses": mint, "vs_currencies": "usd",
        "include_24hr_change": "true", "include_24hr_vol": "true",
        "include_market_cap": "true",
    }))
    return (res or {}).get(mint)


def pools(mint, max_pages=3):
    """Top pools for a mint (GeckoTerminal public API, no key needed).

    Paginates (20 pools/page) so fragmented liquidity is not understated.
    Returns list of pool dicts sorted by reserve_in_usd desc, or [].
    Tries CoinGecko onchain pools first when an API key is configured.
    """
    def fetch():
        all_pools = []
        if _api_key():
            res = cg(f"/onchain/networks/solana/tokens/{mint}/pools")
            if res and isinstance(res.get("data"), list) and res["data"]:
                return res["data"]
        for page in range(1, max_pages + 1):
            res = gt(f"/networks/solana/tokens/{mint}/pools", {"page": page})
            data = (res or {}).get("data") or []
            if not data:
                break
            all_pools.extend(data)
            if len(data) < 20:
                break
        return all_pools

    raw = _cached(f"pools:{mint}", fetch)
    out = []
    for p in raw or []:
        a = p.get("attributes", {})
        try:
            out.append({
                "address": a.get("address", ""),
                "name": a.get("name", "?"),
                "dex": (p.get("relationships", {}).get("dex", {}).get("data", {}) or {}).get("id", "?"),
                "reserve_usd": float(a.get("reserve_in_usd") or 0),
                "fdv_usd": float(a.get("fdv_usd") or 0),
                "mcap_usd": float(a.get("market_cap_usd") or 0),
                "price_usd": float(a.get("base_token_price_usd") or a.get("token_price_usd") or 0),
                "price_change": a.get("price_change_percentage") or {},
                "volume_usd": a.get("volume_usd") or {},
                "txns": a.get("transactions") or {},
                "created_at": a.get("pool_created_at", ""),
            })
        except (TypeError, ValueError):
            continue
    out.sort(key=lambda x: x["reserve_usd"], reverse=True)
    return out


def sol_benchmark():
    """SOL market data as the ecosystem reference asset."""
    return market("solana")
