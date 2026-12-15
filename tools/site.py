#!/usr/bin/env python3
"""Keep the static pages of the site in step, and check them. The site has no build: this tool only edits the HTML
files in public/ before a commit, and the result is the site.

    python3 tools/site.py sync     write the shared parts into each page, then check
    python3 tools/site.py check    check only (the exit code is 1 if a check fails)
    python3 tools/site.py new <url> <title> <section> <description> <lead>
                                   make a new docs page from site/docs-template.html (then add it to
                                   site/parts/docs-nav.html, write the text, and run sync)

`sync` does these steps:

1. Each page marks a shared part with `<!-- part:NAME -->` ... `<!-- /part:NAME -->`. The tool puts the text of
   site/parts/NAME.html between the two marks. The parts are: head (the shared head lines), header, footer,
   docs-nav (the left column of the docs) and page-nav (the previous and next links of a docs page; the tool makes
   it from the order of docs-nav).
2. It marks the link of the current page with aria-current="page": the section in the header, the page in docs-nav.
3. It gives each h2 and h3 in an <article> an id (from its text) and an anchor link, if they have none.

`check` looks for: parts that are not the same as site/parts, links to pages or anchors that do not exist, images with
no alt text, pages with no <title>, no description or not exactly one <h1>.
"""

import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
PARTS = ROOT / "site" / "parts"
PART = re.compile(
    r"(?P<indent>[ \t]*)<!-- part:(?P<name>[\w-]+) -->\n.*?<!-- /part:(?P=name) -->",
    re.DOTALL,
)
HEADING = re.compile(
    r"<(?P<tag>h[23])(?P<attrs>[^>]*)>(?P<body>.*?)</(?P=tag)>", re.DOTALL
)


def pages():
    return sorted(PUBLIC.rglob("*.html"))


def url_of(page: Path) -> str:
    relative = page.relative_to(PUBLIC).as_posix()
    if relative == "index.html":
        return "/"
    if relative.endswith("/index.html"):
        return "/" + relative[: -len("index.html")]
    return "/" + relative


def page_of(url: str):
    """Return the file for a site URL, or None."""
    path = urlsplit(url).path
    if not path.startswith("/"):
        return None
    candidate = PUBLIC / path.lstrip("/")
    if path.endswith("/"):
        candidate = candidate / "index.html"
    return candidate if candidate.is_file() else None


def docs_order():
    """The docs pages in the order of the docs navigation: (url, title)."""
    text = (PARTS / "docs-nav.html").read_text(encoding="utf-8")
    return [
        (m[1], html.unescape(re.sub(r"<[^>]+>", "", m[2]).strip()))
        for m in re.finditer(r'<a href="([^"]+)"[^>]*>(.*?)</a>', text, re.DOTALL)
    ]


def mark_current(text: str, current: str, prefix: bool) -> str:
    """Set aria-current on the link to the current page. With prefix, a link to a section is current for its pages."""

    hrefs = re.findall(r'<a href="([^"]+)"', text)
    under = [h for h in hrefs if prefix and h != "/" and current.startswith(h)]
    best = max(under, key=len) if under else None

    def replace(match):
        href = match["href"]
        hit = current == href or href == best
        attrs = re.sub(r'\s+aria-current="[^"]*"', "", match["attrs"])
        return f'<a href="{href}"{attrs}{' aria-current="page"' if hit else ""}>'

    return re.sub(r'<a href="(?P<href>[^"]+)"(?P<attrs>[^>]*)>', replace, text)


def page_nav(current: str) -> str:
    order = docs_order()
    urls = [url for url, _ in order]
    if current not in urls:
        return ""
    index = urls.index(current)
    links = []
    if index > 0:
        url, title = order[index - 1]
        links.append(
            f'<a class="previous" href="{url}"><span>Previous</span>{html.escape(title)}</a>'
        )
    if index + 1 < len(order):
        url, title = order[index + 1]
        links.append(
            f'<a class="next" href="{url}"><span>Next</span>{html.escape(title)}</a>'
        )
    return (
        '<nav class="page-nav" aria-label="Previous and next page">\n  '
        + "\n  ".join(links)
        + "\n</nav>\n"
    )


def part_text(name: str, current: str) -> str:
    if name == "page-nav":
        return page_nav(current)
    text = (PARTS / f"{name}.html").read_text(encoding="utf-8")
    if name == "header":
        return mark_current(text, current, prefix=True)
    if name == "docs-nav":
        return mark_current(text, current, prefix=False)
    return text


def fill_parts(text: str, current: str) -> str:
    def replace(match):
        indent, name = match["indent"], match["name"]
        body = "".join(
            f"{indent}{line}\n" if line else "\n"
            for line in part_text(name, current).splitlines()
        )
        return f"{indent}<!-- part:{name} -->\n{body}{indent}<!-- /part:{name} -->"

    return PART.sub(replace, text)


def slug(text: str) -> str:
    words = re.sub(r"<[^>]+>", "", html.unescape(text)).lower()
    return re.sub(r"[^a-z0-9]+", "-", words).strip("-") or "section"


