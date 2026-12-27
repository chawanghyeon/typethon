import sys

if __name__ == "__main__":
    print("starting")
    # the length of the name is the code
    sys.exit(len("") * 2)


def count(limit: int) -> int:
    return limit + 1


print(count(2))
