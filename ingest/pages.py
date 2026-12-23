"""Read an RBI PDF page by page: text lines, table rows, footnotes and footers.

Every non-whitespace character on a page ends up in exactly one place: a text
line, a table cell, a footnote line, the footer, a removed footnote marker or a
replaced bullet glyph. The tests use this to prove nothing was lost.
"""

import re
from collections import Counter

import pdfplumber
from pdfplumber.utils import obj_to_edges

# Stands in for a bullet glyph until the text is joined. It is a private-use
# character that does not occur in the PDFs.
BULLET = "\ue000"
BULLET_SEPARATOR = "; "
WINGDINGS_ARROW = "\uf0d8"
CELL_BULLETS = {"•", "−", WINGDINGS_ARROW}

FOOTER_ZONE = 0.85  # page numbers are printed in the bottom 15% of the page
SMALLER = 0.5  # a size this much below another counts as smaller (points)
RAISED = 1.0  # a bottom edge this much above the baseline counts as raised
FOOTNOTE_SMALLER = 1.5  # footnote text is 9-10 pt against 12 pt body text

# Words added around Cards table cells. They are not RBI text.
TRANSACTIONS_LABEL = " - Transactions: "
ACTION_LABEL = " | What the card-issuer must do: "
# Words added around other table cells.
COLUMNS_LABEL = "Columns: "
CELL_SEPARATOR = " | "


def squash(text):
    """Remove all whitespace."""
    return "".join(text.split())


def join_lines(lines):
    """Join wrapped lines. A word broken at its own hyphen gets no extra space."""
    text = ""
    for line in lines:
        line = " ".join(line.split())
        if text and not re.search(r"\w-$", text):
            text += " "
        text += line
    return text


def separate_bullets(text):
    """Write bullets as "; ". A bullet with nothing before it needs no separator."""
    return re.sub(rf"\s*{BULLET}\s*", BULLET_SEPARATOR, text).removeprefix(BULLET_SEPARATOR)


def is_bold(char):
    return "Bold" in char["fontname"]


def visible(chars):
    return [c for c in chars if not c["text"].isspace()]


def body_font_size(pdf):
    """The most common character size in the document: the body text size."""
    sizes = Counter(round(c["size"], 1) for page in pdf.pages for c in visible(page.chars))
    return sizes.most_common(1)[0][0]


# ---------- Tables ----------


def is_white_colour(colour):
    if colour is None:
        return False
    if isinstance(colour, (int, float)):
        return colour >= 0.99
    colour = tuple(colour)
    if len(colour) == 4:  # CMYK: white is no ink
        return all(value <= 0.01 for value in colour)
    return all(value >= 0.99 for value in colour)


def is_white(obj):
    """A rect or line painted only in white (a background box, not a ruling)."""
    if obj["object_type"] == "line":
        painted = [obj.get("stroking_color")]
    else:
        painted = []
        if obj.get("fill"):
            painted.append(obj.get("non_stroking_color"))
        if obj.get("stroke"):
            painted.append(obj.get("stroking_color"))
    return bool(painted) and all(is_white_colour(colour) for colour in painted)


def ruling_objects(page):
    return [obj for obj in page.rects + page.lines if not is_white(obj)]


def find_tables(page):
    """Tables found only from ruling lines that are not white.

    A page with fewer than 2 vertical or 2 horizontal rulings has no table
    (pdfplumber's explicit mode refuses fewer than two lines).
    """
    edges = [edge for obj in ruling_objects(page) for edge in obj_to_edges(obj)]
    vertical = [edge for edge in edges if edge["orientation"] == "v"]
    horizontal = [edge for edge in edges if edge["orientation"] == "h"]
    if len(vertical) < 2 or len(horizontal) < 2:
        return []
    settings = {
        "vertical_strategy": "explicit",
        "horizontal_strategy": "explicit",
        "explicit_vertical_lines": vertical,
        "explicit_horizontal_lines": horizontal,
    }
    return page.find_tables(settings)


def inside(box, outer):
    """Is box inside outer (a table drawn within another table)?"""
    return box[0] >= outer[0] - 1 and box[1] >= outer[1] - 1 and box[2] <= outer[2] + 1 and box[3] <= outer[3] + 1


