"""Read a public page once and return a small, evidence-oriented JSON result."""
import argparse
from dataclasses import dataclass
from html.parser import HTMLParser
import http.client
import json
import re
import sys
import unicodedata

from fetch_page import MAX_BYTES, decode, fetch

VOID = set("area base br col embed hr img input link meta param source track wbr".split())
BLOCK = set("main article section div p li dt dd blockquote pre header aside details summary "
            "table caption tr h1 h2 h3 h4 h5 h6 ul ol dl address figure figcaption".split())
SKIP = set("script style nav footer template svg iframe noscript form button".split())
NOTE = re.compile(r"^(?:[※*]|注[意記：:]|ただし|例外|注意|Note\b|Except\b|Warning\b)", re.I)


def normal(value):
    return unicodedata.normalize("NFKC", value).casefold()


@dataclass
class Block:
    text: str
    section: str
    note: bool
    row: bool
    main: bool


class Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.blocks = []
        self.buf = []
        self.title = []
        self.headings = {}
        self.table = None

    def active(self, flag):
        return any(entry[flag] for entry in self.stack)

    def emit(self, value, row=False):
        text = " ".join(value.split())
        if not text:
            return
        if len(self.blocks) >= 30000:
            raise ValueError("Too many blocks")
        note = self.active(2) or bool(NOTE.search(text))
        heading = next((tag for tag, *_ in reversed(self.stack)
                        if re.fullmatch("h[1-6]", tag)), None)
        if heading and not note:
            level = int(heading[1])
            self.headings = {k: v for k, v in self.headings.items() if k < level}
            self.headings[level] = text[:140]
        section = " › ".join(self.headings.values())
        self.blocks.append(Block(text, section, note, row, self.active(3)))

    def flush(self):
        value = "".join(self.buf)
        self.buf.clear()
        if self.table is not None:
            self.table["parts"].append(value)
        else:
            self.emit(value)

    def end_cell(self):
        t = self.table
        if t["cell"]:
            self.flush()
            t["cells"].append(" ".join(" ".join(t["parts"]).split()))
            t["parts"].clear()
            t["cell"] = False

    def end_row(self):
        self.end_cell()
        t = self.table
        if t["cells"]:
            line = " | ".join(t["cells"])
            if t["header"] and not t["data"]:
                t["labels"] = line[:300]
            else:
                t["data"] = True
            prefix = [t["caption"], t["labels"] if t["labels"] != line else "", line]
            self.emit(" / ".join(x for x in prefix if x), row=True)
        t["cells"] = []
        t["header"] = t["data"] = False

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 256:
            raise ValueError("HTML nesting too deep")
        a = dict(attrs)
        role = a.get("role") or ""
        classes = (a.get("class") or "").lower().split()
        note = tag == "aside" or role in ("note", "alert") or any(
            k in classes for k in ("note", "notice", "warning", "caution", "footnote"))
        ignored = (self.active(1) or tag in SKIP or "hidden" in a
                   or a.get("aria-hidden") == "true" or role in ("navigation", "banner")
                   or (tag == "aside" and any("sidebar" in c or c == "col-side" for c in classes)))
        if tag in VOID:
            if tag == "br" and not ignored:
                if self.table:
                    self.buf.append(" ")
                else:
                    self.flush()
            return
        if not ignored and tag in BLOCK:
            self.flush()
        self.stack.append((tag, ignored, note, tag == "main" or role == "main"))
        if ignored:
            return
        if tag == "main" or role == "main":
            self.headings.clear()
        if tag == "table" and not self.table:
            self.table = dict(parts=[], cells=[], cell=False, caption="", labels="",
                              header=False, data=False)
        elif self.table is not None:
            if tag == "tr":
                self.end_row()
            elif tag in ("td", "th"):
                self.end_cell()
                self.buf.clear()
                self.table["parts"].clear()
                self.table["cell"] = True
                self.table["header" if tag == "th" else "data"] = True

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        index = next((i for i in range(len(self.stack) - 1, -1, -1)
                      if self.stack[i][0] == tag), None)
        if index is None:
            return
        if not self.stack[index][1]:
            if self.table is not None:
                if tag in ("td", "th"):
                    self.end_cell()
                elif tag == "caption":
                    self.flush()
                    self.table["caption"] = " ".join(" ".join(self.table["parts"]).split())[:160]
                    self.table["parts"].clear()
                elif tag == "tr":
                    self.end_row()
                elif tag == "table" and not any(t[0] == "table" for t in self.stack[:index]):
                    self.end_row()
                    self.table = None
                    self.buf.clear()
            if tag in BLOCK:
                self.flush()
        del self.stack[index:]

    def handle_data(self, data):
        if self.active(1):
            return
        if self.stack and self.stack[-1][0] == "title":
            self.title.append(data)
        elif not any(t[0] == "head" for t in self.stack):
            self.buf.append(data)

    def read(self, html):
        if html.count("<") > 80000:
            raise ValueError("Too many tags")
        self.feed(html)
        self.close()
        self.flush()
        main = [b for b in self.blocks if b.main]
        return " ".join("".join(self.title).split())[:200], main or self.blocks


