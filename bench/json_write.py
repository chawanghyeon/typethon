import json


def make_users(n: int, seed: int) -> list[dict[str, int | str]]:
    cities = ["Seoul", "Paris", "Lima", "Oslo", "Cairo"]
    users: list[dict[str, int | str]] = []
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        city = cities[seed % len(cities)]
        users.append({"city": city, "id": i, "name": f"user{seed % 1000}", "score": seed % 10007})
    return users


def make_grid(n: int, seed: int) -> list[list[float]]:
    grid: list[list[float]] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        grid.append([seed % 1000 / 8, seed % 100003 / 7, seed % 4001 / 100])
    return grid


def main() -> None:
    n_rows = 5000
    users = json.dumps(make_users(n_rows, 42), separators=(",", ":"))
    grid = json.dumps(make_grid(n_rows, 7), separators=(",", ":"))
    print(len(users), users.count("7"), users[:50])
    print(len(grid), grid.count("7"), grid[:50])


if __name__ == "__main__":
    main()