def extract_table(table, chars, **settings):
    """Cell texts of a table, read from the given characters.

    The same steps as pdfplumber's Table.extract, which always reads all of
    the page's characters; this lets footnote markers be left out first.
    """
    rows = []
    for row in table.rows:
        row_chars = [char for char in chars if in_box(char, row.bbox)]
        texts = []
        for cell in row.cells:
            if cell is None:
                texts.append(None)
                continue
            cell_chars = [char for char in row_chars if in_box(char, cell)]
            texts.append(pdfplumber.utils.extract_text(cell_chars, **settings) if cell_chars else "")
        rows.append(texts)
    return rows


def in_box(char, box):
    """pdfplumber's own rule for whether a character belongs to a cell."""
    x0, top, x1, bottom = box
    middle_x = (char["x0"] + char["x1"]) / 2
    middle_y = (char["top"] + char["bottom"]) / 2
    return x0 <= middle_x < x1 and top <= middle_y < bottom


def table_cells(tables):
    return [cell for table in tables for row in table.rows for cell in row.cells if cell]


def starts_cell_line(char, page_chars, cells):
    """Is this character the first one on its line inside a table cell?"""
    middle_y = (char["top"] + char["bottom"]) / 2
    for cell in cells:
        if in_box(char, cell):
            x0 = cell[0]
            return not any(
                x0 <= other["x0"] < char["x0"]
                and other["top"] < middle_y < other["bottom"]
                and not other["text"].isspace()
                for other in page_chars
            )
    return False


def context(page_chars, start, end):
    """The characters start..end in brackets with 20 characters around them."""
    before = "".join(c["text"] for c in page_chars[max(0, start - 20) : start])
    middle = "".join(c["text"] for c in page_chars[start:end])
    after = "".join(c["text"] for c in page_chars[end : end + 20])
    return f"{before}[[{middle}]]{after}"


def replace_bullet_glyphs(page, tables):
    """Swap each bullet glyph inside a table cell for BULLET; return what was swapped.

    "•", "−" and the Wingdings arrow are bullets. An "o" is a bullet only if it
    is in Courier New, or if it stands alone as the first character of a line
    in a cell (some bullets are printed in the body font).
    """
    chars = page.chars
    cells = table_cells(tables)
    found = []
    for i, char in enumerate(chars):
        if not any(in_box(char, cell) for cell in cells):
            continue
        is_bullet = char["text"] in CELL_BULLETS
        if char["text"] == "o":
            stands_alone = i + 1 == len(chars) or chars[i + 1]["text"].isspace()
            is_bullet = "Courier" in char["fontname"] or (stands_alone and starts_cell_line(char, chars, cells))
        if is_bullet:
            found.append((i, char["text"], context(chars, i, i + 1)))
    for i, _, _ in found:
        chars[i]["text"] = BULLET
    return [{"page": page.page_number, "glyph": glyph, "context": text} for _, glyph, text in found]


def read_cards_table(table, chars, title, page_number):
    """Cards scenario table: one labelled line per scenario (D-016).

    `title` holds scenario title rows (text, page) carried over from the
    previous page. Returns the items and the title rows still waiting for
    their scenario.
    """
    items = []
    title = list(title)
    # The bullet glyphs sit ~5 pt lower than their text. The larger tolerance
    # keeps each bullet at the start of its own line.
    for row in extract_table(table, chars, y_tolerance=8):
        cells = [cell for cell in row if cell]
        if len(cells) == 1:  # a scenario title, which may wrap over two rows
            title.append((cells[0], page_number))
            continue
        transactions, action = cells
        parts = [join_lines([text for text, _ in title]), join_lines(transactions.split("\n")), join_lines(action.split("\n"))]
        source = "".join(parts).replace(BULLET, "")
        # Characters are counted on the page they were printed on.
        by_page = {}
        for text, page in title:
            by_page[page] = by_page.get(page, "") + text.replace(BULLET, "")
        by_page[page_number] = by_page.get(page_number, "") + "".join(parts[1:]).replace(BULLET, "")
        parts = [separate_bullets(part) for part in parts]
        text = parts[0] + TRANSACTIONS_LABEL + parts[1] + ACTION_LABEL + parts[2]
        added = Counter(squash(TRANSACTIONS_LABEL + ACTION_LABEL))
        added[";"] += sum(part.count(BULLET_SEPARATOR) for part in parts)
        items.append({"text": text, "source": source, "source_by_page": by_page, "added": added, "markers": []})
        title = []
    return items, title


def cell_text(cell):
    lines = (cell or "").split("\n")
    return separate_bullets(join_lines(lines)), join_lines(lines).replace(BULLET, "")


