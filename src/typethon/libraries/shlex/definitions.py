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
        self._text: str = instream
        self._at: int = 0
        self._quoted: bool = False
        self._escapedstate: str = " "
        self._punctuation_chars: str = marks
        self._pushback: list[str] = []
        self._pushback_chars: list[str] = []
        self._filestack: list[tuple[str | None, str, int, int]] = []

    @property
    def punctuation_chars(self) -> str:
        return self._punctuation_chars

    def push_token(self: inout[Self], tok: str) -> None:
        self._pushback.append(tok)

    def push_source(self: inout[Self], newstream: str, newfile: str | None = None) -> None:
        self._filestack.append((self.infile, self._text, self._at, self.lineno))
        self.infile = newfile
        self._text = newstream
        self._at = 0
        self.lineno = 1

    def pop_source(self: inout[Self]) -> None:
        if len(self._filestack) == 0:
            raise IndexError("pop from an empty deque")
        infile, text, at, lineno = self._filestack.pop()
        self.infile = infile
        self._text = text
        self._at = at
        self.lineno = lineno
        self.state = " "

    def get_token(self: inout[Self]) -> str | None:
        if len(self._pushback) > 0:
            return self._pushback.pop()
        raw = self.read_token()
        while raw == self.eof:
            if len(self._filestack) == 0:
                return self.eof
            self.pop_source()
            raw = self.get_token()
        return raw

    def read_char(self: inout[Self]) -> str:
        if self._punctuation_chars != "" and len(self._pushback_chars) > 0:
            return self._pushback_chars.pop()
        if self._at >= len(self._text):
            return ""
        nextchar = self._text[self._at]
        self._at += 1
        return nextchar

    def skip_comment(self: inout[Self]) -> None:
        found = self._text.find("\n", self._at)
        self._at = len(self._text) if found < 0 else found + 1
        self.lineno += 1

    def ends_token(self) -> bool:
        return self.token != "" or (self.posix and self._quoted)

    def read_token(self: inout[Self]) -> str | None:
        self._quoted = False
        self._escapedstate = " "
        done = False
        while not done:
            nextchar = self.read_char()
            if nextchar == "\n":
                self.lineno += 1
            state = self.state
            if state is None:
                self.token = ""
                done = True
            else:
                done = self.read_in_state(state, nextchar)
        result = self.token
        self.token = ""
        if self.posix and not self._quoted and result == "":
            return None
        return result

    def read_in_state(self: inout[Self], state: str, nextchar: str) -> bool:
        if state == " ":
            return self.read_between(nextchar)
        if state in self.quotes:
            return self.read_quoted(state, nextchar)
        if state in self.escape:
            self.read_escaped(state, nextchar)
            return False
        if state == "a" or state == "c":
            return self.read_word(state, nextchar)
        return False

    def read_between(self: inout[Self], nextchar: str) -> bool:
        if nextchar == "":
            self.state = None
            return True
        if nextchar in self.whitespace:
            return self.ends_token()
        if nextchar in self.commenters:
            self.skip_comment()
            return False
        if self.posix and nextchar in self.escape:
            self._escapedstate = "a"
            self.state = nextchar
            return False
        return self.start_token(nextchar)

    def start_token(self: inout[Self], nextchar: str) -> bool:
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

    def read_quoted(self: inout[Self], state: str, nextchar: str) -> bool:
        self._quoted = True
        if nextchar == "":
            raise ValueError("No closing quotation")
        if nextchar == state:
            if not self.posix:
                self.token += nextchar
                self.state = " "
                return True
            self.state = "a"
        elif self.posix and nextchar in self.escape and state in self.escapedquotes:
            self._escapedstate = state
            self.state = nextchar
        else:
            self.token += nextchar
        return False

    def read_escaped(self: inout[Self], state: str, nextchar: str) -> None:
        if nextchar == "":
            raise ValueError("No escaped character")
        if self._escapedstate in self.quotes and nextchar != state and nextchar != self._escapedstate:
            self.token += state
        self.token += nextchar
        self.state = self._escapedstate

    def read_word(self: inout[Self], state: str, nextchar: str) -> bool:
        if nextchar == "":
            self.state = None
            return True
        if nextchar in self.whitespace:
            self.state = " "
            return self.ends_token()
        if nextchar in self.commenters:
            self.skip_comment()
            if self.posix:
                self.state = " "
                return self.ends_token()
            return False
        if state == "c":
            return self.read_punctuation(nextchar)
        return self.extend_word(nextchar)

    def read_punctuation(self: inout[Self], nextchar: str) -> bool:
        if nextchar in self._punctuation_chars:
            self.token += nextchar
            return False
        self._pushback_chars.append(nextchar)
        self.state = " "
        return True

    def extend_word(self: inout[Self], nextchar: str) -> bool:
        if self.posix and nextchar in self.quotes:
            self.state = nextchar
        elif self.posix and nextchar in self.escape:
            self._escapedstate = "a"
            self.state = nextchar
        elif nextchar in self.wordchars or nextchar in self.quotes or self.splits_only_at_space(nextchar):
            self.token += nextchar
        else:
            if self._punctuation_chars != "":
                self._pushback_chars.append(nextchar)
            else:
                self._pushback.append(nextchar)
            self.state = " "
            return self.ends_token()
        return False

    def splits_only_at_space(self, nextchar: str) -> bool:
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
