from typing import assert_never


def advice(ends):
    match ends:
        case "lf" | "none":
            return "keep"
        case "mixed":
            return "look at it"
        case _:
            assert_never(ends)


def main():
    for e in ["lf", "mixed"]:
        print(advice(e))


if __name__ == "__main__":
    main()
