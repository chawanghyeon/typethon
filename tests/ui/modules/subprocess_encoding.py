import subprocess


def main() -> None:
    print(subprocess.check_output(["echo", "hi"], encoding="latin-1"))


if __name__ == "__main__":
    main()
