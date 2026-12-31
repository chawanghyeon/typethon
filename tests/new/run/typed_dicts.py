from typing import NotRequired, TypedDict

from typethon import inout


class Song(TypedDict):
    name: str
    plays: int
    note: NotRequired[str]


def played(song: inout[Song], times: int) -> None:
    song["plays"] += times
    if "note" in song:
        song["note"] += "!"
    else:
        song["note"] = f"after {times}"


def main() -> None:
    song: Song = {"plays": 1, "name": "blue"}
    other = Song(name="red", plays=4, note="new")
    played(song, 2)
    played(song, 3)
    print(song, len(song), song == other)
    print(song.pop("note"), "note" in song, song.get("note", "none"))
    song.update(other)
    print(song, list(song.items()))
    del song["note"]
    song.update({"plays": song["plays"] + 1, "name": song["name"].upper()})
    print(song)
    for change in (played,):
        change(song, 7)
    print(song.copy())
    try:
        print(song.pop("note"), song.pop("note"))
    except KeyError as error:
        print(repr(error))


if __name__ == "__main__":
    main()
