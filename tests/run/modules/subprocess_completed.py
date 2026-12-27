import subprocess


def explain(done: subprocess.CompletedProcess[str]) -> str:
    try:
        done.check_returncode()
    except subprocess.CalledProcessError as e:
        return f"{e} {e.cmd} out={e.stdout!r} same={e.output!r} err={e.stderr!r}"
    return "fine"


def sizes(done: subprocess.CompletedProcess[bytes]) -> tuple[int, int]:
    try:
        done.check_returncode()
    except subprocess.CalledProcessError as e:
        return len(e.stdout), len(e.stderr)
    return 0, 0


def built() -> None:
    print(subprocess.CompletedProcess(["tool"], 0, "", ""))
    print(subprocess.CompletedProcess(["tool", "-q"], 1, b"", b"bad"))
    print([subprocess.CompletedProcess(["t"], 0, "x", "")])
    print(explain(subprocess.CompletedProcess(["tool", "x"], 3, "partial", "went wrong")))
    print(explain(subprocess.CompletedProcess(["tool"], 0, "all", "")))
    print(sizes(subprocess.CompletedProcess(["tool"], 2, b"abc", b"")))


def started() -> None:
    print(subprocess.run(["true"], check=False))
    print(subprocess.run(["true"], capture_output=True, check=False))
    print(subprocess.run(["true"], capture_output=True, text=True, check=False))
    print(subprocess.run(["true"], stdout=subprocess.PIPE, text=True, check=False))
    print(subprocess.run(["true"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False))
    print(subprocess.run(["true"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False))
    script = "echo o; echo e >&2; exit 4"
    print(explain(subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=False)))


def main() -> None:
    built()
    started()


if __name__ == "__main__":
    main()