def extract(blocks, keyword="", context=2, limit=1800, tables=False):
    key = normal(keyword.strip())
    # A 50g query should not also match 150g or 250g.
    pattern = re.compile((r"(?<!\d)" if key[:1].isdigit() else "") + re.escape(key)
                         + (r"(?!\d)" if key[-1:].isdigit() else ""))

    def matches(value):
        return pattern.search(normal(value)) is not None

    hits = [i for i, b in enumerate(blocks)
            if (not tables or b.row) and (not key or matches(b.text)
                                         or (b.row and matches(b.section)))]
    wanted = set(hits)
    if key:
        for i in hits:
            for j in range(max(0, i - context), min(len(blocks), i + context + 1)):
                if not tables or blocks[j].note:
                    wanted.add(j)
            # Preserve nearby warnings even when they are outside the context window.
            for j in range(max(0, i - 3), min(i + 7, len(blocks))):
                if blocks[j].note and blocks[j].section == blocks[i].section:
                    wanted.add(j)

    def render(indices):
        lines = []
        last_section = None
        remaining = limit
        for i in sorted(indices):
            b = blocks[i]
            prefix = ""
            if b.section and b.section != last_section and not b.section.endswith(b.text):
                prefix = "# " + b.section + "\n"
            last_section = b.section
            line = prefix + ("※ " if b.note and not b.text.startswith("※") else "") + b.text
            lines.append(line)
            remaining -= len(line) + 1
            if remaining < 0:
                break
        return "\n".join(lines)

    text = render(wanted)
    truncated = len(text) > limit
    if truncated and key and hits and not matches(text[:limit]):
        text = render([hits[0]])
        if not matches(text[:limit]):
            text = unicodedata.normalize("NFKC", text)
            hit = pattern.search(text.casefold())
            position = hit.start() if hit else 0
            start = max(0, position - (limit - len(key)) // 2)
            text = text[start:start + limit]
    return dict(matches=len(hits), truncated=truncated, text=text[:limit])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("url", nargs="?", help="Public HTTPS URL")
    source.add_argument("--stdin", action="store_true", help="Read HTML from standard input")
    parser.add_argument("--keyword", "-k", default="", help="Literal phrase (up to 100 characters)")
    parser.add_argument("--tables", action="store_true", help="Return table rows with labels")
    parser.add_argument("--context", type=int, default=2, choices=range(6))
    parser.add_argument("--limit", type=int, default=1800, help="Output text budget (200–12000)")
    args = parser.parse_args()
    if not 200 <= args.limit <= 12000 or len(args.keyword) > 100:
        parser.error("Check --limit and --keyword length")
    if args.stdin:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("HTML exceeds 2 MB")
        url, document, plain = None, decode(raw), False
    else:
        url, document, plain = fetch(args.url)
    if plain:
        title = ""
        blocks = [Block(line.strip(), "", False, False, False)
                  for line in document.splitlines() if line.strip()]
    else:
        title, blocks = Reader().read(document)
    result = extract(blocks, args.keyword, args.context, args.limit, args.tables)
    print(json.dumps(dict(source=url, title=title, **result), ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, OSError, http.client.HTTPException) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
