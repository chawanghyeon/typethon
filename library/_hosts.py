from _sockets import Place

__all__ = ["Row", "gaierror", "rows_asked", "rows_known", "rows_of", "rows_told", "whole"]

NUMERIC = 4


def net_find(host: str, has_host: bool, service: str, plan: Raw[int]) -> str: ...


def net_ask(host: str, has_host: bool, service: str, plan: Raw[int]) -> int: ...


class gaierror(OSError):
    pass


class Row:
    def __init__(self, line: str) -> None:
        self.parts: list[str] = line.split("\t")

    def number(self, at: int) -> int:
        return int(self.parts[at])

    def place(self) -> Place:
        return Place(self.parts[4], self.number(0), self.number(5), self.number(6), self.number(7))


def whole(text: str) -> str:
    if "\0" in text:
        raise ValueError("embedded null character")
    return text


def asked_for(host: str | None, service: str) -> tuple[str, str]:
    if host is not None and not host.isascii():
        raise NotImplementedError("typethon names a host in ASCII only; write the host in its `xn--` form")
    return whole(host or ""), whole(service)


def plan_of(family: int, kind: int, proto: int, flags: int) -> Raw[int]:
    plan: Raw[int] = raw_new(4)
    for at, part in enumerate((family, kind, proto, flags)):
        raw_put(plan, at, part)
    return plan


def rows_of(host: str | None, service: str, family: int, kind: int, proto: int, flags: int) -> list[Row]:
    wanted, asked = asked_for(host, service)
    plan = plan_of(family, kind, proto, flags)
    found = net_find(wanted, host is not None, asked, plan)
    code = raw_at(plan, 0)
    raw_free(plan)
    return rows_told(code, found)


def rows_told(code: int, found: str) -> list[Row]:
    if code != 0:
        raise gaierror(code, found)
    return [Row(line) for line in found.splitlines()]


def rows_known(host: str, service: str, family: int, kind: int, proto: int, flags: int) -> list[Row]:
    wanted, asked = asked_for(host, service)
    plan = plan_of(family, kind, proto, flags | NUMERIC)
    found = net_find(wanted, True, asked, plan)
    code = raw_at(plan, 0)
    raw_free(plan)
    return [] if code != 0 else rows_told(0, found)


def rows_asked(host: str | None, service: str, family: int, kind: int, proto: int, flags: int) -> int:
    wanted, asked = asked_for(host, service)
    plan = plan_of(family, kind, proto, flags)
    file = net_ask(wanted, host is not None, asked, plan)
    raw_free(plan)
    return done(file)
