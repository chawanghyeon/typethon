from dataclasses import dataclass


@dataclass
class Person:
    name: str
    age: int
    score: float


def make_people(n: int, seed: int) -> list[Person]:
    names = ["ann", "bob", "carol", "dave", "erin", "frank", "grace"]
    people: list[Person] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        name = f"{names[seed % len(names)]}{seed // 7 % 10007}"
        people.append(Person(name, 18 + seed // 65536 % 60, seed // 11 % 100000 / 100))
    return people


def age_check(people: list[Person]) -> int:
    check = 0
    for person in people:
        check = (check * 31 + person.age + len(person.name)) % 1000000007
    return check


def weighted_score(people: list[Person]) -> float:
    total = 0.0
    for i, person in enumerate(people):
        total += person.score * (i % 10)
    return total


def main() -> None:
    n_people = 10000
    people = make_people(n_people, 42)
    people.sort(key=lambda person: (person.age, person.name))
    print(people[0].name, people[n_people // 2].name, people[-1].name, age_check(people))
    people.sort(key=lambda person: person.score)
    print(people[0].name, people[n_people // 2].name, people[-1].name, f"{weighted_score(people):.2f}")


if __name__ == "__main__":
    main()
