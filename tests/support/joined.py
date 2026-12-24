import re
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache

QUOTED = r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
STRING = re.compile(QUOTED)
MARK = re.compile(rf"{QUOTED}|[{{}};]")
TOKEN = re.compile(rf"{QUOTED}|<\w+(?:/\w+)*\.h>|[A-Za-z_]\w*")
KEYWORDS = frozenset({"enum", "struct", "union", "static", "const"})
DEFINED = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(\w+)", re.MULTILINE)
DIRECTIVE = re.compile(r"[ \t]*#")
OPENS, CLOSES = re.compile(r"[ \t]*#[ \t]*if"), re.compile(r"[ \t]*#[ \t]*endif")
MACRO_CALL = re.compile(r"[A-Z_0-9]+\(.*\)")
ATTRIBUTE = re.compile(r"__attribute__\s*\(\(.*?\)\)")
TAG = re.compile(r"^(?:typedef )?(?:static )?(?:const )?(?:struct|union|enum) (\w+)(?=\s*\{|;)")
ENUM = re.compile(r"(?:typedef )?(?:static )?enum\b[^{;]*\{(.*)\}", re.DOTALL)
MEMBER = re.compile(r"(?:^|,)\s*([A-Za-z_]\w*)")
NESTED = re.compile(r"\([^()]*\)|//[^\n]*|/\*.*?\*/", re.DOTALL)
POINTER = re.compile(r"\(\*(?:const )?(\w+)(?:\[[^\]]*\])*\)")
CALLED = re.compile(r"(\w+)\s*\((?!\*)")
UNNAMED = re.compile(r"(?:static )?(?:const )?(?:struct|union) \{")
LAST = re.compile(r"(\w+)\s*(?:\[[^\]]*\]\s*)*;?\s*$")
POOL = re.compile(r"static const char tt_literals\[\] = (.*);")
POOLED = "static const char tt_literals[];"
LITERAL = re.compile(r"\btt_literal\((\d+), (\d+), ")
PIECE = re.compile(r'\\([0-7]{1,3}|x[0-9a-fA-F]+|.)|([^"\\])|"\s*"?')
ESCAPES = {"n": 10, "t": 9, "r": 13, "a": 7, "b": 8, "f": 12, "v": 11, "0": 0}
MACRO = re.compile(r"^#define (\w+)\(([^)]*)\)((?:.*\\\n)*.*)$", re.MULTILINE)
ASCII = bytes(range(128))


def expanded(code: str) -> str:
    macros: list[tuple[str, list[str], str]] = []
    for name, given, body in MACRO.findall(code):
        params, text = [part.strip() for part in given.split(",")], body.replace("\\\n", "\n").strip()
        if "##" in text or text.startswith("static "):
            macros.append((name, params, text))
    return with_calls_filled(code, macros)


def with_calls_filled(code: str, macros: list[tuple[str, list[str], str]]) -> str:
    known = {name: k for k, (name, _, _) in reversed([*enumerate(macros)]) if f"{name}(" in code}
    if not known:
        return code

    def written(call: re.Match[str]) -> str:
        k = known[call[1]]
        _, params, text = macros[k]
        return with_calls_filled(filled(params, text, call), macros[k + 1 :])

    return re.sub(rf"^[ \t]*({'|'.join(known)})\((.*)\)(;?)$", written, code, flags=re.MULTILINE)


def arguments(text: str) -> list[str]:
    parts, depth = [""], 0
    for c in text:
        depth += (c == "(") - (c == ")")
        if c == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += c
    return [part.strip() for part in parts]


def filled(params: list[str], body: str, call: re.Match[str]) -> str:
    given = dict(zip(params, arguments(call[2]), strict=True))
    text = TOKEN.sub(lambda word: given.get(word[0], word[0]), body.replace("##", " ## "))
    lines = re.sub(r"\s*##\s*", "", text).split("\n")
    margin = min(len(line) - len(line.lstrip()) for line in lines[1:] if line.strip()) if len(lines) > 1 else 0
    return "\n".join([lines[0], *(line[margin:].rstrip() for line in lines[1:])]) + call[3]


