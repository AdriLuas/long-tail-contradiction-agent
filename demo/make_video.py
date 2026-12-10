"""Assemble the demo video (<=3 min) from real app screenshots.

Usage: python3 demo/make_video.py
Output: demo/demo-video.mp4 (1280x720, H.264, silent slideshow with captions).
"""
import glob
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 720

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def font(size, bold=True):
    for p in FONT_PATHS:
        if os.path.exists(p) and (bold or "Bold" not in p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def card(title_lines, sub_lines, accent=(124, 92, 255)):
    img = Image.new("RGB", (W, H), (11, 14, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=accent)
    d.rectangle([0, H - 10, W, H], fill=accent)
    y = 210
    for line in title_lines:
        f = font(54)
        tw = d.textlength(line, font=f)
        d.text(((W - tw) / 2, y), line, font=f, fill=(232, 236, 243))
        y += 70
    y += 20
    for line in sub_lines:
        f = font(28)
        tw = d.textlength(line, font=f)
        d.text(((W - tw) / 2, y), line, font=f, fill=(147, 160, 181))
        y += 44
    return img


def caption(img, text):
    """Burn a caption bar at the bottom of a 1280x720 frame."""
    d = ImageDraw.Draw(img, "RGBA")
    f = font(30)
    lines = wrap(d, text, f, W - 80)
    bar_h = len(lines) * 42 + 28
    d.rectangle([0, H - bar_h, W, H], fill=(0, 0, 0, 185))
    y = H - bar_h + 14
    for line in lines:
        d.text((40, y), line, font=f, fill=(255, 255, 255))
        y += 42
    return img


def crop_frame(src, y0, out, cap):
    img = Image.open(src).convert("RGB")
    img = img.crop((0, y0, W, min(y0 + H, img.height)))
    if img.height < H:  # pad short last slice
        pad = Image.new("RGB", (W, H), (11, 14, 20))
        pad.paste(img, (0, 0))
        img = pad
    caption(img, cap)
    img.save(out)


def main():
    tmp = os.path.join(HERE, "frames")
    os.makedirs(tmp, exist_ok=True)
    for f in glob.glob(os.path.join(tmp, "*.png")):
        os.remove(f)

    shots = []  # (image_path, seconds)

    def add(img, secs, name):
        p = os.path.join(tmp, name)
        img.save(p)
        shots.append((p, secs))

    add(card(["Agen Multi-Sinyal Kontradiktif", "& Simulasi Stres Likuiditas Solana"],
             ["Long Tail Hackathon (CoinGecko API x Superteam) — AI Agents track",
              "Data nyata CoinGecko + pool Solana — tidak ada angka yang dikarang"]),
        6, "00-title.png")

    crop_frame(os.path.join(HERE, "01-landing.png"), 90,
               os.path.join(tmp, "01-shot.png"),
               "Masukkan ticker atau alamat mint Solana — tanpa daftar, tanpa dompet.")
    shots.append((os.path.join(tmp, "01-shot.png"), 8))

    two = os.path.join(HERE, "02-two-results.png")
    two_caps = [
        (0, "Contoh rapuh: TWO — harga pool +112% dalam 24 jam. Apakah arusnya menopang?"),
        (650, "Lapisan 1 — Divergensi: volume pool 3,98x market cap. Perputaran ekstrem, bukan akumulasi."),
        (1300, "Lapisan 2 — Stres likuiditas: jual $10K menggerakkan harga -12%, jual $100K menghantam -58%."),
        (1895, "Lapisan 3-4 — Ritme normal, tapi debat internal: Fragilitas menang 8-0."),
    ]
    for i, (y, cap) in enumerate(two_caps):
        p = os.path.join(tmp, f"02-two-{i}.png")
        crop_frame(two, y, p, cap)
        shots.append((p, 8))

    sol = os.path.join(HERE, "03-sol-results.png")
    sol_caps = [
        (0, "Contoh sehat: SOL — harga pasar dan harga pool bergerak sejalan."),
        (650, "Lapisan 2 — Jual $100K hanya menggerakkan harga -0,01%. Likuiditas dalam."),
        (1300, "Lapisan 3 — Volatilitas 7 hari 7,94% vs baseline 3,21%. Rezim sedang berubah."),
        (1926, "Lapisan 4 — Bullish menang 4-2, tapi volatilitas sedang mematahkan pola baseline."),
    ]
    for i, (y, cap) in enumerate(sol_caps):
        p = os.path.join(tmp, f"03-sol-{i}.png")
        crop_frame(sol, y, p, cap)
        shots.append((p, 8))

    add(card(["Coba sendiri: python3 app.py", "http://localhost:8000"],
             ["Submit: Superteam Earn — AI Agents track",
              "Batas: Selasa, 16 Desember 2026, 07:59 WITA — Bukan saran finansial"]),
        6, "99-end.png")

    # ffmpeg concat (still images with durations)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for p, secs in shots:
            f.write(f"file '{p}'\nduration {secs}\n")
        f.write(f"file '{shots[-1][0]}'\n")  # repeat last frame (concat quirk)
    out = os.path.join(HERE, "demo-video.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst,
        "-vf", "scale=1280:720,format=yuv420p", "-c:v", "libx264",
        "-r", "30", "-pix_fmt", "yuv420p", out,
    ], check=True, capture_output=True)
    total = sum(s for _, s in shots)
    print(f"demo-video.mp4 written ({total}s, {len(shots)} shots)")


if __name__ == "__main__":
    main()
