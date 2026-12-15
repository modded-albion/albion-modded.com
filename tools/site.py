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
    for name, text in crawler_files().items():
        target = PUBLIC / name
        if not target.exists() or target.read_text(encoding="utf-8") != text:
            problems.append(f"public/{name} is old (run: python3 tools/site.py sync)")
    for problem in problems:
        print(problem)
    print(f"{len(collected)} pages, {len(problems)} problems")
    return 1 if problems else 0


SITE = "https://albion-modded.com"
SUMMARY = (
    "Guides, references and mods for Masters of Albion (a game by 22cans). The docs explain the official modding "
    "system of the game (flow scripts in .MOA files, REACTXLS data tables in JSON, voice over), step by step, with a "
    "reference of every flow script command and every data table. A separate section covers the unofficial mod "
    "loader of Modded Albion (DLL mods and mod zips), which 22cans does not support."
)


class TextOf(HTMLParser):
    """The text of the <article> (or else the <main>) of a page, as Markdown-like plain text for AI agents."""

    SKIP = ("nav", "aside", "script", "style")

    def __init__(self, root: str):
        super().__init__(convert_charrefs=True)
        self.out, self.inside, self.skip, self.pre, self.href, self.want = (
            [],
            0,
            [],
            False,
            None,
            root,
        )

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == self.want:
            self.inside += 1
        if not self.inside:
            return
        if (
            self.skip
            or tag in self.SKIP
            or "heading-anchor" in (values.get("class") or "")
        ):
            if tag not in ("br", "img", "input", "meta", "link"):
                self.skip.append(tag)
            return
        if tag in ("h1", "h2", "h3", "h4"):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("p", "div", "section", "table", "dl", "figure", "ul", "ol"):
            self.out.append("\n\n")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("tr", "dt"):
            self.out.append("\n")
        elif tag in ("td", "th", "dd"):
            self.out.append(" | ")
        elif tag == "pre":
            self.pre = True
            self.out.append("\n\n```\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "a" and (values.get("href") or "").startswith("/"):
            self.href = SITE + values["href"]

    def handle_endtag(self, tag):
        if not self.inside:
            return
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        if tag == "strong":
            self.space = True
        if tag == "pre":
            self.pre = False
            self.out.append("\n```\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "a" and self.href:
            self.out.append(f" ({self.href})")
            self.href = None
        if tag == self.want:
            self.inside -= 1

    def handle_data(self, data):
        if not self.inside or self.skip:
            return
        if getattr(self, "space", False):
            self.space = False
            if data and not data[0].isspace() and data[0] not in ".,;:!?)":
                self.out.append(" ")
        self.out.append(data if self.pre else re.sub(r"\s+", " ", data))

    def text(self) -> str:
        text = "".join(self.out)
        text = re.sub(r"[ \t]+\n", "\n", text)
        return re.sub(r"\n{3,}", "\n\n", text).strip()


def page_info(page: Path):
    text = page.read_text(encoding="utf-8")
    title = re.search(r"<title>(.*?)</title>", text, re.DOTALL)
    description = re.search(r'<meta name="description" content="([^"]*)"', text)
    title = html.unescape(title[1]).split(" – ")[0].strip() if title else url_of(page)
    return title, html.unescape(description[1]) if description else ""


def crawler_files() -> dict:
    """robots.txt, sitemap.xml, llms.txt and llms-full.txt, made from the pages."""
    order = ["/", "/mods/", "/downloads/"] + [url for url, _ in docs_order()]
    urls = [url_of(p) for p in pages()]
    order += sorted(u for u in urls if u not in order)
    info = {url_of(p): page_info(p) for p in pages()}
    files = {
        "robots.txt": f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n",
        "sitemap.xml": '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{SITE}{u}</loc></url>\n" for u in order)
        + "</urlset>\n",
    }
    # llms.txt (https://llmstxt.org): the groups of the docs navigation, then the reference pages.
    lines = [
        f"# Modded Albion\n\n> {SUMMARY}\n",
        f"The full text of all the docs is in {SITE}/llms-full.txt (one file).\n",
        "## Site\n",
    ]
    lines += [
        f"- [{info[u][0]}]({SITE}{u}): {info[u][1]}"
        for u in ("/", "/mods/", "/downloads/")
    ]
    nav = (PARTS / "docs-nav.html").read_text(encoding="utf-8")
    listed = {"/", "/mods/", "/downloads/"}
    part = ""
    for group in re.finditer(
        r'<p class="docs-nav-part[^"]*">(.*?)</p>|<summary>(.*?)</summary>(.*?)</details>',
        nav,
        re.DOTALL,
    ):
        if group[1]:
            part = html.unescape(group[1])
            continue
        lines.append(
            f"\n## {part}: {html.unescape(group[2])}\n"
            if part
            else f"\n## {html.unescape(group[2])}\n"
        )
        for url in re.findall(r'<a href="([^"]+)"', group[3]):
            lines.append(f"- [{info[url][0]}]({SITE}{url}): {info[url][1]}")
            listed.add(url)
    rest = [u for u in order if u not in listed]
    for name, prefix in (
        ("Command reference by topic", "/docs/flow-script/commands/"),
        ("Data tables, one page each", "/docs/data/"),
    ):
        group = [u for u in rest if u.startswith(prefix)]
        if group:
            lines.append(f"\n## {name}\n")
            lines += [f"- [{info[u][0]}]({SITE}{u}): {info[u][1]}" for u in group]
            listed.update(group)
    others = [u for u in rest if u not in listed]
    if others:
        lines.append("\n## Other pages\n")
        lines += [f"- [{info[u][0]}]({SITE}{u}): {info[u][1]}" for u in others]
    files["llms.txt"] = "\n".join(lines) + "\n"
    full = [
        f"# Modded Albion: the full docs\n\n> {SUMMARY}\n\nSource: {SITE}/ (each page below starts with its URL).\n"
    ]
    for u in order:
        if not u.startswith("/docs/"):
            continue
        source = (PUBLIC / u.strip("/") / "index.html").read_text(encoding="utf-8")
        parser = TextOf("article" if "<article" in source else "main")
        parser.feed(source)
        full.append(f"\n\n---\n\nURL: {SITE}{u}\n\n{parser.text()}\n")
    files["llms-full.txt"] = "".join(full)
    return files


def sync() -> int:
    for page in pages():
        text = page.read_text(encoding="utf-8")
        changed = anchor_headings(fill_parts(text, url_of(page)))
        if changed != text:
            page.write_text(changed, encoding="utf-8")
            print(f"updated {page.relative_to(ROOT)}")
    for name, text in crawler_files().items():
        target = PUBLIC / name
        if not target.exists() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")
            print(f"updated public/{name}")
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
