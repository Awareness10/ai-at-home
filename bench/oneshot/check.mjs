// node bench/oneshot/check.mjs <page.html> [screenshot-prefix]
// Loads the page in headless Chromium (Playwright from mcp/playwright) on the GPU via ANGLE/OpenGL and
// prints console errors, frames per second, the page text (HUD) and the GPU used. With a prefix, also
// saves two screenshots 8 s apart (<prefix>-a.png, -b.png). Don't use ANGLE's Vulkan backend: with
// NVIDIA it reports false shader errors for three.js Points + shadows.
import { createRequire } from 'module';
import path from 'path';
const require = createRequire(new URL('../../mcp/playwright/', import.meta.url));
const { chromium } = require('playwright');
const [page_arg, out] = process.argv.slice(2);
if (!page_arg) { console.error('usage: node check.mjs <page.html> [screenshot-prefix]'); process.exit(2); }
const file = path.resolve(page_arg);
const browser = await chromium.launch({ headless: true, args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=gl'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
const errors = [];
page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`${m.type()}: ${m.text().slice(0, 200)}`); });
page.on('pageerror', e => errors.push(`pageerror: ${String(e).slice(0, 300)}`));
await page.goto('file://' + file);
await page.waitForTimeout(6000);
const frames = await page.evaluate(() => new Promise(r => { let n = 0; const t = performance.now(); const f = () => { n++; performance.now() - t < 3000 ? requestAnimationFrame(f) : r(n); }; requestAnimationFrame(f); }));
const info = await page.evaluate(() => ({ canvas: !!document.querySelector('canvas'), text: document.body.innerText.slice(0, 200), gl: (() => { const c = document.createElement('canvas').getContext('webgl2'); const e = c && c.getExtension('WEBGL_debug_renderer_info'); return e ? c.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'n/a'; })() }));
if (out) {
  await page.screenshot({ path: `${out}-a.png` });
  await page.waitForTimeout(8000);
  await page.screenshot({ path: `${out}-b.png` });
}
console.log(JSON.stringify({ file: file.split('/').pop(), fps_rAF: +(frames / 3).toFixed(1), ...info, errors: errors.slice(0, 8) }));
await browser.close();
