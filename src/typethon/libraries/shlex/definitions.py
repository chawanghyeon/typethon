from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Final, Self

from typethon import inout

SAFE: Final = "%+,-./0123456789:=@ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"
WORDCHARS: Final = "abcdfeghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
LATIN: Final = "ßàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞ"
PUNCTUATION: Final = "();<>|&"


class shlex:
    def __init__(
        self,
        instream: str,
        infile: str | None = None,
        posix: bool = False,
        punctuation_chars: str | bool = False,
    ) -> None:
        marks = ""
        if isinstance(punctuation_chars, str):
            marks = punctuation_chars
        elif punctuation_chars:
            marks = PUNCTUATION
        words = WORDCHARS + LATIN if posix else WORDCHARS
        if marks != "":
            words = "".join([ch for ch in words + "~-./*?=" if ch not in marks])
        self.infile: str | None = infile
        self.posix: bool = posix
        self.eof: str | None = None if posix else ""
        self.commenters: str = "#"
        self.wordchars: str = words
        self.whitespace: str = " \t\r\n"
        self.whitespace_split: bool = False
        self.quotes: str = "'\""
        self.escape: str = "\\"
        self.escapedquotes: str = '"'
        self.state: str | None = " "
        self.lineno: int = 1
        self.token: str = ""
        self.ttw___text: str = instream
        self.ttw___at: int = 0
        self.ttw___quoted: bool = False
        self.ttw___escapedstate: str = " "
        self._punctuation_chars: str = marks
        self.ttw___pushback: list[str] = []
        self._pushback_chars: list[str] = []
        self.ttw___filestack: list[tuple[str | None, str, int, int]] = []

    @property
    def punctuation_chars(self) -> str:
        return self._punctuation_chars

    def push_token(self: inout[Self], tok: str) -> None:
        self.ttw___pushback.append(tok)

    def push_source(self: inout[Self], newstream: str, newfile: str | None = None) -> None:
        self.ttw___filestack.append((self.infile, self.ttw___text, self.ttw___at, self.lineno))
        self.infile = newfile
        self.ttw___text = newstream
        self.ttw___at = 0
        self.lineno = 1

    def pop_source(self: inout[Self]) -> None:
        if len(self.ttw___filestack) == 0:
            raise IndexError("pop from an empty deque")
        infile, text, at, lineno = self.ttw___filestack.pop()
        self.infile = infile
        self.ttw___text = text
        self.ttw___at = at
        self.lineno = lineno
        self.state = " "

    def get_token(self: inout[Self]) -> str | None:
        if len(self.ttw___pushback) > 0:
            return self.ttw___pushback.pop()
        raw = self.read_token()
        while raw == self.eof:
            if len(self.ttw___filestack) == 0:
                return self.eof
            self.pop_source()
            raw = self.get_token()
        return raw

    def ttw__read_char(self: inout[Self]) -> str:
        if self._punctuation_chars != "" and len(self._pushback_chars) > 0:
            return self._pushback_chars.pop()
        if self.ttw___at >= len(self.ttw___text):
            return ""
        nextchar = self.ttw___text[self.ttw___at]
        self.ttw___at += 1
        return nextchar

    def ttw__skip_comment(self: inout[Self]) -> None:
        found = self.ttw___text.find("\n", self.ttw___at)
        self.ttw___at = len(self.ttw___text) if found < 0 else found + 1
        self.lineno += 1

    def ttw__ends_token(self) -> bool:
        return self.token != "" or (self.posix and self.ttw___quoted)

    def read_token(self: inout[Self]) -> str | None:
        self.ttw___quoted = False
        self.ttw___escapedstate = " "
        done = False
        while not done:
            nextchar = self.ttw__read_char()
            if nextchar == "\n":
                self.lineno += 1
            state = self.state
            if state is None:
                self.token = ""
                done = True
            else:
                done = self.ttw__read_in_state(state, nextchar)
        result = self.token
        self.token = ""
        if self.posix and not self.ttw___quoted and result == "":
            return None
        return result

    def ttw__read_in_state(self: inout[Self], state: str, nextchar: str) -> bool:
        if state == " ":
            return self.ttw__read_between(nextchar)
        if state in self.quotes:
            return self.ttw__read_quoted(state, nextchar)
        if state in self.escape:
            self.ttw__read_escaped(state, nextchar)
            return False
        if state == "a" or state == "c":
            return self.ttw__read_word(state, nextchar)
        return False

    def ttw__read_between(self: inout[Self], nextchar: str) -> bool:
        if nextchar == "":
            self.state = None
            return True
        if nextchar in self.whitespace:
            return self.ttw__ends_token()
        if nextchar in self.commenters:
            self.ttw__skip_comment()
            return False
        if self.posix and nextchar in self.escape:
            self.ttw___escapedstate = "a"
            self.state = nextchar
            return False
        return self.ttw__start_token(nextchar)

    def ttw__start_token(self: inout[Self], nextchar: str) -> bool:
        if nextchar in self.wordchars:
            self.state = "a"
        elif nextchar in self._punctuation_chars:
            self.state = "c"
        elif nextchar in self.quotes:
            self.state = nextchar
            if self.posix:
                return False
        elif self.whitespace_split:
            self.state = "a"
        else:
            self.token = nextchar
            return True
        self.token = nextchar
        return False

    def ttw__read_quoted(self: inout[Self], state: str, nextchar: str) -> bool:
        self.ttw___quoted = True
        if nextchar == "":
            raise ValueError("No closing quotation")
        if nextchar == state:
            if not self.posix:
                self.token += nextchar
                self.state = " "
                return True
            self.state = "a"
        elif self.posix and nextchar in self.escape and state in self.escapedquotes:
            self.ttw___escapedstate = state
            self.state = nextchar
        else:
            self.token += nextchar
        return False

    def ttw__read_escaped(self: inout[Self], state: str, nextchar: str) -> None:
        if nextchar == "":
            raise ValueError("No escaped character")
        if self.ttw___escapedstate in self.quotes and nextchar != state and nextchar != self.ttw___escapedstate:
            self.token += state
        self.token += nextchar
        self.state = self.ttw___escapedstate

    def ttw__read_word(self: inout[Self], state: str, nextchar: str) -> bool:
        if nextchar == "":
            self.state = None
            return True
        if nextchar in self.whitespace:
            self.state = " "
            return self.ttw__ends_token()
        if nextchar in self.commenters:
            self.ttw__skip_comment()
            if self.posix:
                self.state = " "
                return self.ttw__ends_token()
            return False
        if state == "c":
            return self.ttw__read_punctuation(nextchar)
        return self.ttw__extend_word(nextchar)

    def ttw__read_punctuation(self: inout[Self], nextchar: str) -> bool:
        if nextchar in self._punctuation_chars:
            self.token += nextchar
            return False
        self._pushback_chars.append(nextchar)
        self.state = " "
        return True

    def ttw__extend_word(self: inout[Self], nextchar: str) -> bool:
        if self.posix and nextchar in self.quotes:
            self.state = nextchar
        elif self.posix and nextchar in self.escape:
            self.ttw___escapedstate = "a"
            self.state = nextchar
        elif nextchar in self.wordchars or nextchar in self.quotes or self.ttw__splits_only_at_space(nextchar):
            self.token += nextchar
        else:
            if self._punctuation_chars != "":
                self._pushback_chars.append(nextchar)
            else:
                self.ttw___pushback.append(nextchar)
            self.state = " "
            return self.ttw__ends_token()
        return False

    def ttw__splits_only_at_space(self, nextchar: str) -> bool:
        return self.whitespace_split and nextchar not in self._punctuation_chars

    def error_leader(self, infile: str | None = None, lineno: int | None = None) -> str:
        name = self.infile if infile is None else infile
        line = self.lineno if lineno is None else lineno
        return f'"{name}", line {line}: '

    def __iter__(self: inout[Self]) -> Iterator[str]:
        token = self.get_token()
        while token is not None and token != self.eof:
            yield token
            token = self.get_token()


def split(s: str, comments: bool = False, posix: bool = True) -> list[str]:
    lex = shlex(s, posix=posix)
    lex.whitespace_split = True
    if not comments:
        lex.commenters = ""
    found: list[str] = []
    token = lex.get_token()
    while token is not None and token != lex.eof:
        found.append(token)
        token = lex.get_token()
    return found


def quote(s: str) -> str:
    if s == "":
        return "''"
    for ch in s:
        if ch not in SAFE:
            return "'" + s.replace("'", "'\"'\"'") + "'"
    return s


def join(split_command: Iterable[str]) -> str:
    words: list[str] = []
    for word in split_command:
        words.append(quote(word))
    return " ".join(words)


__all__ = ["join", "quote", "shlex", "split"]
