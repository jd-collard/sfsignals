// Run against generated files only. All document and asset requests stay in memory.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const [, , site, screenshots] = process.argv;
assert(site, 'Usage: node tests/responsive.cjs <site-directory> [external-screenshot-directory]');
const root = fs.realpathSync(site);
const origin = 'https://sfsignals.com';
const missing = '/letters/unavailable/nested/page.html';
const views = [
  ['small', 320, 640],
  ['mobile', 375, 812],
  ['desktop', 1440, 900],
  ['200pct-reflow', 720, 450], // The CSS viewport at 200% zoom on a 1440 × 900 screen.
];

function inside(parent, file) {
  const relative = path.relative(parent, file);
  return relative !== '..' && !relative.startsWith('..' + path.sep) && !path.isAbsolute(relative);
}

if (screenshots) {
  const repo = fs.realpathSync(path.join(__dirname, '..'));
  assert(!inside(repo, path.resolve(screenshots)) && !inside(root, path.resolve(screenshots)),
    'Keep screenshots outside the checkout and site');
  fs.mkdirSync(screenshots, { recursive: true });
  assert(!inside(repo, fs.realpathSync(screenshots)) && !inside(root, fs.realpathSync(screenshots)),
    'Screenshot path resolves inside checkout or site');
}

function localFile(url) {
  assert.equal(url.origin, origin);
  const name = decodeURIComponent(url.pathname).replace(/\/$/, '/index.html');
  const file = path.join(root, name);
  assert(inside(root, file) && inside(root, fs.realpathSync(file)), name);
  assert(fs.statSync(file).isFile(), name);
  return file;
}

async function checkLanguage(page, pathname) {
  const french = pathname.startsWith('/fr/');
  assert.equal(await page.locator('html').getAttribute('lang'), french ? 'fr' : 'en');
  const counterpart = french ? pathname.slice(3) : '/fr' + pathname;
  if (!french && !fs.existsSync(path.join(root, counterpart, 'index.html'))) return;
  const lang = french ? 'en' : 'fr';
  const link = page.locator(`main a[hreflang="${lang}"][lang="${lang}"]:visible`);
  assert.equal(await link.count(), 1, 'Expected one language switch');
  assert.equal((await link.innerText()).trim(), french ? 'Read in English' : 'Lire en français');
  const preview = !(await page.locator('link[rel="canonical"]').count());
  const expected = preview ? path.posix.relative(pathname, counterpart + 'index.html') : counterpart;
  assert.equal(await link.getAttribute('href'), expected, 'Link should point to the same item');
}

async function checkPage(context, pathname, label, width, height) {
  const page = await context.newPage();
  const failures = [];
  try {
    await page.setViewportSize({ width, height });
    await page.route('**/*', async route => {
      const request = route.request();
      try {
        const url = new URL(request.url());
        assert.equal(request.method(), 'GET');
        assert.equal(url.origin, origin);
        const notFound = url.pathname === missing;
        const file = localFile(notFound ? new URL('/404.html', origin) : url);
        await route.fulfill({ path: file, status: notFound ? 404 : 200 });
      } catch (error) {
        failures.push(request.url() + ' — ' + error.message);
        await route.abort();
      }
    });
    const response = await page.goto(origin + pathname);
    assert.equal(response.status(), pathname === missing ? 404 : 200);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    assert.deepEqual(failures, []);
    assert.equal(await page.locator('form,input,iframe,script:not([type="application/ld+json"])').count(), 0);
    const metrics = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      images: Array.from(document.images).filter(img => !img.naturalWidth).map(img => img.src),
      fonts: Array.from(document.fonts).filter(font => font.status === 'error').map(font => font.family),
    }));
    assert(metrics.overflow <= 1, 'Horizontal overflow: ' + metrics.overflow + 'px');
    assert.deepEqual(metrics.images, []);
    assert.deepEqual(metrics.fonts, []);

    await checkLanguage(page, pathname);
    if (fs.existsSync(path.join(root, 'fr/privacy/index.html'))) {
      for (const label of ['Privacy', 'Confidentialité']) {
        const link = page.locator('footer').getByRole('link', { name: label, exact: true });
        assert(await link.isVisible(), 'Missing footer link: ' + label);
        const target = label === 'Privacy' ? '/privacy/' : '/fr/privacy/';
        assert.equal(localFile(new URL(await link.getAttribute('href'), page.url())), localFile(new URL(target, origin)));
      }
    }
    const links = await page.locator('a[href]:visible').evaluateAll(nodes => nodes.map(a => a.href));
    assert(links.length, 'No navigation links');
    if (pathname !== missing) assert(links.includes('https://www.jdcollard.com/'), 'Missing author link');
    if (pathname === missing) assert(links.includes(origin + '/'), 'Missing link back from nested 404');
    for (const href of links) {
      const url = new URL(href);
      if (url.origin === origin && url.pathname !== missing) localFile(url);
    }
    if (screenshots) {
      const slug = pathname === missing ? '404' : pathname.split('/').filter(Boolean).join('-') || 'home';
      await page.screenshot({ path: path.join(screenshots, slug + '-' + label + '.png'), fullPage: true });
    }

    // Test focus after real Tab presses. Do not follow external links.
    const seen = new Set();
    for (let i = 0; i < links.length; i++) {
      await page.keyboard.press('Tab');
      const focus = await page.evaluate(() => {
        const el = document.activeElement;
        const rect = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        return {
          index: Array.from(document.links).indexOf(el),
          href: el.href,
          inView: rect.width > 0 && rect.height > 0 && rect.top < innerHeight && rect.bottom > 0 &&
            rect.left < innerWidth && rect.right > 0 && style.visibility === 'visible' && +style.opacity > 0,
          ring: el.matches(':focus-visible') && parseFloat(style.outlineWidth) > 0 &&
            style.outlineStyle !== 'none' && style.outlineColor !== 'rgba(0, 0, 0, 0)',
        };
      });
      assert(focus.index >= 0 && !seen.has(focus.index), 'Tab skipped a link at step ' + (i + 1));
      assert(focus.inView && focus.ring, 'No visible keyboard focus on ' + focus.href);
      seen.add(focus.index);
    }
    assert.deepEqual(failures, []);
  } catch (error) {
    throw new Error(pathname + ' at ' + width + '×' + height + ': ' + error.message, { cause: error });
  } finally {
    await page.close();
  }
}

async function main() {
  const pages = ['/', missing];
  if (fs.existsSync(path.join(root, 'archive/index.html'))) pages.push('/archive/');
  for (const prefix of ['', '/fr']) {
    if (fs.existsSync(path.join(root, prefix, 'privacy/index.html'))) pages.push(prefix + '/privacy/');
    const letters = path.join(root, prefix, 'letters');
    if (fs.existsSync(letters)) {
      for (const slug of fs.readdirSync(letters).sort()) pages.push(prefix + '/letters/' + slug + '/');
    }
  }
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_EXECUTABLE_PATH || undefined,
    headless: true,
    args: ['--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND'],
  });
  try {
    const context = await browser.newContext({ javaScriptEnabled: false, serviceWorkers: 'block' });
    for (const view of views) {
      for (const pathname of pages) await checkPage(context, pathname, ...view);
      console.log('PASS', view[0], view[1] + '×' + view[2], pages.length, 'pages, scripts disabled');
    }
    console.log('200% tested as equivalent CSS viewport reflow, not native browser zoom.');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
