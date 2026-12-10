"""Live end-to-end smoke test against the running server (real API data).

Usage:  python3 tests/test_api.py [BASE_URL]
Saves raw JSON responses to tests/last_<token>.json for inspection.
Exits non-zero if any token errors out or a layer is missing.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
TOKENS = ["SOL", "BONK", "7jHGjfwer6d7eMjvPuHJdxpRxsQk7TDZ7BxVyHEFpump"]  # healthy, mid, fragile


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=90) as r:
        return json.loads(r.read().decode())


def main():
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    health = get("/api/health")
    print("health:", health)
    failed = 0
    for tok in TOKENS:
        print("=" * 70)
        print("TOKEN:", tok)
        try:
            d = get("/api/analyze?q=" + urllib.parse.quote(tok))
        except Exception as e:  # noqa: BLE001
            print("  REQUEST FAILED:", e)
            failed += 1
            continue
        if "error" in d:
            print("  API ERROR:", d["error"])
            failed += 1
            continue
        with open(f"tests/last_{d['token']['symbol']}.json", "w") as f:
            json.dump(d, f, indent=2)
        t = d["token"]
        print(f"  {t['symbol']} {t['name']} | price ${t['price_usd']} | "
              f"mcap ${t['market_cap_usd']:,.0f}" if t["market_cap_usd"] else f"  {t['symbol']} {t['name']}")
        print(f"  pool: {t['primary_pool']} ({t['primary_dex']}), {t['pool_count']} pools")
        for layer in d["layers"]:
            print(f"  [{layer['title']}] score={layer['score']} :: {layer['verdict']}")
            for s in layer["signals"]:
                print(f"    - {s['side']}({s['weight']}): {s['text'][:100]}")
        db = d["debate"]
        print(f"  DEBATE: lean={db['lean']} bull={db['bull_score']} frag={db['frag_score']}")
        print(f"  verdict: {db['verdict']}")
        if d["notes"]:
            print("  notes:", "; ".join(d["notes"]))
        assert len(d["layers"]) == 3 and d["debate"]["bull_case"] is not None
    print("=" * 70)
    print("FAILED:", failed)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
