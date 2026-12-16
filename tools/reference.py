#!/usr/bin/env python3
"""Write the reference pages of the docs from the research data in site/data/. The result is static HTML: this tool
runs before a commit, not at deploy time.

    python3 tools/reference.py     then: python3 tools/site.py sync

Data files (from the research of the game build of December 2026):

- site/data/flow-commands.json      the commands of the official command list, one object for each overload
- site/data/unlisted-commands.json  the commands that the game accepts but the official list does not have
- site/data/tables.json             the data tables of the mod template (REACTXLS), with every field

The tool writes each page between `<!-- generated:NAME -->` and `<!-- /generated:NAME -->`. It makes a missing page
from site/docs-template.html. It never changes text outside the marks.
"""

import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
DATA = ROOT / "site" / "data"

TOPICS = {
    "dialogue": (
        "Dialogue and messages",
        "Make characters talk, show messages and play voice lines.",
    ),
    "characters": ("Characters", "Create, find, change and remove characters."),
    "movement-animation": (
        "Movement and animation",
        "Move and turn characters, and play animations.",
    ),
    "camera": ("Camera", "Move the camera and control the view."),
    "quests": ("Quests", "Start, run and complete quests and their triggers."),
    "day-tasks": ("Day tasks", "Add, highlight and complete a day's tasks."),
    "decisions-choices": (
        "Decisions and choices",
        "Give the player goals and choices, and wait on them.",
    ),
    "memory-variables": ("Memory (variables)", "Remember values and compare them."),
    "buildings-stock-orders": (
        "Buildings, stock and orders",
        "Read and change buildings, their stock and orders.",
    ),
    "night-combat-crypt": (
        "Night, combat and the crypt",
        "Control the night, fights, heroes and the crypt.",
    ),
    "tournaments": ("Tournaments", "Run the arena's tournaments."),
    "ui-hud-helpers": (
        "Interface, HUD and helpers",
        "Show helpers, highlights and bits of the interface.",
    ),
    "time-audio-video": (
        "Time, audio and video",
        "Change the time of day, music, sounds and videos.",
    ),
    "control-flow": (
        "Control flow",
        "Start, stop, wait on and jump between sections.",
    ),
    "saving": (
        "Saving",
        "Allow or block saving, and keep effects after loading a save.",
    ),
    "world-objects": (
        "World objects",
        "Change gates, blockers, decorations, walls and other objects.",
    ),
    "rewards-unlocks": (
        "Rewards and unlocks",
        "Hand out gifts and rewards, and unlock parts of the game.",
    ),
}

SOURCE_TEXT = {
    "VERIFIED": "Read in the game's code, and the game's own scripts use it this way.",
    "FROM CODE": "Read in the game's code, but none of the game's scripts use this form.",
    "INFERRED": "Not tested, so use it with care.",
}
FIELD_SOURCE = {"VERIFIED": "tested", "FROM CODE": "game code", "INFERRED": "name only"}
SAFE = {"yes": "yes", "care": "with care", "no": "no"}


def clean(text) -> str:
    """Remove the research marks and code addresses, then make HTML: `code` becomes <code>."""
    text = str(text or "")
    text = re.sub(r"\s*\((?:VERIFIED|FROM CODE)[^()]*\)", "", text)
    text = re.sub(r"\s*\b(?:VERIFIED|FROM CODE)\b", "", text)
    text = re.sub(r"\(INFERRED\)|\bINFERRED\b", "(not tested)", text)
    text = re.sub(
        r"\s*\((?:[^()]|\([^()]*\))*\b(?:rva|0x[0-9A-Fa-f]{5,})(?:[^()]|\([^()]*\))*\)",
        "",
        text,
    )
    text = re.sub(r"\s*\brva\s+0x[0-9A-Fa-f]+", "", text)
    text = re.sub(
        r",?\s*(?:read )?from the parameter default table of `?global-metadata\.dat`?",
        "",
        text,
    )
    parts = re.split(r"(`[^`]*`)", text.strip())
    return "".join(
        f"<code>{html.escape(p[1:-1])}</code>"
        if p.startswith("`") and p.endswith("`") and len(p) > 1
        else html.escape(p)
        for p in parts
    )


