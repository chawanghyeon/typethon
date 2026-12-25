import subprocess


def main() -> None:
    command = ["printf", "caf\\351 ok"]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    print(result.returncode, ascii(result.stdout))
    print(repr(subprocess.check_output(command, errors="ignore")))
    try:
        subprocess.run(command, capture_output=True, encoding="utf-8", errors="strict", check=False)
    except UnicodeDecodeError as e:
        print(e)


if __name__ == "__main__":
    main()
