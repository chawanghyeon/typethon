import subprocess


def output(words: list[str], is_text: bool) -> str:
    return subprocess.run(words, capture_output=True, text=is_text).stdout


def failed(words: list[str]) -> str:
    try:
        return subprocess.check_output(words, text=True)
    except subprocess.CalledProcessError as error:
        return error.stderr.strip()


def main() -> None:
    print(output(["echo"], True), failed(["false"]))


if __name__ == "__main__":
    main()
