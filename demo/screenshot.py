"""Take real UI screenshots with Playwright (headless Chromium).

Usage: python3 demo/screenshot.py [BASE_URL]
Writes PNGs to demo/.
"""
import os
import sys

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo")
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome"


def main():
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.goto(BASE, wait_until="networkidle")
        pg.wait_for_timeout(800)
        pg.screenshot(path=os.path.join(OUT, "01-landing.png"))
        print("01-landing.png ok")

        # TWO (fragile) via the chip
        pg.click("button.chip[data-q='7jHGjfwer6d7eMjvPuHJdxpRxsQk7TDZ7BxVyHEFpump']")
        pg.wait_for_selector("#results:not(.hidden)", timeout=90000)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=os.path.join(OUT, "02-two-results.png"), full_page=True)
        print("02-two-results.png ok")

        # SOL (healthy) via the chip
        pg.click("button.chip[data-q='SOL']")
        pg.wait_for_selector("#results:not(.hidden)", timeout=90000)
        pg.wait_for_timeout(1200)
        pg.screenshot(path=os.path.join(OUT, "03-sol-results.png"), full_page=True)
        print("03-sol-results.png ok")
        b.close()


if __name__ == "__main__":
    main()
