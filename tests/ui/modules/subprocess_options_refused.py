import subprocess


def shell(command: str) -> None:
    subprocess.run(command, shell=True, executable="/bin/bash")


def watch(command: list[str]) -> None:
    p = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, errors="replace")
    p.wait()


def read(command: list[str]) -> str:
    return subprocess.check_output(command, text=True, errors="surrogateescape")


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
