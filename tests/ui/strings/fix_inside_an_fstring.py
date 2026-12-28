def half(x: float) -> float:
    return x / 2


def main() -> None:
    sizes = {"w": 3, "h": 8}
    print(f'{half(sizes["h"])} high')
    print(f"{half(sizes['w'])} wide")
    print(f"""{half(sizes["w"])} and {half(sizes['h'])}""")


if __name__ == "__main__":
    main()
