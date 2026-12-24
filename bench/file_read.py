import os
import tempfile


def write_log(path: str, n: int, seed: int) -> None:
    levels = ["info", "debug", "error", "info", "warning"]
    with open(path, "w") as f:
        for i in range(n):
            seed = (seed * 1103515245 + 12345) % 2147483648
            level = levels[seed % len(levels)]
            f.write(f"{level} {seed % 5003} request {i} done\n")


def error_total(path: str) -> int:
    total = 0
    with open(path) as f:
        for line in f:
            if line.startswith("error"):
                total += int(line.split()[1])
    return total


def read_all(path: str) -> str:
    with open(path) as f:
        return f.read()


def main() -> None:
    n_lines = 30000
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "requests.log")
        write_log(path, n_lines, 42)
        print(error_total(path))
        text = read_all(path)
        print(len(text), text.count("\n"), text.count("warning"))


if __name__ == "__main__":
    main()
