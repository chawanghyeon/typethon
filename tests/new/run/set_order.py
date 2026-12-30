from dataclasses import dataclass
def main() -> None:
    s = {3, 9}
    print(s, {10, 5, 7, 100, 33}, {1000003, 8, 16, 24, 32, 40})
    t: set[int] = set()
    for i in range(40):
        t.add(i * 7919 - 100000)
    print(t)
    t.discard(-100000 + 7919)
    t.add(5)
    print(t.pop(), t.pop(), len(t))
    u = {x * x for x in range(-20, 20)}
    print(u, u | t, u & {1, 4, 9}, u - {1, 4, 9}, u ^ {1, 2, 3})
    print({-1, -2, 2305843009213693951, -9223372036854775807, 9223372036854775807})
    print({1.5, 2.0, -3.25, 1e300, 0.1, -0.0, 1e-320})
    print({(1, 2), (3, 4), (-1, 0)}, {(1.5, True), (2.5, False)})
    d = {1: "a", -1: "b"}
    print(d[1], (1, 2) in {(1, 2): 3}, 1.0 in {1.0: 2})
    u &= {1, 4, 9, 16}
    u ^= {1, 5}
    print(u, u <= {4, 9, 16, 5}, sorted(u))
if __name__ == "__main__":
    main()
