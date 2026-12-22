import subprocess


def main() -> None:
    flag = True
    print(subprocess.run(["echo", "hi"], capture_output=True, text=flag).stdout)


if __name__ == "__main__":
    main()
