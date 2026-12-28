from collections import namedtuple

Person = namedtuple("Person", ["name", "age", "nick"])


def main() -> None:
    people = [Person("Ann", 31, None), Person("Bo", age=25, nick="B")]
    for p in sorted(people, key=lambda p: p.age):
        print(p.name.upper(), p.age + 1, p.nick)
    print(people[0])


if __name__ == "__main__":
    main()
