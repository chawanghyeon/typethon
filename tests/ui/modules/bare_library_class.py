import subprocess
from collections import defaultdict, deque

SEEN: dict[str, deque] = defaultdict(deque)


def ran(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True)


def main() -> None:
    print(ran(["echo", "hi"]).stdout, len(SEEN))


if __name__ == "__main__":
    main()
