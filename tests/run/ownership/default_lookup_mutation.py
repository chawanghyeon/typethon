from __future__ import annotations


def main() -> None:
    groups: dict[str, list[int]] = {"a": [1]}
    for key in ("a", "b"):
        found = groups.get(key, [])
        found.append(2)
        print(key, found)
    print(groups)
    groups.setdefault("c", []).append(5)
    groups.setdefault("a", []).append(6)
    print(groups)
    words: dict[str, int] = {}
    for w in ("x", "y", "x"):
        words[w] = words.get(w, 0) + 1
    print(words)
    names = {"k": "v"}
    print(names.get("k", "?"), names.get("z", "?"))


if __name__ == "__main__":
    main()