@lru_cache(maxsize=1 << 16)
def named_in(item: str) -> frozenset[str]:
    return frozenset(word for word in TOKEN.findall(item) if word[0] not in "\"'<")


def opened(line: str) -> int:
    if "{" not in line and "}" not in line:
        return 0
    text = STRING.sub("", line)
    return text.count("{") - text.count("}")


def ends(line: str, first: bool, depth: int) -> bool:
    shown = line.rstrip()
    whole = shown.endswith((";", "}")) or (first and MACRO_CALL.fullmatch(shown) is not None)
    return line.startswith("}") or (depth == 0 and whole)


def beside(line: str) -> list[str]:
    parts, depth, start = [], 0, 0
    for mark in MARK.finditer(line):
        depth += (mark[0] == "{") - (mark[0] == "}")
        named = mark[0] == "}" and not re.match(r"\s*(?:static|typedef)\b", line[mark.end() :])
        if depth == 0 and mark[0] in ";}" and not named:
            parts.append(line[start : mark.end()])
            start = mark.end()
    return [part for part in (*parts, line[start:]) if part.strip()]


def items_of(code: str) -> list[str]:
    found: list[str] = []
    held = ""
    for part in code.split("\n\n"):
        held = f"{held}\n\n{part}" if held else part
        items, open_item = parted(held)
        if not open_item:
            found += items
            held = ""
    items, rest = parted(held)
    return [*found, *items, *([rest] if rest else [])]


@lru_cache(maxsize=1 << 16)
def parted(code: str) -> tuple[tuple[str, ...], str]:
    found: list[str] = []
    held: list[str] = []
    depth, directive = 0, False
    for line in code.split("\n"):
        if not held:
            depth, directive = 0, DIRECTIVE.match(line) is not None
            if not line.strip():
                continue
        held.append(line)
        if directive:
            depth += (OPENS.match(line) is not None) - (CLOSES.match(line) is not None)
            done = depth == 0 and not line.endswith("\\")
        else:
            depth += opened(line)
            done = ends(line, len(held) == 1, depth)
        if done:
            found += beside(line) if len(held) == 1 and not directive else ["\n".join(held)]
            held = []
    return tuple(found), "\n".join(held)


def named_by_directive(item: str) -> set[str]:
    names = set(DEFINED.findall(item))
    if OPENS.match(item) is None:
        return names
    kept = [line for line in item.split("\n") if not DIRECTIVE.match(line)]
    return names.union(*map(defined_by, items_of("\n".join(kept))))


def after_body(text: str) -> str:
    depth = 0
    for brace in re.finditer(r"[{}]", text):
        depth += 1 if brace[0] == "{" else -1
        if depth == 0:
            return text[brace.end() :]
    return text


def declared(text: str) -> set[str]:
    head = re.split(r"[{=]", after_body(text) if UNNAMED.match(text) else text, maxsplit=1)[0]
    pointer, called = POINTER.search(head), CALLED.search(head)
    if pointer is not None and (called is None or pointer.start() < called.start()):
        return {pointer[1]}
    if called is not None:
        return {called[1]}
    return {found[1] for part in head.split(",") if (found := LAST.search(part.strip())) is not None}


@lru_cache(maxsize=1 << 16)
def defined_by(item: str) -> frozenset[str]:
    if DIRECTIVE.match(item) is not None:
        return frozenset(named_by_directive(item))
    text = ATTRIBUTE.sub("", item)
    tag, members = TAG.match(text), ENUM.match(text)
    names = set() if tag is None else {tag[1]}
    if members is not None:
        names.update(MEMBER.findall(NESTED.sub("", members[1])))
    if text.startswith("typedef") and "{" in text:
        last = LAST.search(text)
        names |= set() if last is None else {last[1]}
    elif tag is None or "{" not in text:
        names |= declared(text)
    return frozenset(names - KEYWORDS)


