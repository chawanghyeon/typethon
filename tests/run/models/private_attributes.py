from typing import Self

from pydantic import BaseModel, PrivateAttr

from typethon import inout


class Counter(BaseModel):
    name: str
    _hits: int = 0
    _log: list[str] = PrivateAttr(default_factory=list)

    def hit(self: inout[Self], who: str) -> int:
        self._hits += 1
        self._log.append(who)
        return self._hits

    def history(self) -> str:
        return ",".join(self._log)


class Sub(Counter):
    _extra: str = PrivateAttr(default="e")

    def extra(self) -> str:
        return self._extra + str(self._hits)


def main() -> None:
    c = Counter(name="c1")
    c.hit("a")
    c.hit("b")
    print(c, repr(c), c.history())
    d = Counter(name="c1")
    print(c == d, c.model_dump_json())
    e = Counter.model_validate_json('{"name": "z"}')
    print(e.hit("q"), e.history())
    s = Sub(name="s")
    s.hit("x")
    print(s.extra(), repr(s))
    f = Sub.model_validate_json('{"name": "f"}')
    print(f.extra(), f.history() == "")


if __name__ == "__main__":
    main()
