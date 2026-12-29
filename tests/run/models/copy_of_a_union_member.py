from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel

from typethon import inout


class MarkBase(BaseModel):
    score: int = 1

    def same(self) -> Self:
        return self.model_copy()


class Oral(MarkBase):
    form: Literal["oral"] = "oral"


class Written(MarkBase):
    form: Literal["written"] = "written"
    pages: int = 2


def add(mark: Oral | Written, held: inout[list[Oral | Written]]) -> int:
    held.append(mark.model_copy())
    return len(held)


class Pupil(BaseModel):
    marks: list[Oral | Written] = []


PUPILS: list[Pupil] = [Pupil()]


def based(mark: Oral | Written) -> MarkBase:
    found: MarkBase = mark.model_copy()
    print(found.score)
    return mark.same()


def put(at: int, mark: Oral | Written) -> None:
    global PUPILS
    PUPILS[at].marks.append(mark.model_copy())


def keep(mark: Oral | Written, marks: list[Oral | Written]) -> None:
    print(mark.model_copy(), mark.same())


def main() -> None:
    marks: list[Oral | Written] = [Oral()]
    m: Oral | Written = Written(score=4)
    marks.append(m.model_copy())
    marks.append(m.same())
    keep(m, marks)
    print(add(m, marks), based(m))
    put(0, m)
    print(PUPILS)
    for x in marks:
        print(x, type(x).__name__)


if __name__ == "__main__":
    main()
