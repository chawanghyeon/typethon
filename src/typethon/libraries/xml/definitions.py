from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Final, Self

from typethon import borrow, inout, own
from typethon.libraries.xml.parts.definitions import (
    AMPLIFIED,
    AMPLIFIED_FROM,
    AMPLIFIED_MOST,
    BINARY,
    DUPLICATE,
    INVALID,
    NO_ELEMENT,
    PREDEFINED,
    UNBOUND,
    UNCLOSED,
    UNDEFINED,
    XML_SPACE,
    Attribute,
    ParseError,
    Prolog,
    Tag,
    binding_problem,
    check_epilogue,
    closing_end,
    comment_end,
    document_text,
    escaped_html_value,
    escaped_text,
    escaped_value,
    fail,
    fail_saying,
    mark_width,
    numbered,
    one_line_end,
    other_instruction_end,
    read_prolog,
    read_tag,
    reference_end,
    run_end,
    section_end,
    section_start,
)
from typethon.libraries.xml.paths.definitions import Spots, Step, fits, is_plain_path, path_steps

PYTHON: Final = 311
BLANKS: Final = ""
EMPTY_TAGS: Final = "br"
TAGS_ONLY: Final = 0
RAW_TAGS: Final = "script style"
PLAIN: Final = 0
COMMENT: Final = 1
INSTRUCTION: Final = 2
NUMBERS: list[int] = [0]
PREFIXES: dict[str, str] = {
    "http://www.w3.org/XML/1998/namespace": "xml",
    "http://www.w3.org/1999/xhtml": "html",
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf",
    "http://schemas.xmlsoap.org/wsdl/": "wsdl",
    "http://www.w3.org/2001/XMLSchema": "xs",
    "http://www.w3.org/2001/XMLSchema-instance": "xsi",
    "http://purl.org/dc/elements/1.1/": "dc",
}


def next_number() -> int:
    NUMBERS[0] += 1
    return NUMBERS[0]


