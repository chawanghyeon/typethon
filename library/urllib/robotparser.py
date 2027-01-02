import time
from collections.abc import Iterable
from typing import NamedTuple, Self

from typethon import borrow, inout, own
from urllib.error import HTTPError
from urllib.parse import quote_from_bytes, unquote_to_bytes, urlsplit, urlunsplit
from urllib.request import urlopen

__all__ = ["RequestRate", "RobotFileParser"]


class RequestRate(NamedTuple):
    requests: int
    seconds: int


class Rule(NamedTuple):
    path: str
    allowance: bool
    is_whole: bool


def requoted(text: str, marks: str) -> str:
    parts: list[str] = []
    start = 0
    for at, letter in enumerate(text):
        if letter in marks:
            parts.append(quote_from_bytes(unquote_to_bytes(text[start:at])))
            parts.append(letter)
            start = at + 1
    parts.append(quote_from_bytes(unquote_to_bytes(text[start:])))
    return "".join(parts)


def normalized(text: str, marks: str, query_marks: str) -> str:
    path, asked, query = text.partition("?")
    return requoted(path, marks) + asked + requoted(query, query_marks)


def single_marks(path: str) -> str:
    kept: list[str] = []
    last = ""
    for letter in path:
        if last == "$" and letter in "$*" or last == "*" and letter == "*":
            continue
        kept.append(letter)
        last = letter
    return "".join(kept)


def rule_of(path: str, allowance: bool) -> Rule | None:
    text = normalized(single_marks(path), "*$", "=&*$")
    pattern = text.rstrip("$")
    return None if "$" in pattern else Rule(pattern, allowance or not path, text.endswith("$"))


def parts_matched(parts: list[str], filename: str, is_whole: bool) -> int:
    if not filename.startswith(parts[0]):
        return 0
    at = len(parts[0])
    for part in parts[1:-1]:
        found = filename.find(part, at)
        if found < 0:
            return 0
        at = found + len(part)
    last = parts[-1]
    if is_whole:
        return len(filename) + 1 if filename.endswith(last) and len(filename) - len(last) >= at else 0
    end = filename.rfind(last, at)
    return end + len(last) + 1 if end >= 0 else 0


def matched(rule: Rule, filename: str) -> int:
    if "*" in rule.path:
        return parts_matched(rule.path.split("*"), filename, rule.is_whole)
    fits = filename == rule.path if rule.is_whole else filename.startswith(rule.path)
    return len(rule.path) + 1 if fits else 0


class Entry:
    def __init__(self) -> None:
        self.agents: list[str] = []
        self.rules: list[Rule] = []
        self.delay: int | None = None
        self.rate: RequestRate | None = None

    def __str__(self) -> str:
        if len(self.agents) == 0:
            return ""
        shown = [f"User-agent: {agent}" for agent in self.agents]
        if self.delay is not None:
            shown.append(f"Crawl-delay: {self.delay}")
        rate = self.rate
        if rate is not None:
            shown.append(f"Request-rate: {rate.requests}/{rate.seconds}")
        for rule in self.rules:
            shown.append(f"{'Allow' if rule.allowance else 'Disallow'}: {rule.path}{'$' if rule.is_whole else ''}")
        if len(self.rules) == 0:
            shown.append("Allow:")
        return "\n".join(shown)

    def learn(self: inout[Self], name: str, value: str) -> None:
        if name in ("allow", "disallow"):
            rule = rule_of(value, name == "allow")
            if rule is not None:
                self.rules.append(rule)
        elif name == "crawl-delay":
            if value.isdecimal():
                self.delay = int(value)
        else:
            numbers = value.split("/")
            if len(numbers) == 2 and numbers[0].strip().isdecimal() and numbers[1].strip().isdecimal():
                self.rate = RequestRate(int(numbers[0]), int(numbers[1]))

    def applies_to(self, useragent: str) -> bool:
        token = useragent.split("/")[0].lower()
        return any(agent != "*" and agent.lower() in token for agent in self.agents)

    def allowance(self, filename: str) -> bool:
        longest = 0
        allowed = True
        for rule in self.rules:
            size = matched(rule, filename)
            if size > 0 and (size > longest or size == longest and not allowed):
                longest = size
                allowed = rule.allowance
        return allowed


def merged(first: Entry, second: Entry) -> Entry:
    made = Entry()
    made.agents = [agent for agent in first.agents if agent in second.agents]
    made.rules = [*first.rules, *second.rules]
    made.delay = first.delay if second.delay is None else second.delay
    made.rate = first.rate if second.rate is None else second.rate
    return made


