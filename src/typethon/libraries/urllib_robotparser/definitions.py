from __future__ import annotations

import time
from collections.abc import Iterable
from typing import Final, NamedTuple, Self

from typethon import borrow, inout, own
from typethon.libraries.urllib_parse.definitions import (
    quote,
    quote_from_bytes,
    unparse,
    unquote,
    unquote_to_bytes,
    unsplit,
    urlparse,
    urlsplit,
)

MERGES: Final = 0
KEEPS_EMPTY: Final = 0
EVERY: Final = "*"
STARTED: Final = 0
NAMED: Final = 1
RULED: Final = 2


class RequestRate(NamedTuple):
    requests: int
    seconds: int


class RuleLine(NamedTuple):
    path: str
    allowance: bool
    whole: bool


def rule_text(rule: RuleLine) -> str:
    kind = "Allow" if rule.allowance else "Disallow"
    end = "$" if rule.whole else ""
    return f"{kind}: {rule.path}{end}"


def requoted(text: str) -> str:
    return quote_from_bytes(unquote_to_bytes(text))


def requoted_between(text: str, marks: str) -> str:
    parts: list[str] = []
    start = 0
    for i, c in enumerate(text):
        if c in marks:
            parts.append(requoted(text[start:i]))
            parts.append(c)
            start = i + 1
    parts.append(requoted(text[start:]))
    return "".join(parts)


def normalized(text: str, marks: str, query_marks: str) -> str:
    path, asked, query = text.partition("?")
    if asked == "":
        return requoted_between(path, marks)
    return requoted_between(path, marks) + "?" + requoted_between(query, query_marks)


def single_marks(path: str) -> str:
    kept: list[str] = []
    last = ""
    for c in path:
        if (last == "$" and c in "$*") or (last == "*" and c == "*"):
            continue
        kept.append(c)
        last = c
    return "".join(kept)


def rule_of(path: str, allowance: bool) -> RuleLine | None:
    allowed = allowance or path == ""
    if MERGES == 0:
        return RuleLine(quote(urlparse(path).geturl()), allowed, False)
    text = normalized(single_marks(path), "*$", "=&*$")
    whole = text.endswith("$")
    pattern = text.rstrip("$")
    if "$" in pattern:
        return None
    return RuleLine(pattern, allowed, whole)


def matched_parts(parts: list[str], filename: str, whole: bool) -> int:
    if not filename.startswith(parts[0]):
        return 0
    at = len(parts[0])
    for part in parts[1:-1]:
        found = filename.find(part, at)
        if found < 0:
            return 0
        at = found + len(part)
    last = parts[-1]
    if whole:
        return len(filename) + 1 if filename.endswith(last) and len(filename) - len(last) >= at else 0
    end = filename.rfind(last, at)
    return end + len(last) + 1 if end >= 0 else 0


def matched_length(rule: RuleLine, filename: str) -> int:
    if "*" in rule.path:
        return matched_parts(rule.path.split("*"), filename, rule.whole)
    fits = filename == rule.path if rule.whole else filename.startswith(rule.path)
    return len(rule.path) + 1 if fits else 0


def is_number(text: str) -> bool:
    digits = text.strip()
    return digits.isdecimal() if MERGES == 1 else digits.isdigit()


def rate_of(value: str) -> RequestRate | None:
    numbers = value.split("/")
    if len(numbers) != 2 or not is_number(numbers[0]) or not is_number(numbers[1]):
        return None
    return RequestRate(int(numbers[0]), int(numbers[1]))


