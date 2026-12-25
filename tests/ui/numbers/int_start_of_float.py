import random


def human(size):
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%.1f TB" % size


def average(xs):
    total = 0
    for x in xs:
        total += x
    return total / len(xs) if xs else 0


def half(n):
    n /= 2
    return n


class Acc:
    def __init__(self):
        self.total = 0
        self.n = 0

    def add(self, v):
        self.total += v
        self.n += 1

    def mean(self):
        return self.total / self.n


def backoff(n, base=1.0, cap=30):
    return min(cap, base * 2 ** n)


def clamp(v, lo=0, hi=1):
    return max(lo, min(hi, v))


def main():
    print(human(5000), human(3))
    print(average([1.5, 2.5]), half(3))
    a = Acc()
    a.add(2.5)
    print(a.mean(), a.total)
    print(backoff(3), backoff(9), clamp(0.5))
    best = 0
    for v in [0.5, 1.5]:
        if v > best:
            best = v
    print(best)
    start = 0
    start = start + 0.5
    print(start)
    low = None
    for v in [3.0, 1.0]:
        if low is None or v < low:
            low = v
    print(low)


if __name__ == "__main__":
    main()