def merged_cell_owner(table, row_index, column_index):
    """The cell above that spans down into this empty slot, as (row, column)."""
    row_box = table.rows[row_index].bbox
    middle_y = (row_box[1] + row_box[3]) / 2
    for above in range(row_index - 1, -1, -1):
        cell = table.rows[above].cells[column_index]
        if cell:
            return (above, column_index) if cell[3] > middle_y else None
    return None


def spanned_from_left(table, row_index, column_index):
    """Is this empty slot covered by a cell to its left (a cell spanning columns)?"""
    cells = table.rows[row_index].cells
    column_x0 = table.columns[column_index].bbox[0]
    for left in range(column_index - 1, -1, -1):
        if cells[left]:
            return cells[left][2] > column_x0 + 1
    return False


def read_rows(table, page_number, chars, markers):
    """Every row as a list of cell texts. A merged cell is copied into every
    row it spans; a cell spanning columns is written once.

    Returns rows, copied cells and the footnote markers found in each row.
    """
    raw = extract_table(table, chars)
    rows = []
    copies = []
    row_markers = []
    for r, row in enumerate(table.rows):
        row_markers.append([m["number"] for m in markers if in_box(m["chars"][0], row.bbox)])
        cells = []
        for c, box in enumerate(row.cells):
            if box:
                text, source = cell_text(raw[r][c])
                cells.append({"text": text, "source": source, "copied": False})
                continue
            owner = merged_cell_owner(table, r, c)
            if owner:
                text, _ = cell_text(raw[owner[0]][owner[1]])
                cells.append({"text": text, "source": "", "copied": True})
                copies.append({"page": page_number, "row": r + 1, "column": c + 1, "value": text})
            elif not spanned_from_left(table, r, c):
                cells.append({"text": "", "source": "", "copied": False})
        rows.append(cells)
    return rows, copies, row_markers


def row_is_bold(table, page, row_index):
    chars = visible(c for c in page.chars if any(in_box(c, box) for box in table.rows[row_index].cells if box))
    return bool(chars) and all(is_bold(c) for c in chars if c["text"] != BULLET)


# ---------- Footers, footnotes and markers ----------


def find_footer(lines, page):
    """The bottom line of the page if it holds only a page number."""
    if not lines:
        return None
    last = max(lines, key=lambda line: line["bottom"])
    if re.fullmatch(r"\d+", squash(last["text"])) and last["top"] > page.height * FOOTER_ZONE:
        return last
    return None


def small_digit_runs(line):
    """Runs of digits printed smaller than the line's text and raised above it."""
    chars = visible(line["chars"])
    largest = max(c["size"] for c in chars)
    baseline = max(c["bottom"] for c in chars if c["size"] > largest - SMALLER)
    runs = []
    run = []
    for char in line["chars"]:
        small_raised = char["size"] < largest - SMALLER and char["bottom"] < baseline - RAISED
        if char["text"].isdigit() and small_raised:
            run.append(char)
            continue
        if run:
            runs.append(run)
        run = []
    if run:
        runs.append(run)
    return runs


def ordinal_suffixes(line, page_chars):
    """Raised small letters right after a number ("31st"): kept as text."""
    found = []
    chars = line["chars"]
    largest = max(c["size"] for c in visible(chars))
    for i, char in enumerate(chars):
        if char["text"].isalpha() and char["size"] < largest - SMALLER and i and chars[i - 1]["text"].isdigit():
            end = i
            while end < len(chars) and chars[end]["text"].isalpha() and chars[end]["size"] < largest - SMALLER:
                end += 1
            start = page_chars.index(char)
            found.append(context(page_chars, start, start + end - i))
    return found


def is_small_line(line, body_size):
    """Footnote-sized: every character at least FOOTNOTE_SMALLER below the body size."""
    return all(c["size"] <= body_size - FOOTNOTE_SMALLER for c in visible(line["chars"]))


def leading_footnote_number(line, body_size):
    """The number a footnote line starts with: small digits, then a space, a
    gap or a change of size (or nothing). None if the line does not start that way."""
    if not is_small_line(line, body_size):
        return None
    chars = line["chars"]
    run = []
    for char in chars:
        if char["text"].isdigit() and (not run or abs(char["size"] - run[0]["size"]) < 0.1):
            run.append(char)
        else:
            break
    if not run:
        return None
    rest = chars[len(run) :]
    if rest:
        separated = (
            rest[0]["text"].isspace()
            or abs(rest[0]["size"] - run[0]["size"]) >= 0.1
            or rest[0]["x0"] - run[-1]["x1"] > 1
        )
        if not separated:
            return None  # e.g. "2026dated" is not a footnote number
    return "".join(c["text"] for c in run)


