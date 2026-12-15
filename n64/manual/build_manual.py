#!/usr/bin/env python3
"""build_manual.py - makes "NES Emulator Manual.pdf" from "NES Emulator Manual.md", beside this file.

    python n64/manual/build_manual.py            (needs PyMuPDF 1.24 or later)

The Markdown is a small, fixed subset: # title, ## chapter, ### section, paragraphs, "- " and "1. " lists,
| pipe | tables |, ```fenced code```, ![caption](picture.png) on a line of its own, and `code`, **bold** and
*italic* inside a line. The pages are US Letter (8.5 x 11 in): a title page, a contents page with each
chapter's page, then the chapters one after another, each page numbered at its foot.
(No filled backgrounds: the layout engine painted a table header's fill over other rows.)
"""
import html
import io
import re
import sys
import unicodedata
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "NES Emulator Manual.md"
OUT = HERE / "NES Emulator Manual.pdf"
PAGE = pymupdf.paper_rect("letter")
BODY = PAGE + (54, 54, -54, -64)          # the text's area: 0.75 in margins, a little more at the foot

CSS = """
* { font-family: sans-serif; }
body { font-size: 10.5pt; line-height: 1.35; color: #1a1a24; }
h1 { font-size: 26pt; color: #1b2a6b; margin: 0 0 6pt 0; }
h2 { font-size: 16pt; color: #1b2a6b; margin: 16pt 0 6pt 0; border-bottom: 1px solid #c8a032; }
h3 { font-size: 12.5pt; color: #6b1b20; margin: 12pt 0 4pt 0; }
p { margin: 0 0 6pt 0; }
ul, ol { margin: 0 0 6pt 0; }
li { margin: 0 0 2pt 0; }
code { font-family: monospace; font-size: 9.5pt; color: #333355; }
pre { font-family: monospace; font-size: 9pt; border-left: 3px solid #c8a032; padding: 4pt 8pt; margin: 0 0 8pt 0; }
table { border-collapse: collapse; margin: 2pt 0 10pt 0; width: 100%; }
th { color: #1b2a6b; border-bottom: 2px solid #1b2a6b; text-align: left; padding: 3pt 5pt; font-size: 9.5pt; }
td { border-bottom: 1px solid #d0d4e0; padding: 3pt 5pt; font-size: 9.5pt; vertical-align: top; }
.caption { font-size: 9pt; color: #555566; text-align: center; margin: 2pt 0 10pt 0; }
.figure { text-align: center; margin: 6pt 0 0 0; }
"""


def inline(text):
    """`code`, **bold** and *italic* inside a line, the rest escaped."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append("<code>" + html.escape(part[1:-1]) + "</code>")
            continue
        part = html.escape(part)
        part = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", part)
        part = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<i>\1</i>", part)
        out.append(part)
    return "".join(out)


def chapters(lines):
    """The title and the chapters: [(heading, [lines])]. The title is the one "# " line."""
    title, found, current = "", [], None
    for line in lines:
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            current = (line[3:].strip(), [])
            found.append(current)
        elif current is not None:
            current[1].append(line)
    return title, found


def to_html(heading, lines):
    """One chapter as HTML."""
    out, i = [f"<h2>{inline(heading)}</h2>"], 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
        elif line.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(html.escape(lines[i].rstrip()))
                i += 1
            i += 1
            out.append("<pre>" + "<br/>".join(code) + "</pre>")
        elif line.startswith("### "):
            out.append(f"<h3>{inline(line[4:])}</h3>")
            i += 1
        elif m := re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line):
            out.append(f'<p class="figure"><img src="{html.escape(m.group(2))}" width="384" height="288"/></p>'
                       f'<p class="caption">{inline(m.group(1))}</p>')
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            table = ["<table>", "<tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr>"]
            table += ["<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>" for row in rows[1:]]
            out.append("".join(table) + "</table>")
        elif re.match(r"^(- |\d+\. )", line):
            ordered = not line.startswith("- ")
            items = []
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i]):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i].rstrip()))
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(t)}</li>" for t in items) + f"</{tag}>")
        else:
            para = [line]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^(```|#|\||- |\d+\. |!\[)", lines[i]):
                para.append(lines[i].rstrip())
                i += 1
            out.append("<p>" + inline(" ".join(para)) + "</p>")
    return "".join(out)


def write_story(writer, story):
    """Lays the story out page after page; the number of pages it took."""
    pages, more = 0, True
    while more:
        device = writer.begin_page(PAGE)
        more, _ = story.place(BODY)
        story.draw(device)
        writer.end_page()
        pages += 1
    return pages


def render(story_html, archive):
    """A document of story_html laid out page after page."""
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    write_story(writer, pymupdf.Story(html=story_html, user_css=CSS, archive=archive))
    writer.close()
    return pymupdf.open("pdf", buffer.getvalue())


def build():
    title, found = chapters(SOURCE.read_text(encoding="utf-8").splitlines())
    archive = pymupdf.Archive(str(HERE))
    cover = (f'<div style="text-align:center"><p style="margin-top:90pt"></p>'
             f'<p class="figure"><img src="start-logo.png" width="420" height="315"/></p>'
             f'<h1 style="margin-top:24pt">{html.escape(title)}</h1>'
             f'<p style="font-size:13pt; color:#555566">User manual</p>'
             f'<p style="margin-top:90pt; font-size:10pt; color:#555566">Built with LibPureMetal64 and PureMetal Forge.'
             f' PureMetal Forge is on the Microsoft Store.</p></div>')
    doc = render(cover, archive)
    if len(doc) != 1:
        raise SystemExit("build_manual: the title page does not fit on one page")
    # the chapters flow on, one after another; the contents (page 2) takes each one's page from where its heading
    # landed, read back from the laid-out pages
    body = render("".join(to_html(heading, lines) for heading, lines in found), archive)
    rows, at = [], 0
    for heading, _ in found:
        while at < len(body) and not any(unicodedata.normalize("NFKC", line).strip() == heading   # ("fi" set as one letter)
                                         for line in body[at].get_text().splitlines()):
            at += 1
        if at == len(body):
            raise SystemExit(f"build_manual: the chapter {heading!r} was not found in the pages")
        rows.append(f"<tr><td>{inline(heading)}</td><td style='text-align:right'>{at + 3}</td></tr>")
    contents = render("<h2>Contents</h2><table>" + "".join(rows) + "</table>", archive)
    if len(contents) != 1:
        raise SystemExit("build_manual: the contents do not fit on one page")
    doc.insert_pdf(contents)
    doc.insert_pdf(body)
    for number, page in enumerate(doc, 1):
        if number > 1:
            page.insert_textbox(pymupdf.Rect(0, PAGE.height - 40, PAGE.width, PAGE.height - 20), f"{title}  -  {number}",
                                fontsize=8, color=(0.4, 0.4, 0.45), align=pymupdf.TEXT_ALIGN_CENTER)
    doc.set_metadata({"title": title + " - User Manual", "author": "PureMetal Forge", "creator": "PureMetal Forge",
                      "producer": "PyMuPDF", "subject": "NES games on a Nintendo 64 with a SummerCart64"})
    doc.save(str(OUT), garbage=3, deflate=True)
    print(f"{OUT.name}: {len(doc)} pages")


if __name__ == "__main__":
    sys.exit(build())