class Element:
    def __init__(self, tag: str, /, attrib: dict[str, str] | None = None, **extra: str) -> None:
        given: dict[str, str] = {}
        if attrib is not None:
            for key in attrib:
                given[key] = attrib[key]
        for key in extra:
            given[key] = extra[key]
        self.tag: str = tag
        self.attrib: dict[str, str] = given
        self.text: str | None = None
        self.tail: str | None = None
        self.ttw__held: list[Element] = []
        self.ttw__kind: int = PLAIN
        self.ttw__number: int = next_number()

    def makeelement(self, tag: str, attrib: dict[str, str]) -> Element:
        return Element(tag, attrib)

    def __len__(self) -> int:
        return len(self.ttw__held)

    def __iter__(self) -> Iterator[Element]:
        for child in self.ttw__held:
            yield child

    def __getitem__(self, index: int) -> borrow[Element]:
        return self.ttw__held[self.ttw__child_at(index, "child index out of range")]

    def __setitem__(self: inout[Self], index: int, element: own[Element]) -> None:
        at = self.ttw__child_at(index, "child assignment index out of range")
        element.ttw__number = next_number()
        self.ttw__held[at] = element

    def __delitem__(self: inout[Self], index: int) -> None:
        del self.ttw__held[self.ttw__child_at(index, "child assignment index out of range")]

    def ttw__child_at(self, index: int, message: str) -> int:
        at = index + len(self.ttw__held) if index < 0 else index
        if at < 0 or at >= len(self.ttw__held):
            raise IndexError(message)
        return at

    def append(self: inout[Self], subelement: own[Element]) -> None:
        subelement.ttw__number = next_number()
        self.ttw__held.append(subelement)

    def extend(self: inout[Self], elements: own[list[Element]]) -> None:
        elements.reverse()
        while len(elements) > 0:
            self.append(elements.pop())

    def insert(self: inout[Self], index: int, subelement: own[Element]) -> None:
        subelement.ttw__number = next_number()
        self.ttw__held.insert(index, subelement)

    def remove(self: inout[Self], subelement: Element) -> None:
        self.ttw__remove_number(subelement.ttw__number)

    def ttw__remove_number(self: inout[Self], number: int) -> None:
        for i in range(len(self.ttw__held)):
            if self.ttw__held[i].ttw__number == number:
                del self.ttw__held[i]
                return
        if PYTHON >= 314:
            raise ValueError("Element.remove(x): element not found")
        raise ValueError("list.remove(x): x not in list")

    def clear(self: inout[Self]) -> None:
        self.attrib.clear()
        self.ttw__held.clear()
        self.text = None
        self.tail = None

    def get(self, key: str, default: str | None = None) -> str | None:
        return self.attrib[key] if key in self.attrib else default

    def ttw__get_or(self, key: str, default: str) -> str:
        return self.attrib[key] if key in self.attrib else default

    def set(self: inout[Self], key: str, value: str) -> None:
        self.attrib[key] = value

    def keys(self) -> list[str]:
        return list(self.attrib)

    def items(self) -> list[tuple[str, str]]:
        return list(self.attrib.items())

    def itertext(self) -> Iterator[str]:
        parts: list[str] = []
        gather_text(self, parts)
        yield from parts

    def find(self, path: str, namespaces: dict[str, str] | None = None) -> borrow[Element | None]:
        if is_plain_path(path) and not has_names(namespaces):
            for child in self.ttw__held:
                if child.tag == path:
                    return child
            return None
        return self.ttw__first_of(self.ttw__spots_of(path, namespaces))

    def findtext(self, path: str, default: str | None = None, namespaces: dict[str, str] | None = None) -> str | None:
        found = self.find(path, namespaces)
        if found is None:
            return default
        return found.text if found.text is not None else ""

    def ttw__findtext_or(self, path: str, default: str, namespaces: dict[str, str] | None = None) -> str:
        found = self.find(path, namespaces)
        if found is None:
            return default
        return found.text if found.text is not None else ""

    def ttw__spots_in(self, tag: str | None = None) -> Spots:
        out = Spots(False)
        wanted = None if tag == "*" else tag
        if wanted is None or self.tag == wanted:
            out.found.append(0)
        gather_below(self, wanted, 0, out)
        return out

    def ttw__spots_of(self, path: str, namespaces: dict[str, str] | None = None) -> Spots:
        out = Spots(True)
        if is_plain_path(path) and not has_names(namespaces):
            for i in range(len(self.ttw__held)):
                if self.ttw__held[i].tag == path:
                    out.found.append(out.node(0, i, self.ttw__held[i].ttw__number))
            return out
        names: dict[str, str] = {}
        if namespaces is not None:
            for prefix in namespaces:
                names[prefix] = namespaces[prefix]
        if path == "":
            return out
        out.found.append(0)
        for step in path_steps(path, names):
            take_step(self, step, out)
        return out

    def ttw__spots_here(self) -> list[list[int]]:
        return [[i, self.ttw__held[i].ttw__number] for i in range(len(self.ttw__held))]

    def ttw__place_of(self, spot: list[int], at: int) -> int:
        start = min(spot[at], len(self.ttw__held) - 1)
        for i in range(start, -1, -1):
            if self.ttw__held[i].ttw__number == spot[at + 1]:
                return i
        for i in range(start + 1, len(self.ttw__held)):
            if self.ttw__held[i].ttw__number == spot[at + 1]:
                return i
        raise RuntimeError(
            "typethon: the loop reached an element that its body already took out of the tree; "
            "loop over `list(...)` of the parents first, or take the elements out after the loop"
        )

    def ttw__at_spot(self, spot: list[int], at: int = 0) -> borrow[Element]:
        if at >= len(spot):
            return self
        return self.ttw__held[self.ttw__place_of(spot, at)].ttw__at_spot(spot, at + 2)

    def ttw__first_of(self, spots: Spots) -> borrow[Element | None]:
        if len(spots) == 0:
            return None
        return self.ttw__at_spot(spots[0])


