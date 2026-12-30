import math


def solve(f, low, high):
    while high - low > 1e-9:
        mid = (low + high) / 2
        if f(low) * f(mid) <= 0:
            high = mid
        else:
            low = mid
    return low


def total(f, xs):
    out = 0.0
    for x in xs:
        out += f(x) * 2
    return out


def named(rows, title, keep):
    return [title(r) for r in rows if keep(r)]


class Curve:
    def __init__(self, shape, scale=1):
        self.shape = shape
        self.scale = scale

    def at(self, t):
        return self.shape(t) * self.scale


def main():
    target = 2.0
    print(round(solve(lambda x: x * x - target, 0.0, 2.0), 6))
    print(round(solve(math.cos, 1.0, 2.0), 6))
    print(total(lambda n: n / 2, [1, 2, 3]))
    print(named(["ab", "c", ""], lambda s: s.upper() + "!", lambda s: len(s) > 0))
    print(Curve(lambda t: 1 - t).at(0.25), Curve(lambda t: t**2, 3).at(0.5))


if __name__ == "__main__":
    main()
