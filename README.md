# SF Signals

One monthly letter in English and French by Jean-David Collard, PhD, on building with AI. The original notes stay on [JD’s site](https://www.jdcollard.com/). Kit handles subscriptions and email. This static site has no browser scripts, subscriber database, runtime API or delivery credentials.

English is the source for the French edition. Preserve its meaning and scope in natural French. The monthly label already identifies the format, so the French headline is **Construire avec l’IA**. Check the headline, introduction, metadata, sharing card and Kit form side by side. Keep the two French paragraphs separate and the English introduction in a single paragraph. Sources can include videos and other media as well as articles.

## Local review

Use Python 3.10+ with the Europe/Paris time zone available. The generator and unit tests need only the standard library. Run from the checkout root.

```sh
python3 -B _sitegen/build.py preview
python3 -B -m unittest discover -s tests -p 'test_*.py'
git diff --check HEAD
```

Open `.preview/index.html` in English or `.preview/fr/index.html` in French. EN and FR always identify the same page in the two editions. Only the other language is a link. The logo, archive, latest letter and privacy link stay within the current edition. The English social card is `assets/share.png` and the French one is `assets/share-fr.png`. Both are 1200 × 630 pixels. There is no language detection, redirect or stored preference. The shared 404 links back to both home pages with root paths so it works even at nested URLs. Other preview links and assets work from disk.

With the verified Kit pages configured, each home has one signup link. **Subscribe** opens [the English form](https://sf-signals.kit.com/subscribe) and **Je m’abonne** opens [the French form](https://sf-signals.kit.com/inscription). These links leave the offline preview. Inspect the form and its privacy link without submitting an email address.

Private previews use noindex, omit CNAME and the sitemap and explain missing approvals in each language. An unavailable Kit destination hides only that edition’s signup links. A domain or notice problem hides both. A working preview does not test Kit. Keep both generated trees out of Git.

For a bilingual notice awaiting approval, use a UTF-8 Markdown document outside this checkout. Give each language its own heading (`## English` and `## Français`), use `### ` for section headings and one paragraph per line. The following preview replaces the notice locally, always hides signup and never writes an approval. No other mode accepts the review file.

```sh
python3 -B _sitegen/build.py preview --review-notice /absolute/path/to/notice.md
```

With Node and Playwright installed, run the separate offline layout test below. It uses isolated headless Chromium and fulfills requests from local files without a server. Set `CHROMIUM_EXECUTABLE_PATH` if an existing Chromium shell is required. An optional second argument is a screenshot directory outside the checkout.

```sh
node tests/responsive.cjs .preview
python3 -B tests/browser/test_layout.py
```

The test reads the checkout’s `_sitegen/site.json` to require both languages for every expected page. It exercises keyboard focus, navigation, fonts and local assets at 320, 375 and 1440 CSS pixels with JavaScript disabled. The 720 × 450 viewport models reflow at 200% on 1440 × 900. For a native zoom check, set the browser to 200% and tab through the same links.

The Python browser test checks the configured preview. It also exercises disposable copies in both preview and release modes. With zero, two and then zero issues again, expect 5, 11 and 5 HTML files including one 404. The corresponding release sitemaps contain 4, 10 and 4 URLs. Public verification is simulated only inside these copies.

## Before launch

Keep all drafts, private URLs, approvals correspondence and contact details outside this public repository. In `_sitegen/site.json`, record only decisions that the author has made. The build compares these exact values offline. It cannot verify a live URL or grant consent.

1. Keep `canonical` at `https://sfsignals.com/` and preserve the matching root CNAME.
2. Keep the two Kit destinations separate within one audience. English uses `kit.en` and `https://sf-signals.kit.com/subscribe`. French uses `kit.fr` and `https://sf-signals.kit.com/inscription`. In each record, `url` is the intended destination, `approved_url` is the address approved by the author and `verified_url` is the address actually checked in a signed-out session. Leave unverified values null. The three values must match the exact address for that language, which is independently fixed in `_sitegen/content.py`. Missing, private, duplicate or swapped destinations block both `release` and `check-pages`. Never enter editor or preview links.
3. After explicit approval, put the two exact texts in `privacy.paragraphs` as an object with `en` and `fr` arrays in that order. Use plain text, with `## ` at the start of each section heading. Run `python3 -B _sitegen/build.py privacy-digest`. Only after checking the exact wording against the author's approval, record the printed value in `privacy.approved_sha256`. Any text change requires another review. The digest covers the compact UTF-8 JSON object, including both languages, headings and paragraph order. A missing translation or a change to either text disables signup and blocks release.
4. Get separate authorization before publishing forms, running live tests, changing account settings, sending email or deploying. Back up the current English page and confirmation settings privately. Verify HTTPS and both notices. On authorized launch, check French first and then English, including the updated content of the existing English URL. Check one email field, an explicit edition, the local privacy link, the thank-you page and native double opt-in in the right language. Verify tracking, consent, opt-out processing and retention practices against the published notice. If a check fails, keep the current site live and ask the author before restoring any public settings.

For each issue send at most one edition per confirmed, active address. Include only unambiguous choices from a single edition page or a verified change requested through the author. Do not infer the language from old tags or historical bilingual signups. Exclude unresolved, missing and conflicting choices and anyone already sent that issue in either language. Never reactivate an unsubscribed address. Stop if these conditions cannot be verified in Kit. The site has no subscriber or sending logic.

## Add a web-approved letter

Use only text explicitly cleared for the public repository. Add a UTF-8 JSON file under `_sitegen/letters/`. Its fields are:

| Field | Content |
| --- | --- |
| `title`, `summary` | English plain text, unique to this letter. Used for the listing, search and sharing. |
| `paragraphs` | Non-empty array of plain-text paragraphs. HTML is escaped. |
| `fr` | Required object with its own `title`, `summary` and non-empty `paragraphs` in French. Both editions share the same date, notes and references. |
| `references` | Array of sources with `title`, public HTTPS `url` and the exact `verified_url` checked before publication. Reserve `sf-signals.kit.com` for the signup button. |
| `notes` | Same fields for published originals at `https://www.jdcollard.com/notes/<slug>/`. |

At least one confirmed source or note is required. Omit unused lists. Unconfirmed links and empty sections stay hidden. Check the URL outside an editor before recording it. Do not duplicate the full letter in another public archive.

Only the `letters` array in `_sitegen/site.json` controls publication. Add one entry per approved source in this shape, replacing all example values.

```json
{"file": "example.json", "slug": "example", "date": "2025-01-31"}
```

Use a path relative to the letters folder. No symlinks, absolute paths or parent traversal. Use lowercase ASCII letters, digits and single internal hyphens for the permanent slug. Enter the actual publication date in Paris. Future days are rejected. One entry produces `/letters/<slug>/` and `/fr/letters/<slug>/` together. Each edition has its own canonical URL, reciprocal language links and a self-reference. Issues sort by descending date and then ascending slug. Both home pages show the latest issue in their own language. The paired archives at `/archive/` and `/fr/archive/` appear only when at least one issue is listed. Links to original notes stay unchanged and French pages identify them as English.

For withdrawal, remove the entry and its public source file, rebuild and verify both home pages, archives, letter directories and the sitemap. With no issues left, there should be no cards, archive links, archive files or letter pages in either language. Removing a page does not erase Git history. Do not keep unpublished content in the checkout.

## Local Pages release

```sh
python3 -B _sitegen/build.py release
```

A successful run produces a fresh, self-contained `.release/` from the asset allowlist and approved content. The entire previous generated tree is replaced, including stale pages. A failure leaves the prior tree untouched. Never promote an older tree after a failed build. To test a successful release offline, the Python suite uses temporary checkouts with synthetic settings and issues.

After a successful build, run `node tests/responsive.cjs .release` and review the diff. The destination is GitHub Pages at the root of the custom domain. The current repository serves the root of main, which does not automatically run this generator. No deployment happens on build.

Only for a separately authorized deployment, work in a clean release branch. Compare the output against the root. Preserve the existing CNAME, assets, sources and configuration. Copy the generated top-level HTML, robots.txt, sitemap.xml and the privacy, fr, archive and letters trees into their matching locations. Keep the existing `assets/signal.svg` URL available to cached copies of the original site. The new pages do not reference it and the preview omits the file. The bilingual layout uses `site.css?v=2` to avoid loading the previous stylesheet from cache. Remove previously generated pages absent from the new output, including archive, fr/archive, letters and fr/letters when the last issue is removed. Preserve both home pages and both privacy pages. Review every removal. Do not commit the hidden build directories. Verify the actual files intended for Pages using a clean export of the staged tree. The check regenerates the expected pages in memory, revalidates the current approvals and rejects missing files, altered pages or stale issues. It never writes to the checkout.

```sh
candidate=$(mktemp -d)
git checkout-index --all --prefix="$candidate/"
python3 -B "$candidate/_sitegen/build.py" check-pages
node tests/responsive.cjs "$candidate"
```

Stop on any failure. Confirm that the staged content has not changed before pushing. Keep source and test files excluded via `_config.yml`. Obtain explicit approval before pushing or integrating into main.

## Assets

Typography and portrait follow Jean-David Collard’s personal site. Font licenses are included in [assets/fonts/OFL.txt](assets/fonts/OFL.txt). Both home pages use the same circular JDC Pro portrait as the personal site. On wide screens it sits between the headline and introduction. At narrower widths it sits next to the headline, above the introduction. Check that the portrait appears once per page, in the author section on inner pages. Both local 1200 × 630 PNG share cards use that portrait.
