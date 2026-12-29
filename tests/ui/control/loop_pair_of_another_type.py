def results() -> list[tuple[int, str]]:
    return [(5990, "Bibi"), (6245, "Ana")]


def show(time):
    seconds, rest = divmod(time, 100)
    return f"{seconds}.{rest:02}"


def main() -> None:
    for part in ["Ana,1:02.45", "Bibi,59.90"]:
        name, time = part.split(",")
        print(name, time)
    for place, (time, name) in enumerate(results(), 1):
        print(place, show(time), name)


if __name__ == "__main__":
    main()
