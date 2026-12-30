from typing import Any

from pydantic import BaseModel, model_serializer


class Boat(BaseModel):
    name: str
    length: float


class Port(BaseModel):
    boats: list[Boat]
    pair: tuple[Boat, int]
    many: tuple[int, ...] = (1, 2, 3)
    by_number: dict[int, Boat] = {}
    raw: dict[str, Any] = {}
    marks: set[int] = {4}


class Whole(BaseModel):
    a: int
    b: int

    @model_serializer
    def shown(self) -> dict[str, int]:
        return {"a": self.a, "b": self.b}


class Holder(BaseModel):
    whole: Whole
    n: int = 1


def main() -> None:
    x, y, z = Boat(name="x", length=1.0), Boat(name="y", length=2.0), Boat(name="z", length=3.0)
    p = Port(
        boats=[x, y, z],
        pair=(Boat(name="p", length=9.0), 7),
        by_number={1: Boat(name="n", length=5.0), 2: Boat(name="m", length=6.0)},
    )
    p.raw = {"rows": [{"a": 1, "b": 2}, {"a": 3, "b": 4}], "k": 1}
    print(p.model_dump_json(include={"boats": {0: {"name"}, -1: True}}))
    print(p.model_dump_json(exclude={"boats": {0, 1}, "marks": True}))
    print(p.model_dump(mode="json", include={"boats": {"__all__": {"name"}, 1: {"length"}}}))  # type: ignore
    print(p.model_dump(mode="json", exclude={"boats": {"__all__": {"name"}, 1: {"length"}}}))  # type: ignore
    print(p.model_dump(mode="json", include={"pair": {0: {"name"}}, "many": {-1, 0}}))
    print(p.model_dump(mode="json", exclude={"pair": {1}, "many": {1: ...}, "boats": ...}))  # type: ignore
    print(p.model_dump_json(include={"by_number": {1: {"name"}}}))
    print(p.model_dump_json(exclude={"by_number": {1: {"name"}, 2: True}, "boats": True}))
    print(p.model_dump(mode="json", include={"raw": {"rows": {0: {"a"}}}}))
    print(p.model_dump_json(include={"raw": {"rows": {"__all__": {"b"}}, "k": True}, "marks": {9}}))
    print(p.model_dump_json(include={"boats": {7}}), p.model_dump(mode="json", include={"pair": {5}}))
    h = Holder(whole=Whole(a=1, b=2))
    print(h.model_dump_json(include={"whole": {"a"}}), h.model_dump(mode="json", exclude={"whole": {"a"}}))
    print(h.whole.model_dump_json(include={"b"}))


if __name__ == "__main__":
    main()
