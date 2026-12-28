"""Build the SF Signals preview or a reviewed, self-contained Pages tree."""
import argparse
import os
import shutil
import sys
import tempfile
from html import escape
from pathlib import Path
from string import Template
from xml.etree import ElementTree as ET

from artwork import illustration
from content import ORIGIN, approvals, editions, privacy_digest, read_json, review_notice

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = ("site.css", "mark.svg", "share.png", "jdc-pro.webp", "fonts/OFL.txt",
          "fonts/newsreader.woff2", "fonts/newsreader-italic.woff2",
          "fonts/ibm-plex-mono.woff2", "fonts/dm-sans.woff2")
MONTHS = "January February March April May June July August September October November December".split()
MONTHS_FR = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
LABELS = {
    "en": dict(locale="en_US", skip="Skip to content", home_label="SF Signals home",
               frequency="Monthly letter", author_label="About the author", by="By",
               about="Entrepreneur with a research background in reinforcement learning, "
                     "multi-agent systems and game theory."),
    "fr": dict(locale="fr_FR", skip="Aller au contenu", home_label="Accueil de SF Signals",
               frequency="Lettre mensuelle", author_label="À propos de l’auteur", by="Par",
               about="Entrepreneur, j’ai mené des recherches en apprentissage par renforcement, "
                     "systèmes multi-agents et théorie des jeux."),
}
STAMP = "<!-- SF Signals generated site -->"


def template(name, **values):
    html = Template((HERE / f"{name}.html").read_text(encoding="utf-8")).substitute(values)
    # Optional blocks leave indentation on otherwise empty lines.
    return "\n".join(line if line.strip() else "" for line in html.split("\n"))


def paragraphs(items):
    return "\n".join(f"<p>{escape(item)}</p>" for item in items)


def sources(heading, items):
    if not items:
        return ""
    rows = "".join(f'<li><a href="{escape(url)}">{escape(title)}</a></li>' for title, url in items)
    return f"<section><h2>{heading}</h2><ul>{rows}</ul></section>"


def dateline(issue, lang="en"):
    day = issue["day"]
    date = f"{MONTHS[day.month-1]} {day.day}, {day.year}"
    if lang == "fr":
        date = f"{'1er' if day.day == 1 else day.day} {MONTHS_FR[day.month-1]} {day.year}"
    return f'<time datetime="{day}">{date}</time>'


def permalink(issue):
    return "/letters/" + issue["slug"] + "/"


def notice_html(blocks):
    return "\n".join(f"<h2>{escape(line[3:])}</h2>" if line.startswith("## ")
                     else f"<p>{escape(line)}</p>" for line in blocks)


