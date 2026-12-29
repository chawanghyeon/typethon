import subprocess


def run(command: str) -> str:
    try:
        subprocess.run(command, shell=True, check=True)
    except subprocess.SubprocessError as e:
        return f"{e!r} {e}"
    return "ran"


def main() -> None:
    print(run("exit 3"), run("true"))
    try:
        subprocess.check_output(["false", "it's"], text=True)
    except subprocess.CalledProcessError as e:
        print(repr(e))
        print([e.returncode, len(e.cmd)])
    try:
        raise subprocess.TimeoutExpired(["sleep", "2"], 0.5)
    except subprocess.TimeoutExpired as e:
        print(repr(e), e)


if __name__ == "__main__":
    main()
