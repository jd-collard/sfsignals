// Run against generated files only. All document and asset requests stay in memory.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const [, , site, screenshots] = process.argv;
assert(site, 'Usage: node tests/responsive.cjs <site-directory> [external-screenshot-directory]');
const root = fs.realpathSync(site);
// Count against the source manifest, never the pages that happened to be emitted.
const checkout = fs.existsSync(path.join(root, '_sitegen/site.json')) ? root : path.dirname(root);
const manifest = JSON.parse(fs.readFileSync(path.join(checkout, '_sitegen/site.json'), 'utf8'));
const slugs = manifest.letters.sort((a, b) => b.date.localeCompare(a.date) ||
  (a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0)).map(issue => issue.slug);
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
  const lang = french ? 'fr' : 'en';
  const prefix = french ? '/fr' : '';
  assert.equal(await page.locator('html').getAttribute('lang'), lang);
  const localTarget = async (link, expected) => {
    assert(await link.isVisible(), 'Missing visible link to ' + expected);
    const href = await link.getAttribute('href');
    assert.equal(localFile(new URL(href, page.url())), localFile(new URL(expected, origin)));
  };

  if (pathname === missing) {
    await localTarget(page.locator('main a[lang="en"]'), '/');
    await localTarget(page.locator('main a[lang="fr"]'), '/fr/');
    return;
  }

  const nav = page.locator('header nav.languages');
  assert.equal(await nav.locator('a').count(), 1);
  assert.equal(await page.locator('a[hreflang]').count(), 1);
  const current = nav.locator('span[aria-current="page"]');
  assert(await current.isVisible());
  assert.equal(await current.innerText(), lang.toUpperCase());
  assert.equal(await current.evaluate(el => el.tabIndex), -1);
  const alt = french ? 'en' : 'fr';
  const counterpart = french ? pathname.slice(3) : '/fr' + pathname;
  const link = nav.getByRole('link', { name: french ? 'English' : 'Français', exact: true });
  await localTarget(link, counterpart);
  assert.equal(await link.innerText(), alt.toUpperCase());
  assert.equal(await link.getAttribute('lang'), alt);
  assert.equal(await link.getAttribute('hreflang'), alt);
  const preview = !(await page.locator('link[rel="canonical"]').count());
  const expected = preview ? path.posix.relative(pathname, counterpart + 'index.html') : counterpart;
  assert.equal(await link.getAttribute('href'), expected);

  assert(await page.locator('header .freq').isVisible(), 'Missing monthly frequency');
  await localTarget(page.locator('header .logo'), prefix + '/');
  const footer = page.locator('footer');
  assert.equal(await footer.locator('a:not([href^="https://"])').count(), 1);
  await localTarget(footer.getByRole('link', { name: french ? 'Confidentialité' : 'Privacy' }),
    prefix + '/privacy/');

  const archive = page.locator('header .links a');
  if (slugs.length) await localTarget(archive, prefix + '/archive/');
  else assert.equal(await archive.count(), 0);

  const route = pathname.slice(prefix.length);
  const portrait = page.locator('img[src$="/jdc-pro.webp"]');
  assert.equal(await portrait.count(), 1);
  assert(await portrait.isVisible());
  if (route === '/') {
    const heroPhoto = page.locator('.hero img.portrait');
    assert.equal(await heroPhoto.getAttribute('alt'), 'Jean-David Collard');
    const box = await heroPhoto.boundingBox();
    assert(box && box.width > 60 && Math.abs(box.height - box.width) < 1);
    assert(await heroPhoto.evaluate(img => getComputedStyle(img).objectFit === 'cover'
      && getComputedStyle(img).borderRadius === '50%'));
    assert.equal(await page.locator('.profile img').count(), 0);
  } else {
    assert(await page.locator('.profile img').isVisible());
  }
  const cards = page.locator('a.story');
  const expectedCards = route === '/' ? slugs.slice(0, 1) : route === '/archive/' ? slugs : [];
  assert.equal(await cards.count(), expectedCards.length);
  for (const [i, slug] of expectedCards.entries()) {
    await localTarget(cards.nth(i), prefix + '/letters/' + slug + '/');
  }
  if (route.startsWith('/letters/')) {
    await localTarget(page.locator('main a.back'), prefix + '/archive/');
  }
  const action = page.locator('a.subscribe');
  if ((route === '/' || route.startsWith('/letters/')) && (!preview || await action.count())) {
    assert.equal(await action.count(), 1);
    assert(await action.isVisible());
    const name = french ? 'Je m’abonne' : 'Subscribe';
    assert(await action.and(page.getByRole('link', { name, exact: true })).isVisible());
    assert.equal(await action.getAttribute('href'),
      'https://sf-signals.kit.com/' + (french ? 'inscription' : 'subscribe'));
  } else {
    assert.equal(await action.count(), 0);
  }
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
    // A cached English homepage can still reference the old illustration.
    if (pathname === '/' && fs.existsSync(path.join(root, 'assets/signal.svg'))) {
      const overflow = await page.locator('.hero').evaluate(async hero => {
        const intro = hero.querySelector('.intro');
        intro.prepend(hero.querySelector('h1'));
        const art = new Image(420, 398);
        art.className = 'art';
        art.src = '/assets/signal.svg';
        hero.replaceChildren(intro, art);
        await art.decode();
        return document.documentElement.scrollWidth - document.documentElement.clientWidth;
      });
      assert.equal(overflow, 0, 'Cached homepage overflows with the current stylesheet');
    }
    assert.deepEqual(failures, []);
  } catch (error) {
    throw new Error(pathname + ' at ' + width + '×' + height + ': ' + error.message, { cause: error });
  } finally {
    await page.close();
  }
}

async function main() {
  const pages = [missing];
  for (const prefix of ['', '/fr']) {
    pages.push(prefix + '/', prefix + '/privacy/');
    const archive = prefix + '/archive/';
    assert.equal(fs.existsSync(path.join(root, archive, 'index.html')), slugs.length > 0, archive);
    if (slugs.length) pages.push(archive);
    const letters = path.join(root, prefix, 'letters');
    assert.deepEqual(fs.existsSync(letters) ? fs.readdirSync(letters).sort() : [], [...slugs].sort());
    for (const slug of slugs) pages.push(prefix + '/letters/' + slug + '/');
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