def plain(text) -> str:
    """The text of clean() with no HTML: for the title, the description and the lead of a page."""
    return html.unescape(re.sub(r"<[^>]+>", "", clean(text)))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def command_id(signature: str) -> str:
    return slug(signature.replace("(", "-").replace(")", ""))


def indent_html(text: str, indent: str) -> str:
    """Indent each line of the HTML, but not the lines inside a <pre> block (they are shown as they are)."""
    out, in_pre = [], False
    for line in text.strip("\n").splitlines():
        out.append(line if in_pre or not line.strip() else indent + line)
        in_pre = (
            (in_pre or "<pre" in line) and "</pre>" not in line.split("<pre")[-1]
            if ("<pre" in line or in_pre)
            else False
        )
    return "\n".join(out) + "\n"


def ensure_page(
    url: str, title: str, section: str, description: str, lead: str
) -> Path:
    page = PUBLIC / url.strip("/") / "index.html"
    if not page.exists():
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
            text.replace(
                "BODY",
                "        <!-- generated:body -->\n        <!-- /generated:body -->",
            ),
            "utf-8",
        )
    return page


def put(page: Path, body: str, name: str = "body") -> None:
    text = page.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"(?P<indent>[ \t]*)<!-- generated:{name} -->\n.*?<!-- /generated:{name} -->",
        re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        raise SystemExit(f"{page}: no <!-- generated:{name} --> mark")
    indent = match["indent"]
    lines = indent_html(body, indent)
    new = (
        f"{indent}<!-- generated:{name} -->\n{lines}{indent}<!-- /generated:{name} -->"
    )
    page.write_text(text[: match.start()] + new + text[match.end() :], encoding="utf-8")


def command_html(command: dict) -> str:
    out = [
        '<section class="command">',
        f'<h3 id="{command_id(command["signature"])}"><code>{html.escape(command["signature"])}</code></h3>',
    ]
    out.append(f"<p>{clean(command['summary'])}</p>")
    if command.get("params"):
        out.append('<div class="table-scroll"><table class="params">')
        out.append(
            "<thead><tr><th>Parameter</th><th>Type</th><th>Meaning</th></tr></thead><tbody>"
        )
        for number, param in enumerate(command["params"], 1):
            name = param.get("name", "").lstrip("_") or f"argument {number}"
            out.append(
                f"<tr><td>{number}. <code>{html.escape(name)}</code></td><td>{html.escape(param.get('type', ''))}</td>"
                f"<td>{clean(param.get('meaning'))}</td></tr>"
            )
        out.append("</tbody></table></div>")
    out.append('<dl class="facts">')
    out.append(f"<dt>Waits</dt><dd>{clean(command.get('blocks'))}</dd>")
    out.append(f"<dt>Result</dt><dd>{clean(command.get('returns'))}</dd>")
    out.append(
        f"<dt>Source</dt><dd>{SOURCE_TEXT.get(command.get('confidence'), '')}</dd>"
    )
    out.append("</dl>")
    if command.get("details"):
        out.append(f"<p>{clean(command['details'])}</p>")
    if command.get("example"):
        source = command.get("exampleSource") or ""
        label = (
            "Example (written by us)"
            if "INVENT" in source.upper() or not source
            else f"From {source.split('(')[0].strip()}"
        )
        out.append(
            f'<am-code label="{html.escape(label)}"><pre><code>{html.escape(command["example"])}</code></pre></am-code>'
        )
    out.append("</section>")
    return "\n".join(out)


