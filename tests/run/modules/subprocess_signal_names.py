import subprocess


def ended(code: int) -> str:
    try:
        raise subprocess.CalledProcessError(code, ["tool"])
    except subprocess.CalledProcessError as e:
        return str(e)


def main() -> None:
    for number in range(1, 33):
        print(ended(-number))
    for code in (-99, 0, 2):
        print(ended(code))


if __name__ == "__main__":
    main()