def has_names(namespaces: dict[str, str] | None) -> bool:
    return namespaces is not None and len(namespaces) > 0


def gather_text(element: Element, out: inout[list[str]]) -> None:
    if TAGS_ONLY == 1 and element.ttw__kind != PLAIN:
        return
    if element.text is not None and element.text != "":
        out.append(element.text)
    for child in element.ttw__held:
        gather_text(child, out)
        if child.tail is not None and child.tail != "":
            out.append(child.tail)


def gather_below(element: Element, tag: str | None, at: int, out: inout[Spots]) -> None:
    for i in range(len(element.ttw__held)):
        node = out.node(at, i, element.ttw__held[i].ttw__number)
        if tag is None or element.ttw__held[i].tag == tag:
            out.found.append(node)
        gather_below(element.ttw__held[i], tag, node, out)


def take_children(root: Element, step: Step, spots: inout[Spots]) -> None:
    for at in spots.taken():
        element = root.ttw__at_spot(spots.path(at))
        for i in range(len(element.ttw__held)):
            if step.kind == "*" or fits(element.ttw__held[i].tag, step.tag):
                spots.found.append(spots.node(at, i, element.ttw__held[i].ttw__number))


def take_descendants(root: Element, step: Step, spots: inout[Spots]) -> None:
    for at in spots.taken():
        gather_below(root.ttw__at_spot(spots.path(at)), None, at, spots)
    if step.tag != "*":
        keep_where(root, spots, lambda element: fits(element.tag, step.tag))


def keep_where(root: Element, spots: inout[Spots], wanted: Callable[[Element], bool]) -> None:
    for at in spots.taken():
        if wanted(root.ttw__at_spot(spots.path(at))):
            spots.found.append(at)


def number_at(parent: Element, tag: str, index: int) -> int:
    numbers = [child.ttw__number for child in parent.ttw__held if child.tag == tag]
    at = index + len(numbers) if index < 0 else index
    return numbers[at] if 0 <= at and at < len(numbers) else 0


def take_index(root: Element, step: Step, spots: inout[Spots]) -> None:
    known: dict[tuple[int, str], int] = {}
    for at in spots.taken():
        if at == 0:
            continue
        tag = root.ttw__at_spot(spots.path(at)).tag
        parent = spots.parent(at)
        if (parent, tag) not in known:
            known[(parent, tag)] = number_at(root.ttw__at_spot(spots.path(parent)), tag, step.index)
        if known[(parent, tag)] == spots.number(at):
            spots.found.append(at)


def whole_text(element: Element) -> str:
    parts: list[str] = []
    gather_text(element, parts)
    return "".join(parts)


def meets(element: Element, step: Step) -> bool:
    if step.kind == "key":
        return step.tag in element.attrib
    if step.kind == "key-value":
        return step.tag in element.attrib and (element.attrib[step.tag] == step.value) != step.negated
    if step.kind == "child":
        return any(fits(child.tag, step.tag) for child in element.ttw__held)
    if step.tag == "":
        return (whole_text(element) == step.value) != step.negated
    return any(
        fits(child.tag, step.tag) and (whole_text(child) == step.value) != step.negated for child in element.ttw__held
    )


def take_step(root: Element, step: Step, spots: inout[Spots]) -> None:
    if step.kind == "/" or step.kind == "*":
        take_children(root, step, spots)
    elif step.kind == "//":
        take_descendants(root, step, spots)
    elif step.kind == "..":
        spots.take_parents()
    elif step.kind == "index":
        take_index(root, step, spots)
    elif step.kind != ".":
        keep_where(root, spots, lambda element: meets(element, step))


