"""Build the SF Signals preview or a reviewed, self-contained Pages tree."""
import argparse
import os
import sys
import tempfile
from html import escape
from pathlib import Path
from string import Template
from xml.etree import ElementTree as ET

from content import ORIGIN, approvals, editions, privacy_digest, read_json, review_notice

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = ("site.css", "mark.svg", "share.png", "share-fr.png", "jdc-pro.webp", "fonts/OFL.txt",
          "fonts/newsreader.woff2", "fonts/newsreader-italic.woff2",
          "fonts/ibm-plex-mono.woff2", "fonts/dm-sans.woff2")
MONTHS = "January February March April May June July August September October November December".split()
MONTHS_FR = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def localized(route):
    return {"en": route, "fr": "/fr" + route}


HOMES = localized("/")
ARCHIVES = localized("/archive/")
PRIVACY = localized("/privacy/")
LABELS = {
    "en": dict(
        locale="en_US", skip="Skip to content", home_label="SF Signals home",
        language="Language", language_name="English", frequency="Monthly letter",
        author_label="About the author", by="By",
        about="I’m an entrepreneur and I conduct research on reinforcement learning, "
              "multi-agent systems and game theory.",
        share_alt="SF Signals. Letters on building with AI. By Jean-David Collard, PhD.",
        home_title="SF Signals — Letters on building with AI.",
        home_description="A monthly letter by Jean-David Collard, PhD, connecting AI research, "
                         "software engineering and product management.",
        heading="Letters on <em>building with AI.</em>",
        intro=(
            "Once a month, I connect ideas from AI research, software engineering and product "
            "management. I share what I’ve learned, what I think comes next and the sources worth your time.",
        ),
        subscribe_label="Subscribe",
        archive_label="Archive", archive_description="Read every published letter from SF Signals.",
        all_letters="All letters", notes_label="Full notes",
        privacy_label="Privacy", privacy_description="How SF Signals handles newsletter subscriptions.",
        pending_notice="The privacy notice is pending approval. Subscriptions are disabled in this preview.",
        preview="Private preview.", domain_pending="Site domain pending confirmation.",
        privacy_pending="Privacy notice pending approval.",
        kit_pending="The English signup page still needs verification or approval.",
    ),
    "fr": dict(
        locale="fr_FR", skip="Aller au contenu", home_label="Accueil de SF Signals",
        language="Langue", language_name="Français", frequency="Lettre mensuelle",
        author_label="À propos de l’auteur", by="Par",
        about="Je suis entrepreneur et je mène des recherches sur l’apprentissage par renforcement, "
              "les systèmes multi-agents et la théorie des jeux.",
        share_alt="SF Signals. Construire avec l’IA. Par Jean-David Collard, PhD.",
        home_title="SF Signals — Construire avec l’IA",
        home_description="Une lettre mensuelle de Jean-David Collard, PhD, qui fait le lien entre "
                         "la recherche en IA, le développement logiciel et la gestion de produit.",
        heading="Construire <em>avec l’IA</em>",
        intro=(
            "Chaque mois, je vous écris pour faire le lien entre la recherche en IA, "
            "le développement logiciel et la gestion de produit.",
            "Je partage avec vous ce que j’apprends, les évolutions que j’entrevois "
            "et les sources qui valent le détour.",
        ),
        subscribe_label="Je m’abonne",
        archive_label="Archives", archive_description="Retrouvez toutes les lettres de SF Signals.",
        all_letters="Toutes les lettres", notes_label="Notes intégrales (en anglais)",
        privacy_label="Confidentialité",
        privacy_description="Comment SF Signals gère les inscriptions à la lettre mensuelle.",
        pending_notice="Notice en cours de validation. Les inscriptions sont désactivées dans cet aperçu.",
        preview="Aperçu privé.", domain_pending="Domaine du site à confirmer.",
        privacy_pending="Notice de confidentialité à valider.",
        kit_pending="La page d’inscription en français reste à vérifier ou à approuver.",
    ),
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


def dateline(issue, lang):
    day = issue["day"]
    date = f"{MONTHS[day.month-1]} {day.day}, {day.year}"
    if lang == "fr":
        date = f"{'1er' if day.day == 1 else day.day} {MONTHS_FR[day.month-1]} {day.year}"
    return f'<time datetime="{day}">{date}</time>'


def permalink(issue):
    return localized("/letters/" + issue["slug"] + "/")


def notice_html(blocks):
    return "\n".join(f"<h2>{escape(line[3:])}</h2>" if line.startswith("## ")
                     else f"<p>{escape(line)}</p>" for line in blocks)


def render(issues, kit, notice, missing, preview):
    pages = {}

    def status(lang):
        if not preview:
            return ""
        labels = LABELS[lang]
        messages = [labels["preview"]]
        for key in ("domain", "privacy", lang):
            if key in missing:
                messages.append(labels["kit_pending" if key == lang else key + "_pending"])
        return f'<p class="status">{" ".join(messages)}</p>'

    def subscribe(lang):
        if lang not in kit:
            return ""
        return (f'<a class="subscribe" href="{escape(kit[lang])}">{LABELS[lang]["subscribe_label"]} '
                '<span aria-hidden="true">↗</span></a>')

    def href(current, target):
        # The preview also opens from disk. A nested 404 always needs root paths.
        if not preview or current == "/404.html":
            return target
        return os.path.relpath(target + "index.html", current)

    def assets_for(route):
        return "/assets" if route == "/404.html" or not preview else os.path.relpath("/assets", route)

    def switch(pair, lang):
        choices = []
        for code, path in pair.items():
            label = LABELS[code]["language_name"]
            if code == lang:
                choices.append(f'<span lang="{code}" aria-current="page">{code.upper()}</span>')
            else:
                choices.append(f'<a lang="{code}" aria-label="{label}" hreflang="{code}" '
                               f'href="{href(pair[lang], path)}">{code.upper()}</a>')
        return f'<nav class="languages" aria-label="{LABELS[lang]["language"]}">{"".join(choices)}</nav>'

    def page(pair, lang, title, description, body, *, article=False):
        error = pair is None
        route = "/404.html" if error else pair[lang]
        assets = assets_for(route)
        canonical = ""
        if not preview and not error:
            canonical = (f'<link rel="canonical" href="{ORIGIN}{route}">\n'
                         f'  <meta property="og:url" content="{ORIGIN}{route}">')
            for code, path in pair.items():
                canonical += f'\n  <link rel="alternate" hreflang="{code}" href="{ORIGIN}{path}">'
        archive = ""
        if issues:
            archive = f'<a href="{href(route, ARCHIVES[lang])}">{LABELS[lang]["archive_label"]}</a>'
        card_name = "share-fr.png" if lang == "fr" else "share.png"
        author_photo = "" if route in HOMES.values() else (
            f'<img width="84" height="84" alt="" src="{assets}/jdc-pro.webp">'
        )
        html = template("layout", author_photo=author_photo, title=escape(title), description=escape(description),
                        robots="noindex, nofollow" if preview or error else "index, follow",
                        canonical=canonical, type="article" if article else "website",
                        image=f"{assets}/{card_name}" if preview else f"{ORIGIN}/assets/{card_name}",
                        assets=assets, home=href(route, HOMES[lang]), privacy=href(route, PRIVACY[lang]),
                        lang=lang, switch="" if error else switch(pair, lang), **LABELS[lang],
                        archive=archive, body=body, status=status(lang))
        filename = route[1:] if error else route[1:] + "index.html"
        pages[filename] = html + STAMP + "\n"

    def card(current, issue, lang):
        copy = issue[lang]
        return (f'<a class="story" href="{href(current, permalink(issue)[lang])}">'
                f'<div class="marker">{dateline(issue, lang)}</div>'
                f'<div><h2>{escape(copy["title"])}</h2><p>{escape(copy["summary"])}</p></div>'
                '<span class="arrow" aria-hidden="true">→</span></a>')

    for lang, home in HOMES.items():
        labels = LABELS[lang]
        archive = ARCHIVES[lang]
        intro = "\n    ".join(f'<p class="description">{escape(text)}</p>' for text in labels["intro"])
        page(HOMES, lang, labels["home_title"], labels["home_description"],
             template("home", assets=assets_for(home), heading=labels["heading"], intro=intro,
                      subscribe=subscribe(lang), latest=card(home, issues[0], lang) if issues else ""))
        if issues:
            title = labels["archive_label"]
            page(ARCHIVES, lang, title + " — SF Signals", labels["archive_description"],
                 f'<section class="page archive"><h1>{title}</h1>'
                 + "\n".join(card(archive, issue, lang) for issue in issues) + "</section>")
        for issue in issues:
            pair = permalink(issue)
            copy = issue[lang]
            page(pair, lang, copy["title"] + " — SF Signals", copy["summary"],
                 template("letter", archive=href(pair[lang], archive), date=dateline(issue, lang),
                          by=labels["by"], all_letters=labels["all_letters"],
                          title=escape(copy["title"]), text=paragraphs(copy["paragraphs"]),
                          notes=sources(labels["notes_label"], issue["notes"]),
                          references=sources("Sources", issue["references"]), subscribe=subscribe(lang)),
                 article=True)

        title = labels["privacy_label"]
        body = notice_html(notice[lang]) if notice else f'<p>{labels["pending_notice"]}</p>'
        page(PRIVACY, lang, title + " — SF Signals", labels["privacy_description"],
             f'<section class="page reading notice"><h1>{title}</h1>{body}</section>')

    page(None, "en", "Page not found — SF Signals", "This page could not be found.",
         '<section class="page reading"><div class="marker">404</div><h1>Page not found</h1>'
         '<div class="reading-nav"><a class="back" lang="en" href="/">← Return to SF Signals</a>'
         '<a class="back" lang="fr" href="/fr/">← Accueil en français</a></div></section>')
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
    cname_path = ROOT / "CNAME"
    cname = cname_path.read_bytes() if cname_path.is_file() else b""
    kit, notice, missing = approvals(site, cname)
    if review:
        kit, notice = {}, review_notice(review)
        missing["privacy"] = "approved privacy notice"
    if missing and not preview:
        raise ValueError("Release blocked. Missing " + ", ".join(missing.values()))
    issues = editions(HERE / "letters", site["letters"])
    files = render(issues, kit, notice, missing, preview)
    if preview:
        files["robots.txt"] = "User-agent: *\nDisallow: /\n"
    else:
        files["CNAME"] = cname
        files["robots.txt"] = f"User-agent: *\nAllow: /\nSitemap: {ORIGIN}/sitemap.xml\n"
        files["sitemap.xml"] = sitemap(files)
    # The previous public home page may still be cached. Keep its asset URL
    # available on Pages without requesting the illustration on the new site.
    for name in (ASSETS if preview else ASSETS + ("signal.svg",)):
        asset = ROOT / "assets" / name
        if asset.resolve() != asset:
            raise ValueError(f"Unexpected symlink for asset {name}")
        files["assets/" + name] = asset.read_bytes()
    if mode == "check-pages":
        check_pages(files)
        return
    output = ROOT / ("." + mode)
    install(output, files)
    print(f"{mode}: {len(issues)} letter(s) — {output / 'index.html'}")
    if missing:
        print("Pending " + ", ".join(missing.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["preview", "release", "check-pages", "privacy-digest"])
    parser.add_argument("--review-notice", type=Path, help="Private bilingual Markdown, preview only")
    args = parser.parse_args()
    try:
        build(args.mode, args.review_notice)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        sys.exit(f"SF Signals: {exc}")
