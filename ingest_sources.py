"""Refresh a bounded, approved NHS education library; never fetch user-supplied URLs."""

import json
import re
import hashlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from engine import ROOT

BASE = "https://www.nhs.uk"
SECTIONS = (
    "/pregnancy/trying-for-a-baby/", "/pregnancy/finding-out/",
    "/pregnancy/keeping-well/", "/pregnancy/common-symptoms/",
    "/pregnancy/your-pregnancy-care/", "/pregnancy/complications/",
    "/pregnancy/mental-health-in-pregnancy-and-after-the-birth/",
    "/pregnancy/labour-and-birth/", "/baby/caring-for-a-newborn/",
    "/pregnancy/labour-and-birth/after-the-birth/",
    "/baby/breastfeeding-and-bottle-feeding/breastfeeding/",
    "/baby/breastfeeding-and-bottle-feeding/bottle-feeding/",
    "/baby/health/",
)


def approved(url):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc == "www.nhs.uk"
            and parsed.path.startswith(("/pregnancy/", "/baby/"))
            and not parsed.query and not parsed.fragment)


def tags(url, title, heading):
    text = (title + " " + heading).lower()
    topic = "newborn" if "/baby/" in url else "pregnancy"
    for label, terms in (
        ("mental", ("mental", "anxiety", "depression")),
        ("food", ("food", "diet", "nutrition")),
        ("feeding", ("breastfeed", "bottle feed", "milk")),
        ("screening", ("screening", "scan", "test")),
        ("birth", ("labour", "delivery", "giving birth")),
        ("postpartum", ("after the birth", "after birth", "recovery")),
        ("nausea", ("vomiting", "sickness", "nausea")),
        ("exercise", ("exercise", "walking")),
    ):
        if any(term in text for term in terms):
            topic = label
            break
    stage = ("newborn" if "/baby/" in url else "postpartum" if "/after-the-birth/" in url
             else "preconception" if "/trying-for-a-baby/" in url else "pregnancy_unspecified")
    return topic, [stage]


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.skip = 0
        self.current = []
        self.blocks = []
        self.links = set()
        self.tag = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "main":
            self.active = True
        if not self.active:
            return
        if tag in {"script", "style", "nav", "aside", "footer"}:
            self.skip += 1
        if self.skip:
            return
        if tag == "a" and attrs.get("href"):
            self.links.add(urljoin(BASE, attrs["href"]))
        if tag in {"h1", "h2", "h3", "p", "li"}:
            self.flush()
            self.tag = tag

    def handle_endtag(self, tag):
        if tag in {"script", "style", "nav", "aside", "footer"} and self.skip:
            self.skip -= 1
        if tag in {"h1", "h2", "h3", "p", "li"} and not self.skip:
            self.flush()
        if tag == "main":
            self.active = False

    def handle_data(self, data):
        if self.active and not self.skip:
            self.current.append(data)

    def flush(self):
        text = re.sub(r"\s+", " ", " ".join(self.current)).strip()
        if text:
            self.blocks.append((self.tag, text))
        self.current = []


def fetch(url):
    if not approved(url):
        raise ValueError("Source is outside the approved library.")
    request = Request(url, headers={"User-Agent": "SasaMama-source-library/1.0"})
    with urlopen(request, timeout=25) as response:
        if not approved(response.url) or "text/html" not in response.headers.get("Content-Type", ""):
            raise ValueError("Source redirected outside the approved HTML library.")
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("Source exceeds the download limit.")
    article = Article()
    article.feed(data.decode("utf-8"))
    article.flush()
    return article


def refresh():
    from concurrent.futures import ThreadPoolExecutor

    def attempt(url):
        try:
            return url, fetch(url), None
        except Exception as error:
            return url, None, type(error).__name__

    indexes = [BASE + path for path in SECTIONS]
    with ThreadPoolExecutor(max_workers=4) as pool:
        sections = list(pool.map(attempt, indexes))
    leaves = set()
    for url, page, _ in sections:
        if page:
            leaves.update(link for link in page.links if approved(link)
                          and link.startswith(url) and link != url)
    # Round-robin across sections so early alphabetic topics cannot consume the cap.
    groups = [sorted(link for link in leaves if link.startswith(url)) for url in indexes]
    selected = []
    while any(groups) and len(selected) < 100:
        for group in groups:
            if group and len(selected) < 100:
                link = group.pop(0)
                if link not in selected:
                    selected.append(link)
    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = list(pool.map(attempt, selected))
    records, failures = [], []
    retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for number, (url, article, error) in enumerate(pages, 1):
        if article is None:
            failures.append({"url": url, "error": error})
            continue
        title = next((text for tag, text in article.blocks if tag == "h1"), "")
        if not title:
            failures.append({"url": url, "error": "Missing article title"})
            continue
        heading, part = title, 0
        sections = {}
        for tag, text in article.blocks:
            if tag in {"h1", "h2", "h3"}:
                heading = text
                continue
            if tag not in {"p", "li"}:
                continue
            if re.search(r"page last reviewed|page next review|media last reviewed|cookie", text, re.I):
                continue
            sections.setdefault(heading, []).append(text)
        for heading, paragraphs in sections.items():
            text = "\n\n".join(paragraphs)
            if not text.strip():
                continue
            part += 1
            topic, stage = tags(url, title, heading)
            records.append({
                    "id": f"NHS-LIB-{number:03d}-{part:03d}",
                    "heading": title + ": " + heading, "text": text, "parent_text": text,
                    "title": title, "publisher": "NHS", "url": url, "location": heading,
                    "published": None, "retrieved": retrieved, "geography": "United Kingdom",
                    "topic": topic, "stage": stage, "gestational_weeks": None,
                    "urgency": "not_clinically_assessed", "clinical_reviewed_at": None,
                    "review_status": "Automated extraction; pending clinical review",
                    "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    "source_type": "Patient education webpage", "text_type": "Extracted webpage text",
                    "limitations": "UK general education, not Kenyan service pathways, telephone numbers, screening schedules or vaccine policy. Complete text section supplied, but tables, video and diagrams are not interpreted. Not individually reviewed for clinical deployment. Check the linked page for full context.",
                })
    if len({p["url"] for p in records}) < 20:
        raise RuntimeError("Too few sources downloaded; existing library was not replaced.")
    target = ROOT / "data" / "source_library.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(records, ensure_ascii=True, indent=2), encoding="utf-8")
    temporary.replace(target)
    manifest = {"version": retrieved, "retrieved": retrieved, "clinical_reviewed_at": None,
                "library_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "documents": len({p["url"] for p in records}),
                "passages": len(records), "sources": sorted({p["url"] for p in records}),
                "failures": failures}
    (ROOT / "data" / "source_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({key: manifest[key] for key in ("documents", "passages", "failures")}))


if __name__ == "__main__":
    refresh()
