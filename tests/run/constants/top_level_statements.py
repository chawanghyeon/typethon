PRIMES = [2, 3, 5, 7]
SEEN: dict[int, bool] = {}
TOTAL = 0
NAMES = ["a", "b"]

for p in PRIMES:
    SEEN[p] = True
    TOTAL += p

if TOTAL > 10:
    NAMES.append("big")
else:
    NAMES.append("small")

NAMES[0] = "first"
print("loaded", TOTAL, NAMES)


def describe(n: int) -> str:
    return f"{n} is {'prime' if n in SEEN else 'not prime'}"


def main() -> None:
    print(describe(5), describe(6))
    print(TOTAL, len(SEEN))


if __name__ == "__main__":
    main()
