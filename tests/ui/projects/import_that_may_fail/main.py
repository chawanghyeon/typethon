try:
    from fast import total
except ImportError:
    from slow import total

try:
    from checked import size
except ImportError:
    from slow import size


def main() -> None:
    print(total([1, 2]), size([1]))


if __name__ == "__main__":
    main()
