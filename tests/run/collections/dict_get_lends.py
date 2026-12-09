from dataclasses import dataclass


@dataclass
class Account:
    owner: str
    balance: int


def describe(a: Account | None) -> str:
    return "missing" if a is None else f"{a.owner}:{a.balance}"


def main() -> None:
    groups: dict[str, list[int]] = {"a": [1, 2], "b": []}
    found = groups.get("a")
    if found is not None:
        found.append(3)
    print(groups, groups.get("z"), groups.get("a") is None)
    accounts: dict[int, Account] = {1: Account("ann", 10), 2: Account("bob", 5)}
    acct = accounts.get(2)
    if acct is not None:
        acct.balance += 100
    print(accounts[2], describe(accounts.get(1)), describe(accounts.get(9)))
    missing = accounts.get(7)
    print(missing, missing is None)
    names: dict[str, str] = {"x": "y"}
    print(names.get("x"), names.get("q"))
    total = 0
    for key in [1, 2, 3]:
        a = accounts.get(key)
        if a is None:
            continue
        total += a.balance
    print(total)


if __name__ == "__main__":
    main()
