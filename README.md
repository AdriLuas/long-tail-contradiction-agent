# Agen Multi-Sinyal Kontradiktif & Simulasi Stres Likuiditas Solana

**Long Tail Hackathon (CoinGecko API × Superteam) — AI Agents track**

Agen ini **tidak** memberi satu kesimpulan ala manusia. Ia membenturkan data pasar
CoinGecko dengan kondisi likuiditas & aliran transaksi Solana, menguji ketahanan
suatu token terhadap guncangan, lalu memperdebatkan **dua hipotesis berlawanan**
dari data yang sama — sebelum memberi laporan akhir.

Masukkan satu token (ticker atau alamat mint Solana) → agen menjalankan 4 lapisan:

| Lapisan | Isi |
|---|---|
| **1 — Divergensi Multi-Dimensi** | Harga & volume CoinGecko vs laju transaksi, rasio beli/jual, dan likuiditas pool Solana. Menangkap paradoks: harga melonjak tapi arus on-chain tidak menopang, atau arus agresif saat harga masih tertahan. |
| **2 — Simulasi Stres Likuiditas** | Simulasi shock: berapa dampak harga jika jual $1K / $10K / $100K / $1M sekaligus (model AMM constant-product), berapa maksimal jual sebelum dampak −10%, dan berapa lama volume 24j menyerap keluar $100K. |
| **3 — Deteksi Perubahan Rezim** | Volatilitas 7 hari terakhir vs baseline 23 hari (dari riwayat harga 30 hari), perbandingan terhadap SOL sebagai aset acuan, dan ritme transaksi jam terakhir vs rata-rata 24j. |
| **4 — Debat Internal** | Dua argumen berlawanan dari data yang sama — **Bullish/Momentum Case** vs **Fragility/Divergence Case** — lalu dinilai hipotesis mana yang paling banyak bertabrakan dengan angka aktual. |

> **Bukan saran finansial.** Semua angka dapat dilacak ke sumbernya — tidak ada yang dikarang.

## Cara menjalankan

Stdlib Python saja (Python 3.10+) — tanpa `pip install` apa pun.

```bash
cp .env.example .env   # opsional; isi COINGECKO_API_KEY kalau sudah ada
./run.sh               # atau: python3 app.py
# buka http://localhost:8000
```

Coba: `SOL` (sehat), `BONK`, atau mint `7jHGjfwer6d7eMjvPuHJdxpRxsQk7TDZ7BxVyHEFpump` (TWO — rapuh).

## How CoinGecko API is used

| Endpoint | Dipakai untuk |
|---|---|
| `GET /search?query=` | Resolusi ticker → coin id |
| `GET /coins/{id}` (platforms) | Ticker → alamat mint Solana |
| `GET /coins/markets` (24h/7d/30d) | Harga, market cap, volume 24j, perubahan 24j/7j/30j |
| `GET /coins/{id}/market_chart` (30d) | Riwayat harga harian → volatilitas baseline vs 7 hari terakhir |
| `GET /simple/token_price/solana` | Harga/market cap/volume token tanpa coin id |
| `GET /onchain/networks/solana/tokens/{address}` | Harga, FDV, market cap, volume 24j, total reserve agregat (sisi token) |

**Catatan jujur:** endpoint onchain *pools* dan *search* CoinGecko membutuhkan API key
dan kadang menolak request tanpa key (HTTP 401). Karena itu data pool diambil dari
**GeckoTerminal public API** (`api.geckoterminal.com/api/v2/networks/solana/tokens/{address}/pools`,
dipaginasi s.d. 60 pool) — dataset onchain yang sama milik CoinGecko, tanpa key.
Jika `COINGECKO_API_KEY` diisi di `.env`, aplikasi mencoba endpoint onchain CoinGecko dulu.

## How Solana is used

- Token diidentifikasi dari **alamat mint Solana** (atau ticker → mint via CoinGecko).
- Likuiditas diukur dari **pool DEX Solana** (Raydium, Orca, Meteora, PumpSwap, dsb.):
  reserve, volume 24j/6j, transaksi beli/jual, jumlah buyer/seller, dan umur pool.
- **Solana DEX adalah AMM — tidak ada order book.** Simulasi stres memakai model
  constant-product (x·y=k) dengan asumsi reserve terbagi 50/50 berdasarkan nilai.
  Dampak jual S USD ke pool ber-reserve R: `S / (R/2 + S)`. Asumsi ini dinyatakan
  eksplisit di UI dan di laporan.
- SOL dipakai sebagai **aset acuan ekosistem** di Lapisan 3 (perbandingan 7 hari).
- Read-only, data publik saja. **Tidak ada private key, tidak ada signing, tidak ada trade.**

## Hasil uji live (data nyata, 11 Des 2026)

| Token | Hasil debat | Bukti kunci |
|---|---|---|
| **SOL** | Bullish 4 — 2 Fragilitas | Jual $100K → dampak −0,01%; reserve agregat 45,9% market cap; tapi volatilitas 7 hari 7,94% vs baseline 3,21% (regime break) |
| **BONK** | Fragilitas 7 — 1 Bullish | Jual $10K → −9,63%; jual $100K → −51,58%; total reserve hanya 0,80% market cap |
| **TWO** (TwoStrangers) | Fragilitas 8 — 0 Bullish | Harga pool +112% / 24j tapi turnover pool 3,98x market cap; jual $10K → −12,29%; volume 24j 36,7x reserve |

Jalankan sendiri: `python3 tests/test_api.py` (butuh server jalan).

## Screenshots

![Landing](demo/01-landing.png)
![Hasil analisis TWO — rapuh](demo/02-two-results.png)
![Hasil analisis SOL — sehat](demo/03-sol-results.png)

Video demo (≤3 menit): `demo/demo-video.mp4`

## Struktur repo

```
.
├── app.py               # server web (stdlib only)
├── analyze.py           # 4 lapisan analisis
├── coingecko.py         # data layer: CoinGecko API + GeckoTerminal
├── static/              # UI: index.html, app.js, style.css
├── tests/test_api.py    # smoke test live (SOL, BONK, TWO)
├── demo/                # screenshot.py, screenshots, demo-video.mp4
├── .env.example         # template env (jangan commit .env!)
└── run.sh
```

## Submission (yang harus dilakukan pemilik akun)

1. Push repo ini ke GitHub (akun `AdriLuas`) — repo **publik**.
2. Rekam/submit video demo ≤3 menit (file `demo/demo-video.mp4` sudah disiapkan; boleh rekam ulang).
3. Submit di Superteam Earn → track **AI Agents**: https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/
   (akun: jeocuan@gmail.com — profil: https://superteam.fun/earn/t/aqua-grotesque-24)
4. Batas submit: **Selasa, 16 Desember 2026, 07:59 WITA**. Hasil: 22 Desember 2026.
