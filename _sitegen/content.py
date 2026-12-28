"""Read the public allowlist. No crawling, credentials or live API calls."""
import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ORIGIN = "https://sfsignals.com"
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Fixed independently of the manifest so even a pair of swapped approvals fails.
KIT_URLS = {
    "en": "https://sf-signals.kit.com/subscribe",
    "fr": "https://sf-signals.kit.com/inscription",
}


def read_json(path):
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"{path}: duplicate key {key}")
            obj[key] = value
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected non-empty text")
    return value


def privacy_digest(paragraphs):
    payload = json.dumps(paragraphs, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def complete_notice(paragraphs):
    if not isinstance(paragraphs, dict) or set(paragraphs) != {"en", "fr"}:
        return False
    for blocks in paragraphs.values():
        if not isinstance(blocks, list) or not blocks:
            return False
        for block in blocks:
            if not isinstance(block, str) or not block.removeprefix("## ").strip():
                return False
        if not any(not block.startswith("## ") for block in blocks):
            return False
    return True


def review_notice(path):
    """Read only a two-language review document, never a site config or admin URL."""
    path = path.resolve(strict=True)
    if path.is_relative_to(Path(__file__).resolve().parents[1]) or path.suffix != ".md":
        raise ValueError("Keep the private Markdown notice outside the checkout")
    languages = {"## English": "en", "## Français": "fr"}
    notice = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or (not notice and line.startswith("# ")):
            continue
        if line in languages:
            current = languages[line]
            if current in notice:
                raise ValueError("Repeated privacy language")
            notice[current] = []
        elif current is None or (line.startswith("#") and not line.startswith("### ")):
            raise ValueError("Unexpected privacy heading")
        else:
            notice[current].append(line[1:] if line.startswith("### ") else line)
    if not complete_notice(notice):
        raise ValueError("Missing English or French privacy text")
    return {lang: notice[lang] for lang in ("en", "fr")}


def approvals(site, cname):
    """Return only usable links. The domain and both notices guard both editions."""
    missing = {}
    if site.get("canonical") != ORIGIN + "/" or cname.strip() != b"sfsignals.com":
        missing["domain"] = "canonical domain confirmation or matching CNAME"

    privacy = site.get("privacy")
    paragraphs = privacy.get("paragraphs") if isinstance(privacy, dict) else None
    if not complete_notice(paragraphs) or privacy_digest(paragraphs) != privacy.get("approved_sha256"):
        missing["privacy"] = "approved privacy notice"
        paragraphs = {}

    kit = site.get("kit")
    urls = {}
    for lang, expected in KIT_URLS.items():
        record = kit.get(lang) if isinstance(kit, dict) else None
        if not isinstance(record, dict) or not all(
            record.get(key) == expected for key in ("url", "verified_url", "approved_url")
        ):
            missing[lang] = f"verified and approved public Kit URL ({lang.upper()})"
        elif "domain" not in missing and "privacy" not in missing:
            urls[lang] = expected
    return urls, paragraphs, missing


def links(rows, *, notes):
    """Only show links individually confirmed at their exact public addresses."""
    if not isinstance(rows, list):
        raise ValueError("Expected an array of links")
    result = []
    for row in rows:
        url = row.get("url")
        if not url or url != row.get("verified_url"):
            continue
        parts = urlsplit(url)
        if (not url.startswith("https://") or not parts.hostname or parts.netloc != parts.hostname
                or re.search(r"[\s\\\x00-\x1f\x7f]", url) or "." not in parts.hostname
                or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", parts.hostname)
                or parts.hostname.endswith((".local", ".internal", ".localhost", ".localdomain"))
                or parts.hostname in {"app.kit.com", "app.convertkit.com", "sf-signals.kit.com"}):
            raise ValueError("Expected a verified public HTTPS reference")
        if notes:
            if (parts.hostname != "www.jdcollard.com" or parts.query or parts.fragment
                    or not re.fullmatch(r"/notes/[a-z0-9]+(?:-[a-z0-9]+)*/", parts.path)):
                raise ValueError("Expected a published JD note permalink")
        elif parts.hostname in {"www.jdcollard.com", "jdcollard.com"} and parts.path.startswith("/notes"):
            raise ValueError("List JD notes under notes using their permalinks")
        result.append((text(row["title"]), url))
    return result


def translation(data, name, lang):
    if not isinstance(data, dict):
        raise ValueError(f"{name}: missing {lang} edition")
    paragraphs = data.get("paragraphs")
    if not isinstance(paragraphs, list) or not paragraphs:
        raise ValueError(f"{name}: missing {lang} body")
    return dict(title=text(data["title"]), summary=text(data["summary"]),
                paragraphs=[text(p) for p in paragraphs])


def editions(folder, entries):
    if not isinstance(entries, list):
        raise ValueError("letters must be an array")
    today = datetime.now(ZoneInfo("Europe/Paris")).date()
    slugs, sources, result = {}, {}, []
    for entry in entries:
        slug, source, stamp = (text(entry[k]) for k in ("slug", "file", "date"))
        if not SLUG.fullmatch(slug):
            raise ValueError(f"{source}: invalid slug {slug}")
        if slug in slugs:
            raise ValueError(f"Duplicate slug {slug}: {slugs[slug]} and {source}")
        slugs[slug] = source
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
            raise ValueError(f"{source}: expected YYYY-MM-DD")
        day = date.fromisoformat(stamp)
        if day > today:
            raise ValueError(f"{source}: publication date is in the future in Paris")
        path = folder / source
        if (not re.fullmatch(r"(?:[a-z0-9_-]+/)*[a-z0-9_-]+\.json", source)
                or path.resolve() != path.absolute() or not path.is_file()):
            raise ValueError(f"Missing or unsafe letter source {source}")
        if path in sources:
            raise ValueError(f"Duplicate source {source} for {sources[path]} and {slug}")
        sources[path] = slug
        result.append((day, slug, path))

    issues = []
    for day, slug, path in sorted(result, key=lambda x: (-x[0].toordinal(), x[1])):
        data = read_json(path)
        notes = links(data.get("notes", []), notes=True)
        references = links(data.get("references", []), notes=False)
        if not notes and not references:
            raise ValueError(f"{path.name}: no confirmed sources")
        issues.append(dict(slug=slug, day=day, notes=notes, references=references,
                           en=translation(data, path.name, "en"),
                           fr=translation(data.get("fr"), path.name, "fr")))
    return issues