def write_commands() -> None:
    commands = json.loads((DATA / "flow-commands.json").read_text(encoding="utf-8"))
    by_topic = defaultdict(list)
    for command in commands:
        by_topic[command["topic"]].append(command)
    index_rows = []
    for topic, (title, purpose) in TOPICS.items():
        items = sorted(
            by_topic.get(topic, []), key=lambda c: (c["name"].lower(), c["signature"])
        )
        url = f"/docs/flow-script/commands/{topic}/"
        page = ensure_page(
            url,
            title,
            "Command reference",
            f"Masters of Albion flow script commands for {title.lower()}: what each one does, its arguments, whether it waits, and a real example.",
            purpose,
        )
        names = sorted({c["name"] for c in items}, key=str.lower)
        body = [
            f"<p>{len(items)} commands. Each entry lists the arguments in order, whether the line waits, and an example from the game's scripts where there is one.</p>"
        ]
        body.append(
            '<ul class="command-names">'
            + "".join(
                f'<li><a href="#{command_id(next(c for c in items if c["name"] == n)["signature"])}"><code>{html.escape(n)}</code></a></li>'
                for n in names
            )
            + "</ul>"
        )
        body += [command_html(c) for c in items]
        put(page, "\n".join(body))
        for command in items:
            index_rows.append(
                (
                    command["name"],
                    command["signature"],
                    f"{url}#{command_id(command['signature'])}",
                    title,
                    clean(command["summary"]),
                )
            )
    # The index: the topics, then every command from A to Z.
    page = ensure_page(
        "/docs/flow-script/commands/",
        "Command reference",
        "Flow scripts",
        "Every command in the Masters of Albion flow script language, by topic and A to Z, with arguments, waits and examples.",
        "Every command in the official command list: what it does, its arguments and an example.",
    )
    body = ["<h2>By topic</h2>", '<div class="cards">']
    for topic, (title, purpose) in TOPICS.items():
        count = len(by_topic.get(topic, []))
        body.append(
            f'<a class="card" href="/docs/flow-script/commands/{topic}/"><h3>{title}</h3><p>{purpose} {count} commands.</p></a>'
        )
    body.append("</div>")
    body.append("<h2>From A to Z</h2>")
    body.append(
        '<am-filter for="all-commands" placeholder="Find a command, e.g. Message"></am-filter>'
    )
    body.append('<ul class="command-index" id="all-commands">')
    for name, signature, link, title, summary in sorted(
        index_rows, key=lambda r: (r[0].lower(), r[1])
    ):
        body.append(
            f'<li><a href="{link}"><code>{html.escape(signature)}</code></a> <span>{summary}</span></li>'
        )
    body.append("</ul>")
    body.append(
        '<p>The game also accepts commands that aren\'t in the official list; see <a href="/docs/flow-script/commands/more/">More commands</a>.</p>'
    )
    put(page, "\n".join(body))
    write_unlisted()


def write_unlisted() -> None:
    items = json.loads((DATA / "unlisted-commands.json").read_text(encoding="utf-8"))
    page = ensure_page(
        "/docs/flow-script/commands/more/",
        "More commands",
        "Command reference",
        "Masters of Albion flow script commands that the game accepts but the official command list doesn't document.",
        "The game accepts these commands too, but they're not in the official list. We haven't described them yet.",
    )
    body = [
        '<div class="callout warning"><strong>Use with care</strong>These commands work in scripts because the game accepts every command in its script class. 22cans doesn\'t document them and a game update can change them, so you should test each one before using it in a published mod.</div>',
        '<am-filter for="more-commands" placeholder="Find a command"></am-filter>',
        '<div class="table-scroll"><table id="more-commands"><thead><tr><th>Command</th><th>Result</th><th>Waits</th></tr></thead><tbody>',
    ]
    for item in sorted(items, key=lambda i: i["signature"].lower()):
        waits = "yes (true or false)" if item.get("waits") else "no"
        body.append(
            f"<tr><td><code>{html.escape(item['signature'])}</code></td><td>{html.escape(str(item.get('returns', '')))}</td><td>{waits}</td></tr>"
        )
    body.append("</tbody></table></div>")
    put(page, "\n".join(body))


