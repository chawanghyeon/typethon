EXPANDING = r"""
def _argp_expand(text: str, names: list[str], values: list[str]) -> str:
    out: list[str] = []
    rest = text
    while "%" in rest:
        at = rest.find("%")
        out.append(rest[:at])
        rest = rest[at + 1 :]
        if rest.startswith("%"):
            out.append("%")
            rest = rest[1:]
        else:
            end = rest.find(")s")
            found = _argp_index_of(names, rest[1:end]) if rest.startswith("(") and end > 0 else -1
            if found < 0:
                raise ValueError("a text of argparse made at run time holds only %(name)s and %%: " + repr(text))
            out.append(values[found])
            rest = rest[end + 2 :]
    out.append(rest)
    return "".join(out)
"""

LAYOUT = r"""
def _argp_spaced(text: str) -> str:
    out: list[str] = []
    gap = False
    for ch in text:
        if ch in " \t\n\r\f\v":
            gap = True
        else:
            if gap:
                out.append(" ")
            gap = False
            out.append(ch)
    return "".join(out).strip()


def _argp_usage_lines(parts: list[str], edge: int, start: int, width: int) -> list[str]:
    lines: list[str] = []
    line: list[str] = []
    size = start - 1
    for part in parts:
        if size + 1 + len(part) > width and len(line) > 0:
            lines.append(" " * edge + " ".join(line))
            line = []
            size = edge - 1
        line.append(part)
        size += len(part) + 1
    if len(line) > 0:
        lines.append(" " * edge + " ".join(line))
    return lines


def _argp_lay_usage(part: _argp_Part, prog: str, width: int) -> str:
    whole = " ".join([p for p in [prog, part.head] if p != ""])
    if part.head == "" or 7 + len(whole) <= width:
        return "usage: " + whole + "\n\n"
    lines: list[str] = []
    if 4 * (7 + len(prog)) <= 3 * width:
        edge = 8 + len(prog)
        if len(part.options) > 0:
            lines = _argp_usage_lines([prog, *part.options], edge, 7, width)
            lines.extend(_argp_usage_lines(part.positionals, edge, edge, width))
        else:
            lines = _argp_usage_lines([prog, *part.positionals], edge, 7, width)
        lines[0] = lines[0][edge:]
        return "usage: " + "\n".join(lines) + "\n\n"
    lines = _argp_usage_lines([*part.options, *part.positionals], 7, 7, width)
    if len(lines) > 1:
        lines = _argp_usage_lines(part.options, 7, 7, width)
        lines.extend(_argp_usage_lines(part.positionals, 7, 7, width))
    return "usage: " + "\n".join([prog, *lines]) + "\n\n"


def _argp_lay_text(part: _argp_Part, text: str, width: int) -> str:
    edge = " " * part.indent
    if part.kind == 2:
        return "".join([edge + line for line in text.splitlines(True)]) + "\n\n"
    room = max(width - part.indent, 11)
    return textwrap.fill(_argp_spaced(text), room, initial_indent=edge, subsequent_indent=edge) + "\n\n"


def _argp_lay_action(part: _argp_Part, text: str, width: int) -> str:
    place = min(part.longest + 2, min(part.place, max(width - 20, 4)))
    room = place - part.indent - 2
    head = " " * part.indent + part.head
    if text == "":
        return head + "\n"
    beside = len(part.head) <= room
    if text.strip() == "":
        return head + " " * (room - len(part.head) + 2 if beside else 0) + "\n"
    lines = text.splitlines() if part.kind == 4 else textwrap.wrap(_argp_spaced(text), max(width - place, 11))
    out = [head + " " * (room - len(part.head) + 2) if beside else head + "\n"]
    for i in range(len(lines)):
        out.append(" " * (0 if beside and i == 0 else place) + lines[i] + "\n")
    return "".join(out)


def _argp_words(part: _argp_Part, prog: str) -> str | None:
    if part.value >= 0:
        return _argp_text_of(part.value, prog)
    return _argp_text(part.text, prog)


def _argp_lay(part: _argp_Part, prog: str, room: int) -> str:
    width = part.width if part.width > 0 else room
    if part.kind == 5:
        return _argp_lay_usage(part, _argp_text(part.text, prog), width)
    text = _argp_words(part, prog)
    if text is None:
        return _argp_lay_action(part, "", width) if part.kind >= 3 else ""
    if part.kind == 0:
        return text
    if part.kind >= 3:
        return _argp_lay_action(part, text, width)
    return _argp_lay_text(part, text, width)


def _argp_page(parts: list[_argp_Part], count: int, prog: str) -> str:
    width = shutil.get_terminal_size().columns - 2
    page = "".join([_argp_lay(parts[i], prog, width) for i in range(count)])
    if page == "":
        return page
    while "\n\n\n" in page:
        page = page.replace("\n\n\n", "\n\n")
    return page.strip("\n") + "\n"
"""

UNLAID = """
def _argp_page(parts: list[_argp_Part], count: int, prog: str) -> str:
    return prog
"""
