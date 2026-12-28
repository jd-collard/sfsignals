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
from content import ORIGIN, approvals, editions, privacy_digest, read_json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = ("site.css", "mark.svg", "share.png", "jdc-pro.webp", "fonts/OFL.txt",
          "fonts/newsreader.woff2", "fonts/newsreader-italic.woff2",
          "fonts/ibm-plex-mono.woff2", "fonts/dm-sans.woff2")
MONTHS = "January February March April May June July August September October November December".split()
STAMP = "<!-- SF Signals generated site -->"


def template(name, **values):
    return Template((HERE / f"{name}.html").read_text(encoding="utf-8")).substitute(values)


def paragraphs(items):
    return "\n".join(f"<p>{escape(item)}</p>" for item in items)


def sources(heading, items):
    if not items:
        return ""
    rows = "".join(f'<li><a href="{escape(url)}">{escape(title)}</a></li>' for title, url in items)
    return f"<section><h2>{heading}</h2><ul>{rows}</ul></section>"


def dateline(issue):
    day = issue["day"]
    return f'<time datetime="{day}">{MONTHS[day.month-1]} {day.day}, {day.year}</time>'


def permalink(issue):
    return "/letters/" + issue["slug"] + "/"


def render(issues, kit, notice, missing, preview):
    pages = {}
    button = (f'<a class="subscribe" href="{escape(kit)}">Subscribe to SF Signals '
              '<span aria-hidden="true">↗</span></a>') if kit else ""
    status = ""
    if preview:
        reason = " Pending " + ", ".join(missing) + "." if missing else ""
        status = f'<p class="status">Private preview.{reason}</p>'

    def href(current, target):
        # The preview also opens from disk. A nested 404 always needs root paths.
        if not preview or current == "/404.html":
            return target
        return os.path.relpath(target + "index.html", current)

    def page(route, title, description, body, article=False):
        error = route == "/404.html"
        assets = "/assets" if error or not preview else os.path.relpath("/assets", route)
        canonical = ""
        if not preview and not error:
            canonical = (f'<link rel="canonical" href="{ORIGIN}{route}">\n'
                         f'  <meta property="og:url" content="{ORIGIN}{route}">')
        archive = ""
        if issues:
            archive = f'<a href="{href(route, "/archive/")}">Archive</a>'
        html = template("layout", title=escape(title), description=escape(description),
                        robots="noindex, nofollow" if preview or error else "index, follow",
                        canonical=canonical, type="article" if article else "website",
                        image=f"{assets}/share.png" if preview else f"{ORIGIN}/assets/share.png",
                        assets=assets, home=href(route, "/"), privacy=href(route, "/privacy/"),
                        archive=archive, body=body, status=status)
        filename = route[1:] if error else route[1:] + "index.html"
        pages[filename] = html + STAMP + "\n"

    def card(current, issue):
        return (f'<a class="story" href="{href(current, permalink(issue))}">'
                f'<div class="marker">{dateline(issue)}</div>'
                f'<div><h2>{escape(issue["title"])}</h2><p>{escape(issue["summary"])}</p></div>'
                '<span class="arrow" aria-hidden="true">→</span></a>')

    page("/", "SF Signals — Letters on building with AI.",
         "A monthly letter by Jean-David Collard, PhD, connecting AI research, "
         "software engineering and product management.",
         template("home", assets="assets" if preview else "/assets", subscribe=button,
                  latest=card("/", issues[0]) if issues else ""))
    if issues:
        page("/archive/", "Archive — SF Signals", "Read every published letter from SF Signals.",
             '<section class="page archive"><h1>Archive</h1>'
             + "\n".join(card("/archive/", issue) for issue in issues) + "</section>")
    for issue in issues:
        route = permalink(issue)
        page(route, issue["title"] + " — SF Signals", issue["summary"],
             template("letter", archive=href(route, "/archive/"), date=dateline(issue),
                      title=escape(issue["title"]), text=paragraphs(issue["paragraphs"]),
                      notes=sources("Full notes", issue["notes"]),
                      references=sources("Sources", issue["references"]), subscribe=button),
             article=True)

    page("/privacy/", "Privacy — SF Signals", "How SF Signals handles newsletter subscriptions.",
         '<section class="page reading"><h1>Privacy</h1>' +
         (paragraphs(notice) if notice else "<p>The privacy notice is pending approval. "
          "Subscriptions are disabled in this preview.</p>") + "</section>")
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


def build(mode):
    site = read_json(HERE / "site.json")
    if mode == "privacy-digest":
        print(privacy_digest(site["privacy"]["paragraphs"]))
        return
    preview = mode == "preview"
    kit, notice, missing = approvals(site)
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
    try:
        build(parser.parse_args().mode)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        sys.exit(f"SF Signals: {exc}")