def write_tables() -> None:
    data = json.loads((DATA / "tables.json").read_text(encoding="utf-8"))
    tables = data["tables"]
    for name, table in sorted(tables.items()):
        url = f"/docs/data/{slug(name)}/"
        page = ensure_page(
            url,
            name,
            "Data tables",
            f"The Masters of Albion data table {name} ({table.get('file', '')}): every field, its type, an example and what it does.",
            plain(table.get("summary")) or name,
        )
        body = [
            '<dl class="facts">',
            f"<dt>File</dt><dd><code>{html.escape(table.get('file', ''))}</code></dd>",
            f"<dt>Rows</dt><dd>{table.get('rows', '')} in the base game</dd>",
            f"<dt>Key</dt><dd><code>{html.escape(str(table.get('key', '')))}</code> (the name other tables and scripts use)</dd>",
            "</dl>",
        ]
        if table.get("howTheGameReadsIt"):
            body += [
                "<h2>How does the game read it</h2>",
                f"<p>{clean(table['howTheGameReadsIt'])}</p>",
            ]
        if table.get("rules"):
            body += (
                ["<h2>Rules</h2>", "<ul>"]
                + [f"<li>{clean(r)}</li>" for r in table["rules"]]
                + ["</ul>"]
            )
        body += [
            "<h2>Fields</h2>",
            "<p>The <strong>Source</strong> column says how we know the meaning: <em>tested</em> in the game, read in the <em>game code</em>, or from the <em>name only</em> (plus the base game's values).</p>",
            f'<am-filter for="fields-{slug(name)}" placeholder="Find a field"></am-filter>',
            f'<div class="table-scroll"><table class="fields" id="fields-{slug(name)}"><thead><tr><th>Field</th><th>Type</th><th>Example</th><th>Meaning</th><th>Safe to change</th><th>Source</th></tr></thead><tbody>',
        ]
        for field in table.get("fields", []):
            example = ", ".join(str(e) for e in (field.get("examples") or [])[:2])
            meaning = clean(field.get("meaning"))
            if field.get("references"):
                meaning += f" Refers to: {clean(field['references'])}."
            body.append(
                f"<tr><td><code>{html.escape(field.get('name', ''))}</code></td><td>{html.escape(str(field.get('type', '')))}</td>"
                f"<td><code>{html.escape(example[:60])}</code></td><td>{meaning}</td>"
                f"<td>{SAFE.get(field.get('safeToChange'), html.escape(str(field.get('safeToChange', ''))))}</td>"
                f"<td>{FIELD_SOURCE.get(field.get('status'), '')}</td></tr>"
            )
        body.append("</tbody></table></div>")
        put(page, "\n".join(body))
    page = ensure_page(
        "/docs/data/",
        "Data tables",
        "Data tables",
        "How Masters of Albion mods change the REACTXLS data tables: the JSON format, how the game reads them, how the tables refer to each other, and a list of all 49 tables.",
        "The data tables hold the game's numbers and names: items, characters, buildings, prices, night spawns and more.",
    )
    loading = data.get("loading", {})
    body = ["<h2>How does the game read a table</h2>", "<dl>"]
    titles = {
        "format": "Format",
        "parser": "Reading",
        "postImport": "After reading",
        "modOverride": "In a mod",
    }
    for key, value in loading.items():
        body.append(
            f"<dt>{titles.get(key, html.escape(key))}</dt><dd>{clean(value)}</dd>"
        )
    body += [
        "</dl>",
        "<h2>All tables</h2>",
        '<am-filter for="all-tables" placeholder="Find a table"></am-filter>',
        '<div class="table-scroll"><table id="all-tables"><thead><tr><th>Table</th><th>Rows</th><th>What does it hold</th></tr></thead><tbody>',
    ]
    for name, table in sorted(tables.items()):
        body.append(
            f'<tr><td><a href="/docs/data/{slug(name)}/"><code>{html.escape(name)}</code></a></td><td>{table.get("rows", "")}</td><td>{clean(table.get("summary"))}</td></tr>'
        )
    body += [
        "</tbody></table></div>",
        "<h2>How do the tables refer to each other</h2>",
        "<p>A field in one table often holds the key of a row in another table. When you add a row, you need to add the rows it refers to as well.</p>",
        '<am-filter for="table-links" placeholder="Find a table or a field"></am-filter>',
        '<ul id="table-links">',
    ]
    for line in data.get("relationships", []):
        body.append(f"<li>{clean(line)}</li>")
    body.append("</ul>")
    put(page, "\n".join(body))


if __name__ == "__main__":
    write_commands()
    write_tables()
    print("done: run python3 tools/site.py sync")
