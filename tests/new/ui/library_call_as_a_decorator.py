import atexit


@atexit.register
def bye() -> None:
    print("bye")


if __name__ == "__main__":
    print("start")
