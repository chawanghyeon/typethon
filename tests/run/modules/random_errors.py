import random


def main() -> None:
    random.seed(1)
    empty: list[int] = []
    for attempt in range(4):
        try:
            if attempt == 0:
                print(random.choice(empty))
            elif attempt == 1:
                print(random.randrange(0))
            elif attempt == 2:
                print(random.sample([1, 2, 3], 4))
            else:
                print(random.randrange(1, 10, 0))
        except IndexError as e:
            print("IndexError", e)
        except ValueError as e:
            print("ValueError", e)


if __name__ == "__main__":
    main()
