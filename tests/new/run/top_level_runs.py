

class Loud:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("end", self.name)


N = 3
N += 1
M = N * 2
LOG: list[str] = []


def note(text: str) -> int:
    global LOG
    LOG.append(text)
    return len(LOG)


note("a")
if N > 3:
    LEVEL = "high"
else:
    LEVEL = "low"
try:
    COUNT = int("x")
except ValueError as e:
    print("bad", e)
    COUNT = 7
FIRST, *REST = [note("b"), note("c")]
LEFT, RIGHT = Loud("left"), 5
for i in range(2):
    square = i * i
    print(square)
print(i)
while N < 10:
    N += 4


def show(a: int = M) -> None:
    print(a, N, M, LEVEL, COUNT, FIRST, REST, LEFT.name, RIGHT, LOG)


show()
del LOG[0]
assert LOG, "left"
match COUNT:
    case 7:
        show(1)
    case _:
        pass