class Entry:
    def __init__(self) -> None:
        self.useragents: list[str] = []
        self.rulelines: list[RuleLine] = []
        self.delay: int | None = None
        self.req_rate: RequestRate | None = None

    def __str__(self) -> str:
        shown = [f"User-agent: {agent}" for agent in self.useragents]
        if self.delay is not None:
            shown.append(f"Crawl-delay: {self.delay}")
        if self.req_rate is not None:
            shown.append(f"Request-rate: {self.req_rate.requests}/{self.req_rate.seconds}")
        for rule in self.rulelines:
            shown.append(rule_text(rule))
        if MERGES == 1 and len(self.rulelines) == 0:
            shown.append("Allow:")
        return "\n".join(shown)

    def learn(self: inout[Self], name: str, value: str) -> None:
        if name in ("allow", "disallow"):
            rule = rule_of(value, name == "allow")
            if rule is not None:
                self.rulelines.append(rule)
        elif name == "crawl-delay":
            if is_number(value):
                self.delay = int(value)
        else:
            rate = rate_of(value)
            if rate is not None:
                self.req_rate = rate

    def applies_to(self, useragent: str) -> bool:
        token = useragent.split("/")[0].lower()
        for agent in self.useragents:
            if agent != EVERY and agent.lower() in token:
                return True
        return False

    def allowance(self, filename: str) -> bool:
        longest = 0
        allowed = True
        for rule in self.rulelines:
            length = matched_length(rule, filename)
            if length == 0:
                continue
            if MERGES == 0:
                return rule.allowance
            if length > longest or (length == longest and not allowed):
                longest = length
                allowed = rule.allowance
        return allowed


def merged(first: Entry, second: Entry) -> Entry:
    made = Entry()
    made.useragents = [agent for agent in first.useragents if agent in second.useragents]
    made.rulelines = [*first.rulelines, *second.rulelines]
    made.delay = first.delay if second.delay is None else second.delay
    made.req_rate = first.req_rate if second.req_rate is None else second.req_rate
    return made


def directive(line: str) -> tuple[str, str]:
    name, colon, value = line.partition("#")[0].strip().partition(":")
    if colon == "":
        return "", ""
    given = value.strip()
    return name.strip().lower(), given if MERGES == 1 else unquote(given)


def after_host(url: str) -> str:
    parts = urlsplit(url)
    if KEEPS_EMPTY == 0:
        return unsplit("", "", parts.path, parts.query, parts.fragment)
    head, fragment_mark, _ = url.partition("#")
    text = unsplit("", "", parts.path, "", "")
    if "?" in head:
        text += "?" + parts.query
    if fragment_mark != "":
        text += "#" + parts.fragment
    return text


def asked_path(url: str) -> str:
    if MERGES == 1:
        text = normalized(after_host(url), "", "=&")
    else:
        parts = urlparse(unquote(url))
        text = quote(unparse("", "", parts.path, parts.params, parts.query, parts.fragment))
    return "/" if text == "" else text


def character_width(lead: int) -> int:
    if lead < 0xC0:
        return 1
    if lead < 0xE0:
        return 2
    return 3 if lead < 0xF0 else 4


def with_quoted_bytes(raw: bytes) -> str:
    parts: list[str] = []
    at = 0
    while at < len(raw):
        width = character_width(raw[at])
        try:
            parts.append(raw[at : at + width].decode("utf-8"))
            at += width
        except UnicodeDecodeError:
            parts.append(f"%{raw[at]:02X}")
            at += 1
    return "".join(parts)


def text_of(raw: bytes) -> str:
    if MERGES == 0:
        return raw.decode("utf-8")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return with_quoted_bytes(raw)


