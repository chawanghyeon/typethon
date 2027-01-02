from typing import Self

from _http import HTTPMessage, HTTPResponse, empty_answer
from typethon import borrow, own

__all__ = ["ContentTooShortError", "HTTPError", "URLError"]


class URLError(OSError):
    reason: str | OSError

    def __init__(self, reason: str | OSError) -> None:
        super().__init__(str(reason))
        self.reason = reason

    def __str__(self) -> str:
        return f"<urlopen error {self.reason}>"


class HTTPError(URLError):
    code: int
    status: int
    msg: str
    url: str

    def __init__(self, url: str, code: int, msg: str, hdrs: own[HTTPMessage], fp: own[HTTPResponse | None]) -> None:
        super().__init__(msg)
        self._BaseException__quoted = "()"
        self.code = code
        self.status = code
        self.msg = msg
        self.url = url
        self.__headers: Cell[HTTPMessage] = cell(hdrs)
        self.__answer: Cell[HTTPResponse] = cell(empty_answer(code, msg, url) if fp is None else fp)

    @property
    def headers(self) -> borrow[HTTPMessage]:
        return self.__headers.at()

    @property
    def hdrs(self) -> borrow[HTTPMessage]:
        return self.__headers.at()

    @property
    def closed(self) -> bool:
        return self.__answer.at().closed

    def read(self, amt: int | None = None) -> bytes:
        return self.__answer.at().read(amt)

    def readline(self, limit: int = -1) -> bytes:
        return self.__answer.at().readline(limit)

    def readlines(self) -> list[bytes]:
        return self.__answer.at().readlines()

    def close(self) -> None:
        self.__answer.at().close()

    def getcode(self) -> int:
        return self.code

    def geturl(self) -> str:
        return self.url

    def info(self) -> borrow[HTTPMessage]:
        return self.__headers.at()

    def __enter__(self) -> Self:
        if self.closed:
            raise ValueError("I/O operation on closed file")
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __str__(self) -> str:
        return f"HTTP Error {self.code}: {self.msg}"

    def __repr__(self) -> str:
        return f"<HTTPError {self.code}: {self.msg!r}>"


class ContentTooShortError(URLError):
    content: tuple[str, HTTPMessage]

    def __init__(self, message: str, content: own[tuple[str, HTTPMessage]]) -> None:
        super().__init__(message)
        self.content = content