def char_key(char):
    return (round(char["x0"], 2), round(char["top"], 2), char["text"])


def read_footnote_area(lines, cell_lines, page_number, body_size):
    """Find the footnote area at the bottom of the page and the markers above it.

    The area is the block of small lines just above the footer, starting at its
    first line that begins with a footnote number that is also a marker number
    in the body. Returns (area top or None, footnote numbers, markers, notes).
    """
    block_start = len(lines)
    while block_start > 0 and is_small_line(lines[block_start - 1], body_size):
        block_start -= 1

    candidates = []  # (line, run) for every small raised digit run above the block or in a table
    for line in lines[:block_start] + cell_lines:
        for run in small_digit_runs(line):
            candidates.append((line, run))
    candidate_numbers = {"".join(c["text"] for c in run) for _, run in candidates}

    area_start = None
    for index in range(block_start, len(lines)):
        if leading_footnote_number(lines[index], body_size) in candidate_numbers:
            area_start = index
            break
    notes = {
        "page": page_number,
        "unexplained_small_lines": [line["text"] for line in lines[block_start : area_start or len(lines)]],
    }
    if area_start is None:
        return None, set(), [], notes

    numbers = set()
    for line in lines[area_start:]:
        number = leading_footnote_number(line, body_size)
        if number in candidate_numbers:
            numbers.add(number)
    markers = []
    kept_small_digits = []
    for line, run in candidates:
        number = "".join(c["text"] for c in run)
        if number in numbers:
            markers.append({"number": number, "chars": run, "line": line})
        else:
            kept_small_digits.append(number)
    notes["kept_small_digits"] = kept_small_digits
    return lines[area_start]["top"], numbers, markers, notes


def close_marker_gaps(page_chars, markers):
    """Widen the character before each marker by the marker's width.

    Without this, the gap a removed marker leaves is read as a space
    ("Board8," would become "Board ,"). A gap that was already there before
    the marker stays, so "8. 1[Each" still reads "8. [Each".
    """
    for marker in markers:
        first, last = marker["chars"][0], marker["chars"][-1]
        index = page_chars.index(first)
        previous = page_chars[index - 1] if index else None
        if previous and not previous["text"].isspace() and abs(previous["bottom"] - first["bottom"]) < first["size"]:
            previous["x1"] += last["x1"] - first["x0"]


# ---------- One page ----------


