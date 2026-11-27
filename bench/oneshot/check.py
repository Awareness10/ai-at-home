"""Load a one-shot page in headless Chromium and report how it runs.

    mcp/web/.venv/bin/python bench/oneshot/check.py <page.html> [screenshot-prefix]

Uses Python Playwright from mcp/web/.venv on the GPU via ANGLE/OpenGL and prints console errors,
frames per second, the page text (HUD) and the GPU used, as one JSON line. With a prefix, also saves
two screenshots 8 s apart (<prefix>-a.png, -b.png). Don't use ANGLE's Vulkan backend: with NVIDIA it
reports false shader errors for three.js Points + shadows.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

COUNT_FRAMES = """() => new Promise(r => {
  let n = 0; const t = performance.now();
  const f = () => { n++; performance.now() - t < 3000 ? requestAnimationFrame(f) : r(n); };
  requestAnimationFrame(f);
})"""
INFO = """() => ({
  canvas: !!document.querySelector('canvas'),
  text: document.body.innerText.slice(0, 200),
  gl: (() => {
    const c = document.createElement('canvas').getContext('webgl2');
    const e = c && c.getExtension('WEBGL_debug_renderer_info');
    return e ? c.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'n/a';
  })(),
})"""


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("usage: check.py <page.html> [screenshot-prefix]")
    file = Path(sys.argv[1]).resolve()
    out = sys.argv[2] if len(sys.argv) > 2 else None
    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True,
                                     args=["--enable-gpu", "--ignore-gpu-blocklist", "--use-angle=gl"])
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.on("console", lambda m: errors.append(f"{m.type}: {m.text[:200]}")
                if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {str(e)[:300]}"))
        page.goto(file.as_uri())
        page.wait_for_timeout(6000)
        frames = page.evaluate(COUNT_FRAMES)
        info = page.evaluate(INFO)
        if out:
            page.screenshot(path=f"{out}-a.png")
            page.wait_for_timeout(8000)
            page.screenshot(path=f"{out}-b.png")
        print(json.dumps({"file": file.name, "fps_rAF": round(frames / 3, 1), **info, "errors": errors[:8]}))
        browser.close()


if __name__ == "__main__":
    main()
