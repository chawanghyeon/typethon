import difflib
import subprocess


def main() -> None:
    print(list(difflib.unified_diff(["a", "c"], ["b", "c"], "a", "b")))
    print(subprocess.run(["true"], check=False).returncode)


if __name__ == "__main__":
    main()
