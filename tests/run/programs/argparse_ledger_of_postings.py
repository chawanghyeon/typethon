from __future__ import annotations

import csv
import io
import re
from argparse import ArgumentParser
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from itertools import accumulate, chain, groupby
from operator import attrgetter
from pathlib import Path
from typing import Final, Literal, NamedTuple, TypedDict

Side = Literal["debit", "credit"]
CENT: Final = Decimal("0.01")
LINE = re.compile(r"^(?P<code>[A-Z]{2}\d{3})\s+(?P<side>[DC])\s+(?P<amount>\d+(?:\.\d{1,2})?)(?:\s+#\s*(?P<memo>.*))?$")


class Posting(NamedTuple):
    code: str
    side: Side
    amount: Decimal
    memo: str | None = None

    @property
    def signed(self) -> Decimal:
        return self.amount if self.side == "debit" else -self.amount


class Totals(TypedDict, total=False):
    debit: Decimal
    credit: Decimal


@dataclass(frozen=True, slots=True)
class Account:
    code: str
    name: str
    rate: Decimal = Decimal(0)

    def fee(self, base: Decimal) -> Decimal:
        return (base * self.rate).quantize(CENT, rounding=ROUND_HALF_UP)


def parse(lines: Iterable[str]) -> tuple[list[Posting], list[str]]:
    good: list[Posting] = []
    bad: list[str] = []
    for no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        m = LINE.match(line)
        if m is None:
            bad.append(f"line {no}: {line!r}")
            continue
        side: Side = "debit" if m["side"] == "D" else "credit"
        good.append(Posting(m["code"], side, Decimal(m["amount"]), m["memo"]))
    return good, bad


def totals(postings: Iterable[Posting]) -> dict[str, Totals]:
    found: dict[str, Totals] = {}
    for p in postings:
        t = found.setdefault(p.code, {})
        if p.side == "debit":
            t["debit"] = t.get("debit", Decimal(0)) + p.amount
        else:
            t["credit"] = t.get("credit", Decimal(0)) + p.amount
    return found


def table(rows: Mapping[str, Totals], accounts: dict[str, Account]) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["code", "name", "debit", "credit", "fee"])
    for code in sorted(rows):
        t = rows[code]
        acc = accounts.get(code, Account(code, "?"))
        d, c = t.get("debit", Decimal(0)), t.get("credit", Decimal(0))
        w.writerow([code, acc.name, d, c, acc.fee(d - c)])
    return out.getvalue()


def main() -> None:
    ap = ArgumentParser(prog="ledger")
    ap.add_argument("--files", nargs="*", type=Path, default=[])
    ap.add_argument("-r", "--rate", type=Decimal, default=Decimal("0.015"))
    ap.add_argument("--only", choices=["debit", "credit"])
    args = ap.parse_args()
    text = """
// opening
AB123 D 10.5 # rent, "march"
AB123 C 3
CD456 C 99.99
AB123  D  0.05  #
zz bad
CD456 D 100.005
"""
    lines = list(chain.from_iterable([p.read_text().splitlines() for p in args.files])) or text.splitlines()
    postings, bad = parse(lines)
    if args.only:
        postings = [p for p in postings if p.side == args.only]
    accounts = {
        a.code: a for a in (Account("AB123", "Rent", args.rate), replace(Account("CD456", "Card"), rate=args.rate * 2))
    }
    print(table(totals(postings), accounts), end="")
    for code, group in groupby(sorted(postings, key=attrgetter("code")), key=attrgetter("code")):
        parts = list(group)
        print(code, [str(x) for x in accumulate([p.signed for p in parts])], [p.memo for p in parts])
    for b in bad:
        print("bad", b)


if __name__ == "__main__":
    main()