def SubElement(
    parent: inout[Element], tag: str, /, attrib: dict[str, str] | None = None, **extra: str
) -> borrow[Element]:
    made = Element(tag, attrib)
    for key in extra:
        made.attrib[key] = extra[key]
    parent.ttw__held.append(made)
    return parent.ttw__held[-1]


def Comment(text: str | None = None) -> Element:
    made = Element("")
    made.ttw__kind = COMMENT
    made.text = text
    return made


def ProcessingInstruction(target: str, text: str | None = None) -> Element:
    made = Element("")
    made.ttw__kind = INSTRUCTION
    made.text = f"{target} {text}" if text is not None and text != "" else target
    return made


def PI(target: str, text: str | None = None) -> Element:
    return ProcessingInstruction(target, text)


def spaced(text: str) -> str:
    return text.replace("\n", " ").replace("\t", " ").replace("\r", " ")


class Builder:
    def __init__(self, text: str, prolog: own[Prolog]) -> None:
        self.source: str = text
        self.prolog: Prolog = prolog
        self.open: list[Element] = []
        self.names: list[str] = []
        self.data: list[str] = []
        self.bound: list[str] = ["xml"]
        self.uris: dict[str, list[str]] = {"xml": [XML_SPACE]}
        self.expanded_size: int = 0
        self.marks: list[int] = []
        self.roots: list[Element] = []

    def flush(self: inout[Self]) -> None:
        if len(self.data) == 0:
            return
        text = "".join(self.data)
        self.data.clear()
        top = self.open[-1]
        if len(top.ttw__held) == 0:
            top.text = text
        else:
            top.ttw__held[-1].tail = text

    def uri_of(self, prefix: str) -> str | None:
        if prefix not in self.uris or len(self.uris[prefix]) == 0:
            return None
        return self.uris[prefix][-1]

    def bind(self: inout[Self], prefix: str, uri: str, start: int) -> None:
        problem = binding_problem(prefix, uri)
        if problem != 0:
            fail(self.source, start, problem)
        self.bound.append(prefix)
        self.uris.setdefault(prefix, []).append(uri)

    def unbind(self: inout[Self]) -> None:
        kept = self.marks.pop()
        while len(self.bound) > kept:
            self.uris[self.bound.pop()].pop()

    def expanded(self, name: str, start: int, is_key: bool) -> str:
        prefix, colon, local = name.partition(":")
        if colon == "":
            uri = None if is_key else self.uri_of("")
            return name if uri is None or uri == "" else "{" + uri + "}" + name
        uri = self.uri_of(prefix)
        if uri is None:
            fail(self.source, start, UNBOUND)
        return "{" + uri + "}" + local

    def held_entity(self: inout[Self], name: str, amp: int, start: int, in_value: bool) -> str:
        held = self.prolog.entities[name]
        if "<" in held or "&" in held:
            raise NotImplementedError(f"typethon's ElementTree does not expand the entity `{name}`, which holds markup")
        if not in_value and "]]>" in held:
            fail(self.source, amp, INVALID)
        self.expanded_size += len(held)
        size = self.expanded_size + amp
        if size >= AMPLIFIED_FROM and size > AMPLIFIED_MOST * amp:
            fail(self.source, start, AMPLIFIED)
        return spaced(held) if in_value else held

    def entity(self: inout[Self], amp: int, end: int, start: int, in_value: bool) -> str:
        if self.source[amp + 1] == "#":
            return numbered(self.source, amp, end)
        name = self.source[amp + 1 : end - 1]
        if name in PREDEFINED:
            return PREDEFINED[name]
        if name in self.prolog.entities:
            return self.held_entity(name, amp, start, in_value)
        outside = self.prolog.outside.get(name, 0)
        if outside != 0 and (in_value or outside == BINARY):
            fail(self.source, amp, outside)
        if outside == 0 and (self.prolog.standalone or not self.prolog.external):
            fail(self.source, start, UNDEFINED)
        if not in_value:
            fail_saying(self.source, amp, UNDEFINED, f"undefined entity &{name};")
        return ""

    def value_of(self: inout[Self], attribute: Attribute, start: int) -> str:
        if "&" not in attribute.value:
            return spaced(attribute.value)
        parts: list[str] = []
        at = attribute.value_at
        end = at + len(attribute.value)
        while at < end:
            amp = self.source.find("&", at, end)
            stop = end if amp < 0 else amp
            parts.append(spaced(self.source[at:stop]))
            at = stop
            if amp >= 0:
                at = self.source.find(";", amp) + 1
                parts.append(self.entity(amp, at, start, True))
        return "".join(parts)

    def read_values(self: inout[Self], tag: Tag, start: int) -> list[tuple[str, str]]:
        seen: set[str] = set()
        kept: list[tuple[str, str]] = []
        for attribute in tag.attributes:
            if attribute.name in seen:
                fail(self.source, attribute.at, DUPLICATE)
            seen.add(attribute.name)
            value = self.value_of(attribute, start)
            if attribute.name == "xmlns" or attribute.name.startswith("xmlns:"):
                self.bind(attribute.name[6:], value, start)
            else:
                kept.append((attribute.name, value))
        return kept

    def start_tag(self: inout[Self], start: int) -> int:
        tag = read_tag(self.source, start)
        self.marks.append(len(self.bound))
        values = self.read_values(tag, start)
        made = Element(self.expanded(tag.name, start, False))
        for name, value in values:
            key = self.expanded(name, start, True)
            if key in made.attrib:
                fail(self.source, start, DUPLICATE)
            made.attrib[key] = value
        if len(self.open) > 0:
            self.flush()
        self.open.append(made)
        self.names.append(tag.name)
        if tag.empty:
            self.close()
        return tag.end

    def close(self: inout[Self]) -> None:
        self.flush()
        self.names.pop()
        self.unbind()
        done = self.open.pop()
        if len(self.open) == 0:
            self.roots.append(done)
        else:
            self.open[-1].ttw__held.append(done)

    def markup(self: inout[Self], at: int) -> int:
        if self.source.startswith("</", at):
            end = closing_end(self.source, at, self.names[-1])
            self.close()
            return end
        if self.source.startswith("<!-", at):
            return comment_end(self.source, at)
        if self.source.startswith("<![", at):
            first = section_start(self.source, at)
            last = section_end(self.source, first)
            if last > first:
                self.data.append(self.source[first:last])
            return last + 3
        if self.source.startswith("<?", at):
            return other_instruction_end(self.source, at)
        if self.source.startswith("<!", at):
            if at + 2 == len(self.source):
                fail(self.source, at, UNCLOSED)
            fail(self.source, at + 2, INVALID)
        return self.start_tag(at)

    def content(self: inout[Self], at: int) -> int:
        if at >= len(self.source):
            fail(self.source, at, NO_ELEMENT)
        if self.source[at] == "<":
            return self.markup(at)
        if self.source[at] == "&":
            end = reference_end(self.source, at, at)
            self.data.append(self.entity(at, end, at, False))
            return end
        end = run_end(self.source, at)
        self.data.append(self.source[at:end])
        return end


