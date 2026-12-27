def summary(name: str, wins: int, losses: int) -> str:
    return name + " won " + wins + " of " + str(wins + losses)


def counted(wins: int) -> str:
    text = wins + " wins"
    return text


def grown(share: float) -> str:
    text = "share "
    text += share
    return text


def main() -> None:
    print(summary("Reds", 3, 4), counted(3), grown(0.5))


if __name__ == "__main__":
    main()
