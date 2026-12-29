from typing import NamedTuple


class Chord(NamedTuple):
    root: str
    bass: str
    notes: tuple[int, ...]


def made(root: str) -> Chord:
    print("made", root)
    return Chord(root, root, (1, 2))


def named(root: str, bass: str | None) -> Chord | None:
    return None if bass is None else made(root)._replace(bass=bass)


def main() -> None:
    print(named("a", "b"), named("a", None))
    chords = [made("x"), made("y")]
    print(min(chords, key=lambda c: c.root)._replace(bass="z", root="q"))
    print([made(r)._replace(root=r + "!") for r in ("a", "b")])
    print(list(map(lambda r: made(r)._replace(root=r + "!"), ("a", "b"))))
    print(made("k")._replace(bass="w")._replace(notes=(3,)))
    for i in range(2):
        print(chords[i]._replace(bass=str(i)))


if __name__ == "__main__":
    main()
