from dataclasses import dataclass


@dataclass
class User:
    name: str
    tags: list[str]


def main() -> None:
    db = {"a": User("a", []), "b": User("b", [])}
    found = [db[k] for k in ["a", "b"] if k in db]
    db["c"] = User("c", [])
    print(found)


if __name__ == "__main__":
    main()
