from dataclasses import dataclass


@dataclass
class Doc:
    lines: list[str]
    title: str


def main() -> None:
    grid = [[1], [2, 3]]
    grid[0] += grid[1]
    grid[1] += grid[1]
    print(grid)
    xs = [1, 2]
    xs += xs
    print(xs)
    words = ["a", "b"]
    words[0] += words[1]
    words[1] += words[1]
    print(words)
    doc = Doc(["x"], "T")
    doc.lines += doc.lines
    doc.title += doc.title
    print(doc)


if __name__ == "__main__":
    main()
