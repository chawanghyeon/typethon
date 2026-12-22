from typing import NewType

UserId = NewType("UserId", int)
Email = NewType("Email", str)


def describe(uid: UserId, email: Email) -> str:
    return f"{uid}:{email}"


def next_id(uid: UserId) -> UserId:
    return UserId(uid + 1)


def main() -> None:
    a = UserId(7)
    mail = Email("a@b.c")
    print(describe(a, mail), next_id(a), a + 1, a == UserId(7))
    ids: dict[UserId, Email] = {a: mail}
    print(ids, len(ids))
    total = 0
    for k in ids:
        total += k
    print(total)
    names: list[Email] = [mail, Email("x@y.z")]
    print(names, UserId(3) < UserId(4))


if __name__ == "__main__":
    main()
