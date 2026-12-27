from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Person:
    name: str


def main() -> None:
    people = [Person("ann"), Person("bob")]
    name = people[0].name

    def letters() -> Iterator[str]:
        for i in range(3):
            yield name[i]

    print(list(letters()))
    name = people[1].name
    for letter in letters():
        print(letter, name)


if __name__ == "__main__":
    main()
