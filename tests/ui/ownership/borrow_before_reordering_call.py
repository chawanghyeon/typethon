import heapq

from typethon import inout


def put_first(people: inout[list[list[str]]], name: str) -> None:
    people.insert(0, [name])


def by_a_function() -> None:
    people = [["ann"], ["bob"]]
    first = people[0]
    put_first(people, "zed")
    print(first, len(people))


def by_a_library() -> None:
    heap = [[3, 1], [5, 2]]
    top = heap[0]
    heapq.heappush(heap, [0, 9])
    print(top, len(heap))


def before_another_change() -> None:
    people = [["ann"], ["bob"]]
    first = people[0]
    put_first(people, "zed")
    people.append(["dan"])
    print(first, len(people))


def main() -> None:
    by_a_function()
    by_a_library()
    before_another_change()


if __name__ == "__main__":
    main()