def decoded(pool: str) -> bytes:
    out = bytearray()
    for escape, plain in PIECE.findall(pool):
        if plain:
            out += plain.encode()
        elif escape and escape[0] in "01234567":
            out.append(int(escape, 8))
        elif escape:
            out.append(int(escape[1:], 16) if escape[0] == "x" else ESCAPES.get(escape, ord(escape)))
    return bytes(out)


class Pool:
    def __init__(self) -> None:
        self.data = bytearray(ASCII)
        self.places: dict[bytes, int] = {b"": 0}

    def place(self, text: bytes) -> int:
        if len(text) == 1 and text[0] < len(ASCII):
            return text[0]
        if text not in self.places:
            self.places[text] = len(self.data)
            self.data += text
        return self.places[text]

    def definition(self) -> str:
        text = "".join(chr(c) if chr(c).isalnum() and c < len(ASCII) else f"\\{c:03o}" for c in self.data)
        return f'static const char tt_literals[] = "{text}";'

    def moved(self, code: str) -> str:
        found = POOL.search(code)
        assert found is not None
        held = decoded(found[1])

        def placed(literal: re.Match[str]) -> str:
            at, size = int(literal[1]), int(literal[2])
            return f"tt_literal({self.place(held[at : at + size])}, {size}, "

        return LITERAL.sub(placed, code[: found.start()] + POOLED + code[found.end() :])


class Part:
    def __init__(self, code: str) -> None:
        self.items = items_of(code)
        self.defined: dict[str, tuple[str, ...]] = {}
        for item in self.items:
            for name in defined_by(item):
                self.defined[name] = (*self.defined.get(name, ()), item)


def differing(parts: list[Part]) -> set[str]:
    texts = Counter(name for part in parts for name in part.defined)
    same = Counter(pair for part in parts for pair in part.defined.items())
    found = {name for (name, _), count in same.items() if count < texts[name]}
    used: dict[str, set[str]] = {}
    for item in {item for part in parts for item in part.items}:
        for name in named_in(item):
            used.setdefault(name, set()).update(defined_by(item))
    for part in parts:
        lacking = texts.keys() - part.defined.keys()
        found |= {name for item in part.items for name in named_in(item) & lacking}
    waiting = list(found)
    while waiting:
        fresh = used.get(waiting.pop(), set()) - found
        found |= fresh
        waiting += fresh
    return found


def forms_of(parts: list[Part], apart: frozenset[str]) -> list[dict[str, int]]:
    uses = {item: sorted(named_in(item) & apart) for part in parts for item in part.items}
    forms = [dict.fromkeys(part.defined.keys() & apart, 0) for part in parts]
    before, count = -1, 0
    while count != before:
        for part, form in zip(parts, forms, strict=True):
            for name in form:
                items = part.defined[name]
                form[name] = hash((form[name], items, *(form.get(used, 0) for item in items for used in uses[item])))
        before, count = count, len({pair for form in forms for pair in form.items()})
    numbers: dict[str, dict[int, int]] = {}
    for form in forms:
        for name, value in form.items():
            known = numbers.setdefault(name, {})
            form[name] = known.setdefault(value, len(known) + 1)
    return forms


def renamed(item: str, form: dict[str, int], names: frozenset[str]) -> str:
    return TOKEN.sub(lambda word: f"{word[0]}_of{form.get(word[0], 0)}" if word[0] in names else word[0], item)


def joined(codes: Iterable[str], entry: str) -> tuple[str, list[str]]:
    pool = Pool()
    parts = [Part(expanded(pool.moved(code))) for code in codes]
    apart = frozenset({entry} | differing(parts))
    written: dict[str, None] = {}
    forms = forms_of(parts, apart)
    for part, form in zip(parts, forms, strict=True):
        for item in part.items:
            names = named_in(item) & apart
            written.setdefault(renamed(item, form, names) if names else item)
    text = "\n".join([*written, ""]).replace(POOLED, pool.definition(), 1)
    return text, [f"{entry}_of{form[entry]}" for form in forms]