def render(issues, kit, notice, missing, preview):
    pages = {}
    status = ""
    if preview:
        reason = " Pending " + ", ".join(missing) + "." if missing else ""
        status = f'<p class="status" lang="en">Private preview.{reason}</p>'

    def subscribe(lang):
        if not kit:
            return ""
        label = "S’abonner à SF Signals" if lang == "fr" else "Subscribe to SF Signals"
        return (f'<a class="subscribe" href="{escape(kit)}">{label} '
                '<span aria-hidden="true">↗</span></a>')

    def href(current, target):
        # The preview also opens from disk. A nested 404 always needs root paths.
        if not preview or current == "/404.html":
            return target
        return os.path.relpath(target + "index.html", current)

    def switch(route, pair, lang):
        alt, label = ("en", "Read in English") if lang == "fr" else ("fr", "Lire en français")
        return (f'<a class="back" lang="{alt}" hreflang="{alt}" '
                f'href="{href(route, pair[alt])}">{label}</a>')

    def page(route, title, description, body, *, lang="en", pair=None, article=False):
        error = route == "/404.html"
        assets = "/assets" if error or not preview else os.path.relpath("/assets", route)
        canonical = ""
        if not preview and not error:
            canonical = (f'<link rel="canonical" href="{ORIGIN}{route}">\n'
                         f'  <meta property="og:url" content="{ORIGIN}{route}">')
            if pair:
                for code, path in pair.items():
                    canonical += f'\n  <link rel="alternate" hreflang="{code}" href="{ORIGIN}{path}">'
        archive = ""
        if issues:
            archive = f'<a href="{href(route, "/archive/")}">Archive</a>'
        html = template("layout", title=escape(title), description=escape(description),
                        robots="noindex, nofollow" if preview or error else "index, follow",
                        canonical=canonical, type="article" if article else "website",
                        image=f"{assets}/share.png" if preview else f"{ORIGIN}/assets/share.png",
                        assets=assets, home=href(route, "/"), privacy=href(route, "/privacy/"),
                        privacy_fr=href(route, "/fr/privacy/"), lang=lang, **LABELS[lang],
                        archive=archive, body=body, status=status)
        filename = route[1:] if error else route[1:] + "index.html"
        pages[filename] = html + STAMP + "\n"

    def card(current, issue):
        copy = issue["en"]
        return (f'<a class="story" href="{href(current, permalink(issue))}">'
                f'<div class="marker">{dateline(issue)}</div>'
                f'<div><h2>{escape(copy["title"])}</h2><p>{escape(copy["summary"])}</p></div>'
                '<span class="arrow" aria-hidden="true">→</span></a>')

    page("/", "SF Signals — Letters on building with AI.",
         "A monthly letter by Jean-David Collard, PhD, connecting AI research, "
         "software engineering and product management.",
         template("home", assets="assets" if preview else "/assets", subscribe=subscribe("en"),
                  latest=card("/", issues[0]) if issues else ""))
    if issues:
        page("/archive/", "Archive — SF Signals", "Read every published letter from SF Signals.",
             '<section class="page archive"><h1>Archive</h1>'
             + "\n".join(card("/archive/", issue) for issue in issues) + "</section>")
    for issue in issues:
        pair = {"en": permalink(issue), "fr": "/fr" + permalink(issue)}
        for lang, route in pair.items():
            copy = issue[lang]
            fr = lang == "fr"
            page(route, copy["title"] + " — SF Signals", copy["summary"],
                 template("letter", archive=href(route, "/archive/"), date=dateline(issue, lang),
                          switch=switch(route, pair, lang), by=LABELS[lang]["by"],
                          all_letters="Toutes les lettres" if fr else "All letters",
                          title=escape(copy["title"]), text=paragraphs(copy["paragraphs"]),
                          notes=sources("Notes intégrales (en anglais)" if fr else "Full notes",
                                        issue["notes"]),
                          references=sources("Sources", issue["references"]), subscribe=subscribe(lang)),
                 lang=lang, pair=pair, article=True)

    pair = {"en": "/privacy/", "fr": "/fr/privacy/"}
    for lang, route in pair.items():
        fr = lang == "fr"
        title = "Confidentialité" if fr else "Privacy"
        description = ("Comment SF Signals utilise vos données pour la lettre mensuelle."
                       if fr else "How SF Signals handles newsletter subscriptions.")
        pending = ("Notice en cours de validation. Les inscriptions sont désactivées dans cet aperçu."
                   if fr else "The privacy notice is pending approval. Subscriptions are disabled in this preview.")
        body = notice_html(notice[lang]) if notice else f"<p>{pending}</p>"
        page(route, title + " — SF Signals", description,
             '<section class="page reading notice">' + switch(route, pair, lang)
             + f'<h1>{title}</h1>{body}</section>', lang=lang, pair=pair)

    page("/404.html", "Page not found — SF Signals", "This page could not be found.",
         '<section class="page reading"><div class="marker">404</div><h1>Page not found</h1>'
         '<a class="back" href="/">← Return to SF Signals</a></section>')
    return pages


def sitemap(pages):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for filename in sorted(pages):
        if filename.endswith("index.html"):
            route = "/" + filename.removesuffix("index.html")
            ET.SubElement(ET.SubElement(root, "url"), "loc").text = ORIGIN + route
    ET.indent(root)
    return ET.tostring(root, encoding="unicode") + "\n"