def root_after(text: str, mark: int) -> Element:
    source = one_line_end(text)
    prolog = read_prolog(source, mark)
    at = prolog.end
    builder = Builder(source, prolog)
    at = builder.start_tag(at)
    while len(builder.open) > 0:
        at = builder.content(at)
    check_epilogue(source, at)
    return builder.roots.pop()


def fromstring(text: str) -> Element:
    return root_after(text, mark_width(text))


def fromstring__bytes(text: bytes) -> Element:
    source, mark = document_text(text)
    return root_after(source, mark)


def XML(text: str) -> Element:
    return fromstring(text)


def XML__bytes(text: bytes) -> Element:
    return fromstring__bytes(text)


def fromstringlist(sequence: list[str]) -> Element:
    return fromstring("".join(sequence))


def parse(source: str) -> ElementTree:
    with open(source, "rb") as file:
        data = file.read()
    return ElementTree(fromstring__bytes(data))


def parse__bytes(data: bytes) -> ElementTree:
    return ElementTree(fromstring__bytes(data))


def parse__text(text: str) -> ElementTree:
    return ElementTree(fromstring(text))


def rooted(path: str) -> str:
    return "." + path if path.startswith("/") else path


class ElementTree:
    def __init__(self, element: own[Element]) -> None:
        self.ttw__held_root: Element = element

    def getroot(self) -> borrow[Element]:
        return self.ttw__held_root

    def find(self, path: str, namespaces: dict[str, str] | None = None) -> borrow[Element | None]:
        return self.ttw__held_root.find(rooted(path), namespaces)

    def findtext(self, path: str, default: str | None = None, namespaces: dict[str, str] | None = None) -> str | None:
        return self.ttw__held_root.findtext(rooted(path), default, namespaces)

    def ttw__findtext_or(self, path: str, default: str, namespaces: dict[str, str] | None = None) -> str:
        return self.ttw__held_root.ttw__findtext_or(rooted(path), default, namespaces)

    def ttw__spots_in(self, tag: str | None = None) -> Spots:
        return self.ttw__held_root.ttw__spots_in(tag)

    def ttw__spots_of(self, path: str, namespaces: dict[str, str] | None = None) -> Spots:
        return self.ttw__held_root.ttw__spots_of(rooted(path), namespaces)

    def ttw__at_spot(self, spot: list[int]) -> borrow[Element]:
        return self.ttw__held_root.ttw__at_spot(spot)

    def ttw__first_of(self, spots: Spots) -> borrow[Element | None]:
        return self.ttw__held_root.ttw__first_of(spots)

    def ttw__written_text(
        self,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> str:
        form = Form("unicode", xml_declaration, default_namespace, method, short_empty_elements)
        return form.document(self.ttw__held_root)

    def ttw__written_bytes(
        self,
        encoding: str | None = None,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> bytes:
        form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
        return form.document(self.ttw__held_root).encode(form.codec(), "xmlcharrefreplace")

    def write(
        self,
        file_or_filename: str,
        encoding: str | None = None,
        xml_declaration: bool | None = None,
        default_namespace: str | None = None,
        method: str | None = None,
        *,
        short_empty_elements: bool = True,
    ) -> None:
        form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
        data = form.document(self.ttw__held_root).encode(form.codec(), "xmlcharrefreplace")
        with open(file_or_filename, "wb") as file:
            file.write(data)


class Form:
    def __init__(
        self,
        encoding: str | None,
        xml_declaration: bool | None,
        default_namespace: str | None,
        method: str | None,
        short_empty_elements: bool,
    ) -> None:
        self.encoding: str = encoding if encoding is not None and encoding != "" else "us-ascii"
        self.xml_declaration: bool | None = xml_declaration
        self.default_namespace: str = default_namespace if default_namespace is not None else ""
        self.method: str = method if method is not None and method != "" else "xml"
        self.short: bool = short_empty_elements

    def codec(self) -> str:
        return "utf-8" if self.encoding.lower() == "unicode" else self.encoding

    def is_declared(self) -> bool:
        asked = self.xml_declaration
        if self.method != "xml":
            return False
        if asked is not None:
            return asked
        return self.encoding.lower() not in ("unicode", "utf-8", "us-ascii")

    def document(self, root: Element) -> str:
        if self.method not in ("xml", "html", "text"):
            if self.method == "c14n":
                raise NotImplementedError("typethon's ElementTree writes the methods `xml`, `html` and `text`")
            raise ValueError(f"unknown method {self.method!r}")
        out: list[str] = []
        if self.is_declared():
            out.append(f"<?xml version='1.0' encoding='{self.codec()}'?>\n")
        if self.method == "text":
            gather_text(root, out)
            if root.tail is not None:
                out.append(root.tail)
            return "".join(out)
        names = Names(self.default_namespace)
        names.collect(root)
        if self.method == "html":
            write_html(root, names, True, out)
        else:
            write_xml(root, names, True, self.short, out)
        return "".join(out)


class Names:
    def __init__(self, default_namespace: str) -> None:
        self.default_namespace: str = default_namespace
        self.written: dict[str, str] = {}
        self.spaces: dict[str, str] = {}
        if default_namespace != "":
            self.spaces[default_namespace] = ""

    def prefix_of(self: inout[Self], uri: str) -> str:
        if uri in self.spaces:
            return self.spaces[uri]
        prefix = PREFIXES[uri] if uri in PREFIXES else f"ns{len(self.spaces)}"
        if prefix != "xml":
            self.spaces[uri] = prefix
        return prefix

    def add(self: inout[Self], name: str) -> None:
        if name in self.written:
            return
        if not name.startswith("{"):
            if self.default_namespace != "":
                raise ValueError("cannot use non-qualified names with default_namespace option")
            self.written[name] = name
            return
        uri, brace, tag = name[1:].rpartition("}")
        if brace == "":
            raise ValueError("not enough values to unpack (expected 2, got 1)")
        prefix = self.prefix_of(uri)
        self.written[name] = tag if prefix == "" else f"{prefix}:{tag}"

    def collect(self: inout[Self], element: Element) -> None:
        if element.ttw__kind == PLAIN:
            self.add(element.tag)
        for key in element.attrib:
            self.add(key)
        for child in element.ttw__held:
            self.collect(child)

    def declarations(self) -> list[str]:
        out: list[str] = []
        for uri, prefix in sorted(self.spaces.items(), key=lambda pair: pair[1]):
            name = f":{prefix}" if prefix != "" else ""
            out.append(f' xmlns{name}="{escaped_value(uri)}"')
        return out


def write_marked(element: Element, is_html: bool, out: inout[list[str]]) -> None:
    held = element.text if element.text is not None else "None"
    shown = escaped_text(held) if is_html else held
    out.append(f"<!--{shown}-->" if element.ttw__kind == COMMENT else f"<?{shown}?>")


def write_tail(element: Element, out: inout[list[str]]) -> None:
    if element.tail is not None and element.tail != "":
        out.append(escaped_text(element.tail))


def write_xml(element: Element, names: Names, is_root: bool, short: bool, out: inout[list[str]]) -> None:
    if element.ttw__kind != PLAIN:
        write_marked(element, False, out)
        write_tail(element, out)
        return
    tag = names.written[element.tag]
    out.append("<" + tag)
    if is_root:
        out.extend(names.declarations())
    for key, value in element.attrib.items():
        out.append(f' {names.written[key]}="{escaped_value(value)}"')
    text = element.text if element.text is not None else ""
    if text != "" or len(element.ttw__held) > 0 or not short:
        out.append(">")
        out.append(escaped_text(text))
        for child in element.ttw__held:
            write_xml(child, names, False, short, out)
        out.append("</" + tag + ">")
    else:
        out.append(" />")
    write_tail(element, out)


def write_html(element: Element, names: Names, is_root: bool, out: inout[list[str]]) -> None:
    if element.ttw__kind != PLAIN:
        write_marked(element, True, out)
        write_tail(element, out)
        return
    tag = names.written[element.tag]
    lowered = tag.lower()
    out.append("<" + tag)
    if is_root:
        out.extend(names.declarations())
    for key, value in element.attrib.items():
        out.append(f' {names.written[key]}="{escaped_html_value(value)}"')
    out.append(">")
    text = element.text if element.text is not None else ""
    out.append(text if lowered in RAW_TAGS.split() else escaped_text(text))
    for child in element.ttw__held:
        write_html(child, names, False, out)
    if lowered not in EMPTY_TAGS.split():
        out.append("</" + tag + ">")
    write_tail(element, out)


def tostring(
    element: Element,
    encoding: str | None = None,
    method: str | None = None,
    *,
    xml_declaration: bool | None = None,
    default_namespace: str | None = None,
    short_empty_elements: bool = True,
) -> bytes:
    if encoding == "unicode":
        raise TypeError('typethon gives a `str` where the call itself holds `encoding="unicode"`')
    form = Form(encoding, xml_declaration, default_namespace, method, short_empty_elements)
    return form.document(element).encode(form.codec(), "xmlcharrefreplace")


def tostring__text(
    element: Element,
    encoding: str = "unicode",
    method: str | None = None,
    *,
    xml_declaration: bool | None = None,
    default_namespace: str | None = None,
    short_empty_elements: bool = True,
) -> str:
    return Form(encoding, xml_declaration, default_namespace, method, short_empty_elements).document(element)


def dump(elem: Element) -> None:
    text = tostring__text(elem)
    if elem.tail is None or not elem.tail.endswith("\n"):
        text += "\n"
    print(text, end="")


def dump__tree(elem: ElementTree) -> None:
    dump(elem.ttw__held_root)


def is_blank(text: str | None) -> bool:
    if text is None:
        return True
    return (text.strip() if BLANKS == "" else text.strip(BLANKS)) == ""


def indent_children(element: inout[Element], space: str, around: str) -> None:
    inner = around + space
    if is_blank(element.text):
        element.text = inner
    for child in element.ttw__held:
        if len(child.ttw__held) > 0:
            indent_children(child, space, inner)
        if is_blank(child.tail):
            child.tail = inner
    final = element.ttw__held[-1]
    if is_blank(final.tail):
        final.tail = around


def indent(tree: inout[Element], space: str = "  ", level: int = 0) -> None:
    if level < 0:
        raise ValueError(f"Initial indentation level must be >= 0, got {level}")
    if len(tree.ttw__held) > 0:
        indent_children(tree, space, "\n" + space * level)


def indent__tree(tree: inout[ElementTree], space: str = "  ", level: int = 0) -> None:
    indent(tree.ttw__held_root, space, level)


def register_namespace(prefix: str, uri: str) -> None:
    if prefix.startswith("ns") and prefix[2:].isdecimal():
        raise ValueError("Prefix format reserved for internal use")
    for known in list(PREFIXES):
        if known == uri or PREFIXES[known] == prefix:
            del PREFIXES[known]
    PREFIXES[uri] = prefix


def replaced(data: str, entities: dict[str, str] | None) -> str:
    text = data
    if entities is not None:
        for key in entities:
            text = text.replace(key, entities[key])
    return text


def escape(data: str, entities: dict[str, str] | None = None) -> str:
    return replaced(data.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;"), entities)


def unescape(data: str, entities: dict[str, str] | None = None) -> str:
    return replaced(data.replace("&lt;", "<").replace("&gt;", ">"), entities).replace("&amp;", "&")


def quoteattr(data: str, entities: dict[str, str] | None = None) -> str:
    known: dict[str, str] = {}
    if entities is not None:
        for key in entities:
            known[key] = entities[key]
    known["\n"] = "&#10;"
    known["\r"] = "&#13;"
    known["\t"] = "&#9;"
    text = escape(data, known)
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    return '"' + text.replace('"', "&quot;") + '"'


__all__ = [
    "PI",
    "XML",
    "Comment",
    "Element",
    "ElementTree",
    "ParseError",
    "ProcessingInstruction",
    "SubElement",
    "XML__bytes",
    "dump",
    "dump__tree",
    "escape",
    "fromstring",
    "fromstring__bytes",
    "fromstringlist",
    "indent",
    "indent__tree",
    "parse",
    "parse__bytes",
    "parse__text",
    "quoteattr",
    "register_namespace",
    "tostring",
    "tostring__text",
    "unescape",
]
