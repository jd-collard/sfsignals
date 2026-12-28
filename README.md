# SF Signals

One monthly letter in English and French by Jean-David Collard, PhD, on building with AI. The original notes stay on [JD’s site](https://www.jdcollard.com/). Kit handles subscriptions and email. This static site has no browser scripts, subscriber database, runtime API or delivery credentials.

## Local review

Use Python 3.10+ with the Europe/Paris time zone available. The generator and unit tests need only the standard library. Run from the checkout root.

```sh
python3 -B _sitegen/build.py preview
python3 -B -m unittest discover -s tests -p 'test_*.py'
git diff --check HEAD
```

Open the private preview at `.preview/index.html` from disk. Its relative links work on disk, except the custom 404 which intentionally uses root paths for nested URLs. Preview pages are marked noindex, carry a local status and omit CNAME and the sitemap. The signup link appears once the local URL and privacy approvals pass. This does not test the live Kit setup. Always keep preview and release trees out of Git.

For a bilingual notice awaiting approval, use a UTF-8 Markdown document outside this checkout. Give each language its own heading (`## English` and `## Français`), use `### ` for section headings and one paragraph per line. The following preview replaces the notice locally, always hides signup and never writes an approval. No other mode accepts the review file.

```sh
python3 -B _sitegen/build.py preview --review-notice /absolute/path/to/notice.md
```

With Node and Playwright installed, run the separate offline layout test below. It uses isolated headless Chromium and fulfills requests from local files without a server. Set `CHROMIUM_EXECUTABLE_PATH` if an existing Chromium shell is required. An optional second argument is a screenshot directory outside the checkout.

```sh
node tests/responsive.cjs .preview
python3 -B tests/browser/test_layout.py
```

The test exercises keyboard focus, navigation, fonts and local assets at 320, 375 and 1440 CSS pixels with JavaScript disabled. The 720 × 450 viewport models reflow at 200% on 1440 × 900. For a native zoom check, set the browser to 200% and tab through the same links.

## Before launch

Keep all drafts, private URLs, approvals correspondence and contact details outside this public repository. In `_sitegen/site.json`, record only decisions that the author has made. The build compares these exact values offline. It cannot verify a live URL or grant consent.

1. Once confirmed, set `canonical` to `https://sfsignals.com/`. Keep the existing root CNAME unchanged.
2. Open the public Kit landing page in a signed-out session. Confirm the form and shared mailing list with the author. Enter the exact destination in `kit.url`, the publicly checked address in `kit.verified_url` and the address approved by the author in `kit.approved_url`. They must match. Only a public HTTPS page under a creator subdomain of kit.com or ck.page, with one page slug and no query or fragment, is supported. Never use an editor or preview URL.
3. After explicit approval, put the two exact texts in `privacy.paragraphs` as an object with `en` and `fr` arrays in that order. Use plain text, with `## ` at the start of each section heading. Run `python3 -B _sitegen/build.py privacy-digest`. Only after checking the exact wording against the author's approval, record the printed value in `privacy.approved_sha256`. Any text change requires another review. The digest covers the compact UTF-8 JSON object, including both languages, headings and paragraph order. A missing translation or a change to either text disables signup and blocks release.
4. Before directing readers to Kit, check the page has one language choice, both privacy links and a working confirmation flow. Verify the actual tracking and consent settings, opt-out processing and retention practices against the published notice. A successful build only checks the local files. Live tests, account changes, DNS and publication need separate authorization.

## Add a web-approved letter

Use only text explicitly cleared for the public repository. Add a UTF-8 JSON file under `_sitegen/letters/`. Its fields are:

| Field | Content |
| --- | --- |
| `title`, `summary` | English plain text, unique to this letter. Used for the listing, search and sharing. |
| `paragraphs` | Non-empty array of plain-text paragraphs. HTML is escaped. |
| `fr` | Required object with its own `title`, `summary` and non-empty `paragraphs` in French. Both editions share the same date, notes and references. |
| `references` | Array of sources with `title`, public HTTPS `url` and the exact `verified_url` checked before publication. |
| `notes` | Same fields for published originals at `https://www.jdcollard.com/notes/<slug>/`. |

At least one confirmed source or note is required. Omit unused lists. Unconfirmed links and empty sections stay hidden. Check the URL outside an editor before recording it. Do not duplicate the full letter in another public archive.

Only the `letters` array in `_sitegen/site.json` controls publication. Add one entry per approved source in this shape, replacing all example values.

```json
{"file": "example.json", "slug": "example", "date": "2025-01-31"}
```

Use a path relative to the letters folder. No symlinks, absolute paths or parent traversal. Use lowercase ASCII letters, digits and single internal hyphens for the permanent slug. Enter the actual publication date in Paris. Future days are rejected. One entry produces `/letters/<slug>/` and `/fr/letters/<slug>/` together. The English archive links to the English version. Each issue links directly to the other language and has its own canonical URL. Issues sort by descending date and then ascending slug. The latest one appears on the home page. The archive exists only when at least one issue is listed.

For withdrawal, remove the entry and its public source file, rebuild and verify the home page, archive, both letter directories and sitemap. Removing a page does not erase Git history. Do not keep unpublished content in the checkout.

## Local Pages release

```sh
python3 -B _sitegen/build.py release
```

A successful run produces a fresh, self-contained `.release/` from the asset allowlist and approved content. The entire previous generated tree is replaced, including stale pages. A failure leaves the prior tree untouched. Never promote an older tree after a failed build. To test a successful release offline, the Python suite uses temporary checkouts with synthetic settings and issues.

After a successful build, run `node tests/responsive.cjs .release` and review the diff. The destination is GitHub Pages at the root of the custom domain. The current repository serves the root of main, which does not automatically run this generator. No deployment happens on build.

Only for a separately authorized deployment, work in a clean release branch. Compare the output against the root. Preserve the existing CNAME, assets, sources and configuration. Copy the generated top-level HTML, robots.txt, sitemap.xml, assets/signal.svg and the privacy, fr, archive and letters trees into their matching locations. Remove previously generated pages absent from the new output, including archive, letters and fr/letters when the last issue is removed. Preserve both privacy pages. Review every removal. Do not commit the hidden build directories. Verify the actual files intended for Pages using a clean export of the staged tree. The check regenerates the expected pages in memory, revalidates the current approvals and rejects missing files, altered pages or stale issues. It never writes to the checkout.

```sh
candidate=$(mktemp -d)
git checkout-index --all --prefix="$candidate/"
python3 -B "$candidate/_sitegen/build.py" check-pages
node tests/responsive.cjs "$candidate"
```

Stop on any failure. Confirm that the staged content has not changed before pushing. Keep source and test files excluded via `_config.yml`. Obtain explicit approval before pushing or integrating into main.

## Assets

Typography and portrait follow Jean-David Collard’s personal site. Font licenses are included in [assets/fonts/OFL.txt](assets/fonts/OFL.txt). The static three-lobed print is drawn by `_sitegen/artwork.py`. The share card is a local 1200 × 630 PNG.