def install(output, files):
    """Replace only a previous generated tree. Failures leave the old site intact."""
    if output.is_symlink() or output.is_file():
        raise ValueError(f"Unsafe output {output}")
    if output.exists() and any(output.iterdir()):
        index = output / "index.html"
        if not index.is_file() or not index.read_bytes().endswith((STAMP + "\n").encode()):
            raise ValueError(f"Refusing to overwrite an unrelated directory: {output}")

    with tempfile.TemporaryDirectory(prefix=".sfs-", dir=output.parent) as temp:
        stage, backup = Path(temp) / "new", Path(temp) / "previous"
        for name, data in files.items():
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        if output.exists():
            output.rename(backup)
        try:
            stage.rename(output)
        except OSError:
            if backup.exists():
                backup.rename(output)
            raise


def check_pages(files):
    """Compare a clean Pages checkout with a fresh render, never a cached release."""
    problems = []
    for name, content in sorted(files.items()):
        path = ROOT / name
        expected = content if isinstance(content, bytes) else content.encode("utf-8")
        if not path.is_file() or path.resolve() != path:
            problems.append(f"missing or unsafe {name}")
        elif path.read_bytes() != expected:
            problems.append(f"out of date {name}")

    # Check only the public surface. Source, tests and private build trees are excluded.
    for entry in ROOT.iterdir():
        if entry.name.startswith((".", "_")) or entry.name in {"tests", "README.md", "AGENTS.md"}:
            continue
        paths = entry.rglob("*") if entry.is_dir() and not entry.is_symlink() else [entry]
        for path in paths:
            name = path.relative_to(ROOT).as_posix()
            if path.is_symlink() or (path.is_file() and name not in files):
                problems.append(f"unexpected {name}")
    if problems:
        raise ValueError("Pages root mismatch. " + ", ".join(sorted(problems)))
    print(f"Pages root matches the approved build ({len(files)} files)")


def build(mode, review=None):
    if review and mode != "preview":
        raise ValueError("--review-notice is for preview only")
    site = read_json(HERE / "site.json")
    if mode == "privacy-digest":
        print(privacy_digest(site["privacy"]["paragraphs"]))
        return
    preview = mode == "preview"
    kit, notice, missing = approvals(site)
    if review:
        kit, notice = None, review_notice(review)
        if "approved privacy notice" not in missing:
            missing.append("approved privacy notice")
    if missing and not preview:
        raise ValueError("Release blocked. Missing " + ", ".join(missing))
    issues = editions(HERE / "letters", site["letters"])
    files = render(issues, kit, notice, missing, preview)
    if preview:
        files["robots.txt"] = "User-agent: *\nDisallow: /\n"
    else:
        cname = (ROOT / "CNAME").read_bytes()
        if cname.strip() != b"sfsignals.com":
            raise ValueError("CNAME must match sfsignals.com")
        files["CNAME"] = cname
        files["robots.txt"] = f"User-agent: *\nAllow: /\nSitemap: {ORIGIN}/sitemap.xml\n"
        files["sitemap.xml"] = sitemap(files)
    for name in ASSETS:
        asset = ROOT / "assets" / name
        if asset.resolve() != asset:
            raise ValueError(f"Unexpected symlink for asset {name}")
        files["assets/" + name] = asset.read_bytes()
    files["assets/signal.svg"] = illustration()
    if mode == "check-pages":
        check_pages(files)
        return
    output = ROOT / ("." + mode)
    install(output, files)
    print(f"{mode}: {len(issues)} letter(s) — {output / 'index.html'}")
    if missing:
        print("Pending " + ", ".join(missing))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["preview", "release", "check-pages", "privacy-digest"])
    parser.add_argument("--review-notice", type=Path, help="Private bilingual Markdown, preview only")
    args = parser.parse_args()
    try:
        build(args.mode, args.review_notice)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        sys.exit(f"SF Signals: {exc}")