def asked_path(url: str) -> str:
    parts = urlsplit(url)
    head, mark, _ = url.partition("#")
    text = urlunsplit(("", "", parts.path, "", ""))
    if "?" in head:
        text += "?" + parts.query
    if mark:
        text += "#" + parts.fragment
    return normalized(text, "", "=&") or "/"


class RobotFileParser:
    sitemaps: list[str]
    disallow_all: bool
    allow_all: bool
    last_checked: int | float
    url: str
    host: str
    path: str

    def __init__(self, url: str = "") -> None:
        self.__entries: list[Entry] = []
        self.__listed: list[int] = []
        self.__groups: dict[str, int] = {}
        self.sitemaps = []
        self.disallow_all = False
        self.allow_all = False
        self.last_checked = 0
        self.url = url
        self.host = urlsplit(url).netloc
        self.path = urlsplit(url).path

    def mtime(self) -> int | float:
        return self.last_checked

    def modified(self: inout[Self]) -> None:
        self.last_checked = time.time()

    def set_url(self: inout[Self], url: str) -> None:
        self.url = url
        self.host = urlsplit(url).netloc
        self.path = urlsplit(url).path

    def read(self: inout[Self]) -> None:
        try:
            raw = urlopen(self.url).read()
        except HTTPError as error:
            if error.code in (401, 403) or 500 <= error.code < 600:
                self.disallow_all = True
            elif 400 <= error.code < 500:
                self.allow_all = True
            return
        self.parse(text_of(raw).splitlines())

    @inner
    def keep(self: inout[Self], entry: own[Entry]) -> None:
        number = len(self.__entries)
        names = [agent.lower() for agent in entry.agents]
        self.__entries.append(entry)
        self.__listed.append(number)
        for name in names:
            known = self.__groups.get(name, -1)
            if known < 0:
                self.__groups[name] = number
            else:
                both = merged(self.__entries[known], self.__entries[number])
                self.__groups[name] = len(self.__entries)
                self.__entries.append(both)

    def parse(self: inout[Self], lines: Iterable[str]) -> None:
        is_ruled = False
        entry = Entry()
        self.modified()
        for line in lines:
            name, colon, told = line.partition("#")[0].strip().partition(":")
            key, value = name.strip().lower(), told.strip()
            if not colon:
                continue
            if key == "user-agent":
                if is_ruled:
                    self.keep(entry)
                    entry = Entry()
                    is_ruled = False
                entry.agents.append(value)
            elif key == "sitemap":
                self.sitemaps.append(value)
            elif len(entry.agents) > 0 and key in ("allow", "disallow", "crawl-delay", "request-rate"):
                entry.learn(key, value)
                is_ruled = True
        if len(entry.agents) > 0:
            self.keep(entry)

    @inner
    def place(self, useragent: str) -> int:
        exact = self.__groups.get(useragent.lower(), -1)
        if exact >= 0:
            return exact
        for number in self.__groups.values():
            if self.__entries[number].applies_to(useragent):
                return number
        return self.__groups.get("*", -1)

    def can_fetch(self, useragent: str, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.allow_all:
            return True
        if self.last_checked == 0:
            return False
        filename = asked_path(url)
        number = self.place(useragent)
        return filename == "/robots.txt" or number < 0 or self.__entries[number].allowance(filename)

    def crawl_delay(self, useragent: str) -> int | None:
        number = -1 if self.last_checked == 0 else self.place(useragent)
        return None if number < 0 else self.__entries[number].delay

    def request_rate(self, useragent: str) -> RequestRate | None:
        number = -1 if self.last_checked == 0 else self.place(useragent)
        return None if number < 0 else self.__entries[number].rate

    def site_maps(self) -> list[str] | None:
        return [*self.sitemaps] if len(self.sitemaps) > 0 else None

    def __str__(self) -> str:
        return "\n\n".join([str(self.__entries[number]) for number in self.__listed])


def text_of(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return with_quoted_bytes(raw)


def with_quoted_bytes(raw: bytes) -> str:
    parts: list[str] = []
    at = 0
    while at < len(raw):
        lead = raw[at]
        width = 1 if lead < 0xC0 else 2 if lead < 0xE0 else 3 if lead < 0xF0 else 4
        try:
            parts.append(raw[at : at + width].decode("utf-8"))
            at += width
        except UnicodeDecodeError:
            parts.append(f"%{lead:02X}")
            at += 1
    return "".join(parts)