class RobotFileParser:
    def __init__(self, url: str = "") -> None:
        self.url: str = url
        self.host: str = ""
        self.path: str = ""
        self.sitemaps: list[str] = []
        self.disallow_all: bool = False
        self.allow_all: bool = False
        self.last_checked: int | float = 0
        self.ttw__held: list[Entry] = []
        self.ttw__listed: list[int] = []
        self.ttw__positions: dict[str, int] = {}
        self.set_url(url)

    def mtime(self) -> int | float:
        return self.last_checked

    def modified(self: inout[Self]) -> None:
        self.last_checked = time.time()

    def set_url(self: inout[Self], url: str) -> None:
        self.url = url
        self.host = urlsplit(url).netloc
        self.path = urlsplit(url).path if MERGES == 1 else urlparse(url).path

    def read(self: inout[Self]) -> None:
        try:
            raw = ttw__urlopen(self.url).read()
        except UrllibHTTPError as error:
            self.ttw__answered(error.code)
            return
        self.parse(text_of(raw).splitlines())

    def ttw__answered(self: inout[Self], code: int) -> None:
        if code in (401, 403) or (MERGES == 1 and 500 <= code < 600):
            self.disallow_all = True
        elif 400 <= code < 500:
            self.allow_all = True

    def ttw__keep(self: inout[Self], entry: own[Entry]) -> None:
        number = len(self.ttw__held)
        agents = [agent.lower() for agent in entry.useragents]
        self.ttw__held.append(entry)
        if MERGES == 0 and EVERY in agents:
            if EVERY not in self.ttw__positions:
                self.ttw__positions[EVERY] = number
            return
        self.ttw__listed.append(number)
        if MERGES == 0:
            return
        for agent in agents:
            if agent in self.ttw__positions:
                both = merged(self.ttw__held[self.ttw__positions[agent]], self.ttw__held[number])
                self.ttw__positions[agent] = len(self.ttw__held)
                self.ttw__held.append(both)
            else:
                self.ttw__positions[agent] = number

    def parse(self: inout[Self], lines: Iterable[str]) -> None:
        state = STARTED
        entry = Entry()
        self.modified()
        for line in lines:
            if MERGES == 0 and line == "":
                if state == RULED:
                    self.ttw__keep(entry)
                entry = Entry()
                state = STARTED
                continue
            name, value = directive(line)
            if name == "user-agent":
                if state == RULED:
                    self.ttw__keep(entry)
                    entry = Entry()
                entry.useragents.append(value)
                state = NAMED
            elif name == "sitemap":
                self.sitemaps.append(value)
            elif state != STARTED and name in ("allow", "disallow", "crawl-delay", "request-rate"):
                entry.learn(name, value)
                state = RULED
        if state == RULED or (MERGES == 1 and state == NAMED):
            self.ttw__keep(entry)

    def ttw__position(self, useragent: str) -> int:
        if MERGES == 1:
            exact = self.ttw__positions.get(useragent.lower(), -1)
            if exact >= 0:
                return exact
        tried = list(self.ttw__positions.values()) if MERGES == 1 else list(self.ttw__listed)
        for number in tried:
            if self.ttw__held[number].applies_to(useragent):
                return number
        return self.ttw__positions.get(EVERY, -1)

    def can_fetch(self, useragent: str, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.allow_all:
            return True
        if self.last_checked == 0:
            return False
        filename = asked_path(url)
        if MERGES == 1 and filename == "/robots.txt":
            return True
        number = self.ttw__position(useragent)
        return number < 0 or self.ttw__held[number].allowance(filename)

    def crawl_delay(self, useragent: str) -> int | None:
        number = -1 if self.last_checked == 0 else self.ttw__position(useragent)
        if number < 0:
            return None
        return self.ttw__held[number].delay

    def request_rate(self, useragent: str) -> RequestRate | None:
        number = -1 if self.last_checked == 0 else self.ttw__position(useragent)
        if number < 0:
            return None
        return self.ttw__held[number].req_rate

    def site_maps(self) -> borrow[list[str] | None]:
        if len(self.sitemaps) == 0:
            return None
        return self.sitemaps

    def __str__(self) -> str:
        shown = [str(self.ttw__held[number]) for number in self.ttw__listed]
        if MERGES == 0 and EVERY in self.ttw__positions:
            shown.append(str(self.ttw__held[self.ttw__positions[EVERY]]))
        return "\n\n".join(shown)


__all__ = ["RequestRate", "RobotFileParser"]