def read_page(page, body_size, table_style, pending_title):
    """Return the page's items in reading order plus what was removed.

    Item kinds: "text", "table", "table_rows", "footnote", "footer".
    "table_rows" items are turned into text later; see table_items().
    `pending_title` carries a Cards scenario title over a page break.
    """
    page_number = page.page_number
    source = Counter(squash("".join(c["text"] for c in page.chars)))
    found = find_tables(page)
    # A table drawn inside another one would count its characters twice.
    tables = [t for t in found if not any(o is not t and inside(t.bbox, o.bbox) for o in found)]
    nested = [t.bbox for t in found if t not in tables]
    bullets = replace_bullet_glyphs(page, tables)
    cells = table_cells(tables)
    cell_chars = {char_key(c) for c in page.chars if any(in_box(c, cell) for cell in cells)}

    def text_lines(keep):
        filtered = page.filter(lambda obj: obj["object_type"] != "char" or keep(obj))
        return [line for line in filtered.extract_text_lines(return_chars=True) if squash(line["text"])]

    all_lines = text_lines(lambda char: char_key(char) not in cell_chars)
    cell_lines = text_lines(lambda char: char_key(char) in cell_chars)
    footer = find_footer(all_lines, page)
    lines = [line for line in all_lines if line is not footer]
    area_top, footnote_numbers, markers, footnote_check = read_footnote_area(lines, cell_lines, page_number, body_size)

    marker_records = []
    for marker in markers:
        start = page.chars.index(marker["chars"][0])
        end = page.chars.index(marker["chars"][-1]) + 1
        marker_records.append(
            {
                "number": marker["number"],
                "page": page_number,
                "line_top": marker["line"]["top"],
                "line_bottom": marker["line"]["bottom"],
                "in_table": any(in_box(marker["chars"][0], cell) for cell in cells),
                "context": context(page.chars, start, end),
            }
        )
    text_markers = [m for m in marker_records if not m["in_table"]]
    table_markers = [m for m in markers if any(in_box(m["chars"][0], cell) for cell in cells)]
    marker_chars = {char_key(c) for marker in markers for c in marker["chars"]}
    close_marker_gaps(page.chars, markers)
    ordinals = [text for line in lines for text in ordinal_suffixes(line, page.chars)]

    items = []
    for line in text_lines(lambda char: char_key(char) not in cell_chars and char_key(char) not in marker_chars):
        if footer is not None and abs(line["top"] - footer["top"]) < 1 and line["text"].strip() == footer["text"].strip():
            kind = "footer"
        elif area_top is not None and line["top"] >= area_top - 0.5:
            kind = "footnote"
        else:
            kind = "text"
        chars = visible(line["chars"])
        items.append(
            {
                "kind": kind,
                "page": page_number,
                "text": line["text"],
                "source": line["text"],
                "x0": line["x0"],
                "top": line["top"],
                "bottom": line["bottom"],
                "size": max(c["size"] for c in chars),
                "bold": all(is_bold(c) for c in chars),
                "letters_bold": all(is_bold(c) for c in chars if c["text"].isalpha()),
                # A marker belongs to the line it was printed in.
                "markers": [
                    m["number"] for m in text_markers if m["line_top"] < line["bottom"] and line["top"] < m["line_bottom"]
                ],
            }
        )
        if kind == "footnote":
            number = leading_footnote_number(line, body_size)
            items[-1]["starts_footnote"] = number if number in footnote_numbers else None

    chars_without_markers = [c for c in page.chars if char_key(c) not in marker_chars]
    copies = []
    for table in tables:
        top = table.bbox[1]
        if table_style == "scenarios":
            rows, pending_title = read_cards_table(table, chars_without_markers, pending_title, page_number)
            for row in rows:
                items.append({"kind": "table", "page": page_number, "top": top, "x0": table.bbox[0], **row})
        else:
            rows, table_copies, row_markers = read_rows(table, page_number, chars_without_markers, table_markers)
            copies.extend(table_copies)
            items.append(
                {
                    "kind": "table_rows",
                    "page": page_number,
                    "top": top,
                    "x0": table.bbox[0],
                    "rows": rows,
                    "row_markers": row_markers,
                    "bold_header": row_is_bold(table, page, 0),
                }
            )
    items.sort(key=lambda item: item["top"])

    footnote_check["markers"] = sorted({m["number"] for m in marker_records}, key=int)
    footnote_check["footnotes"] = sorted(footnote_numbers, key=int)
    return {
        "page": page_number,
        "items": items,
        "markers": marker_records,
        "bullets": bullets,
        "copies": copies,
        "nested_tables": nested,
        "ordinals": ordinals,
        "source": source,
        "footnote_check": footnote_check,
        "pending_title": pending_title,
    }


def table_items(table, continued):
    """Turn a table's rows into text items: the header once, then one line per row.

    A table continued from the previous page has no header row of its own.
    """
    rows = table["rows"]
    items = []
    for index, cells in enumerate(rows):
        header = index == 0 and table["bold_header"] and not continued
        text = CELL_SEPARATOR.join(cell["text"] for cell in cells)
        added = Counter("|" * (len(cells) - 1))
        added[";"] += sum(cell["text"].count(BULLET_SEPARATOR) for cell in cells)
        for cell in cells:
            if cell["copied"]:
                added.update(squash(cell["text"]))
        if header:
            text = COLUMNS_LABEL + text
            added.update(squash(COLUMNS_LABEL))
        items.append(
            {
                "kind": "table",
                "page": table["page"],
                "top": table["top"],
                "x0": table["x0"],
                "text": text,
                "source": "".join(cell["source"] for cell in cells),
                "added": added,
                "header": header,
                "markers": table["row_markers"][index],
            }
        )
    return items


def read_pdf(pdf_path, table_style):
    """Read every page. Returns pages (see read_page) and the body text size."""
    with pdfplumber.open(pdf_path) as pdf:
        body_size = body_font_size(pdf)
        pages = []
        pending_title = []
        for page in pdf.pages:
            pages.append(read_page(page, body_size, table_style, pending_title))
            pending_title = pages[-1]["pending_title"]
    if pending_title:
        raise ValueError(f"Scenario title with no scenario at the end of {pdf_path}: {pending_title}")
    return pages, body_size
