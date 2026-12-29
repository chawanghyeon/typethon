def palette(on):
    def paint(code, s):
        return f"<{code}>{s}" if on else s

    return {
        "red": lambda s: paint("31", s),
        "dim": lambda s: paint("2", s),
    }


def main():
    bold = palette(True)["red"]
    print(bold("a"), palette(False)["dim"]("b"))


if __name__ == "__main__":
    main()