def anchor_headings(text: str) -> str:
    """Give each h2 and h3 inside an <article> an id and an anchor link."""
    start, end = text.find("<article"), text.rfind("</article>")
    if start < 0 or end < 0:
        return text
    used = set(re.findall(r'\sid="([^"]+)"', text))

    def replace(match):
        attrs, body = match["attrs"], match["body"]
        # A heading inside a link (a card) gets no anchor: a link in a link is not correct HTML.
        before = match.string[: match.start()]
        if before.rfind("<a ") > before.rfind("</a>"):
            body = re.sub(r'<a class="heading-anchor"[^>]*>#</a>', "", body)
            attrs = re.sub(r'\sid="[^"]*"', "", attrs)
            return f"<{match['tag']}{attrs}>{body}</{match['tag']}>"
        found = re.search(r'\sid="([^"]+)"', attrs)
        if found:
            ident = found[1]
        else:
            ident = base = slug(body)
            number = 2
            while ident in used:
                ident, number = f"{base}-{number}", number + 1
            used.add(ident)
            attrs = f' id="{ident}"{attrs}'
        if "heading-anchor" not in body:
            body = f'{body}<a class="heading-anchor" href="#{ident}" aria-label="Link to this section">#</a>'
        return f"<{match['tag']}{attrs}>{body}</{match['tag']}>"

    return text[:start] + HEADING.sub(replace, text[start:end]) + text[end:]


class Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.links, self.problems = set(), [], []
        self.h1 = 0
        self.title = self.description = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.add(values["id"])
        if tag == "a" and "href" in values:
            self.links.append(values["href"])
        if tag in ("link", "script", "img", "source") and (
            values.get("href") or values.get("src")
        ):
            self.links.append(values.get("href") or values.get("src"))
        if tag == "img" and values.get("alt") is None:
            self.problems.append(f"an image has no alt text: {values.get('src')}")
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self.title = True
        if (
            tag == "meta"
            and values.get("name") == "description"
            and values.get("content")
        ):
            self.description = True


def check() -> int:
    collected = {}
    problems = []
    for page in pages():
        text = page.read_text(encoding="utf-8")
        if fill_parts(text, url_of(page)) != text:
            problems.append(
                f"{page.relative_to(ROOT)}: a shared part is old (run: python3 tools/site.py sync)"
            )
        parser = Collector()
        parser.feed(text)
        collected[page] = parser
        problems += [f"{page.relative_to(ROOT)}: {p}" for p in parser.problems]
        if parser.h1 != 1:
            problems.append(
                f"{page.relative_to(ROOT)}: {parser.h1} h1 headings (1 is correct)"
            )
        if not parser.title or not parser.description:
            problems.append(
                f"{page.relative_to(ROOT)}: no <title> or no meta description"
            )
    for page, parser in collected.items():
        for link in parser.links:
            parts = urlsplit(link)
            if parts.scheme or link.startswith(("mailto:", "//")):
                continue
            if not parts.path:
                target = page
            elif parts.path.startswith("/"):
                target = page_of(parts.path)
            else:
                resolved = (page.parent / parts.path).resolve()
                target = resolved / "index.html" if resolved.is_dir() else resolved
                target = target if target.is_file() else None
            if target is None:
                problems.append(
                    f"{page.relative_to(ROOT)}: the link {link} goes to no file"
                )
            elif (
                parts.fragment
                and target.suffix == ".html"
                and parts.fragment not in collected.get(target, parser).ids
            ):
                problems.append(
                    f"{page.relative_to(ROOT)}: the link {link} goes to no anchor"
                )
    for problem in problems:
        print(problem)
    print(f"{len(collected)} pages, {len(problems)} problems")
    return 1 if problems else 0


def sync() -> int:
    for page in pages():
        text = page.read_text(encoding="utf-8")
        changed = anchor_headings(fill_parts(text, url_of(page)))
        if changed != text:
            page.write_text(changed, encoding="utf-8")
            print(f"updated {page.relative_to(ROOT)}")
    return check()


def new(url: str, title: str, section: str, description: str, lead: str) -> int:
    if not (url.startswith("/docs/") and url.endswith("/")):
        print("the URL must start with /docs/ and end with /")
        return 2
    page = PUBLIC / url.strip("/") / "index.html"
    if page.exists():
        print(f"{page.relative_to(ROOT)} exists")
        return 2
    text = (ROOT / "site" / "docs-template.html").read_text(encoding="utf-8")
    for key, value in (
        ("TITLE", title),
        ("SECTION", section),
        ("DESCRIPTION", description),
        ("LEAD", lead),
    ):
        text = text.replace(key, html.escape(value, quote=True))
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(
        text.replace("BODY", "        <p>Write the text here.</p>"), encoding="utf-8"
    )
    print(f"made {page.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "new" and len(sys.argv) == 7:
        sys.exit(new(*sys.argv[2:]))
    if command == "sync":
        sys.exit(sync())
    if command == "check":
        sys.exit(check())
    print(__doc__)
    sys.exit(2)
