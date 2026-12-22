from typing import NotRequired, Required, TypedDict

from typethon import inout


class Movie(TypedDict):
    name: str
    year: int


class Tagged(Movie, total=False):
    tags: list[str]
    note: str


class Options(TypedDict, total=False):
    level: Required[int]
    label: str
    limit: int


class Point(TypedDict):
    x: int
    y: int
    z: NotRequired[int]


class Cast(TypedDict):
    lead: Movie
    extras: list[Movie]


def make(name: str, year: int) -> Movie:
    return {"name": name, "year": year}


def title(m: Movie) -> str:
    return m["name"] + " " + str(m["year"])


def bump(m: inout[Movie]) -> None:
    m["year"] += 1


def basics() -> None:
    m = make("Alien", 1979)
    print(m)
    print(title(m), len(m), "name" in m, "tags" in m)
    bump(m)
    m["name"] = m["name"] + "s"
    print(m, m["year"])
    shuffled: Movie = {"year": 1, "name": "x"}
    built = Movie(year=2, name="y")
    print(shuffled, built)
    print(make("a", 1) == make("a", 1), make("a", 1) == make("a", 2), shuffled == make("x", 1))
    other = m.copy()
    other["year"] = 0
    print(m, other)
    for k in m:
        print(k)
    print(list(m.keys()))


def optional_keys() -> None:
    t: Tagged = {"name": "Heat", "year": 1995, "tags": ["crime"]}
    print(t, len(t))
    if "tags" in t:
        t["tags"].append("la")
    print(t["name"], t.get("note"), t.get("note", "none"))
    t["note"] = "good"
    t["year"] += 1
    print(t)
    if "note" in t:
        print(t["note"].upper())
    print(t.pop("note"), t.pop("note", "gone"))
    del t["tags"]
    print(t, len(t))
    t["tags"] = ["new"]
    print(t)
    o: Options = {"level": 3}
    o["level"] += 1
    if "limit" in o:
        o["limit"] += 1
    else:
        o["limit"] = 10
    print(o, o.get("label", "-"), o.get("limit"))


def points() -> None:
    p: Point = {"y": 2, "x": 1}
    q: Point = {"x": 5, "y": 6, "z": 7}
    print(p, q, p == q)
    total = 0
    for key, value in q.items():
        print(key, value)
        total += value  # type: ignore
    for value in p.values():
        total += value  # type: ignore
    print(total)
    p.update(q)
    print(p)
    p.update({"x": 0})
    print(p)


def nested() -> None:
    cast: Cast = {"lead": make("A", 1), "extras": [make("B", 2), make("C", 3)]}
    cast["lead"]["year"] += 10
    cast["extras"][0]["name"] = "Bee"
    cast["extras"].append(make("D", 4))
    print(cast)
    for e in cast["extras"]:
        print(title(e))
    movies: list[Movie] = [{"name": "a", "year": 1}, make("b", 2)]
    movies.append({"year": 3, "name": "c"})
    print(movies, len(movies))


def main() -> None:
    basics()
    optional_keys()
    points()
    nested()


if __name__ == "__main__":
    main()
