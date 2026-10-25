// Render a page in headless Chromium and print JSON {url, status, title, html} to stdout.
// Used by web_tools.py as a fallback when a plain HTTP fetch is blocked or needs JavaScript.
// Usage: node render.mjs <url> [timeout_ms]
import { createRequire } from 'module';

const require = createRequire(new URL('../playwright/package.json', import.meta.url));
const { chromium } = require('playwright-core');

const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36';
const url = process.argv[2];
const timeout = Number(process.argv[3] || 25000);

// Common cookie/consent buttons; clicking one usually reveals the real content.
const CONSENT = [
  'button:has-text("Accept all")', 'button:has-text("Accept All")', 'button:has-text("I agree")',
  'button:has-text("Agree")', 'button:has-text("Accept")', 'button:has-text("Allow all")',
  'button:has-text("Got it")', '#onetrust-accept-btn-handler', '[aria-label*="accept" i]',
];

const browser = await chromium.launch({ args: ['--disable-blink-features=AutomationControlled'] });
try {
  const ctx = await browser.newContext({ userAgent: UA, locale: 'en-US', viewport: { width: 1280, height: 900 } });
  await ctx.addInitScript(() => Object.defineProperty(navigator, 'webdriver', { get: () => undefined }));
  const page = await ctx.newPage();
  const resp = await page.goto(url, { waitUntil: 'domcontentloaded', timeout });
  await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => {});
  for (const sel of CONSENT) {
    const el = page.locator(sel).first();
    if (await el.isVisible().catch(() => false)) {
      await el.click({ timeout: 1500 }).catch(() => {});
      await page.waitForTimeout(800);
      break;
    }
  }
  process.stdout.write(JSON.stringify({
    url: page.url(),
    status: resp ? resp.status() : 0,
    title: await page.title(),
    html: await page.content(),
  }));
} catch (e) {
  process.stdout.write(JSON.stringify({ error: String(e.message || e).split('\n')[0] }));
} finally {
  await browser.close();
}
