import os
import subprocess
import time


def broken_pipe() -> None:
    p = subprocess.Popen(["true"], stdin=subprocess.PIPE)
    time.sleep(0.2)
    try:
        with p:
            if p.stdin is not None:
                p.stdin.write(b"x")
    except BrokenPipeError:
        print("broken")
    print(p.returncode)


def finished_children() -> None:
    for _ in range(30):
        subprocess.Popen(["true"])
        time.sleep(0.02)
    shown = subprocess.run(["ps", "-o", "stat=,ppid="], capture_output=True, text=True, check=False).stdout
    mine = [line for line in shown.splitlines() if line.split()[1] == str(os.getpid())]
    print(sum(1 for line in mine if line.startswith("Z")) < 5)


def closed_reader() -> None:
    reading, writing = os.pipe()
    os.close(reading)
    try:
        os.write(writing, b"x")
    except BrokenPipeError:
        print("no reader")
    os.close(writing)


def main() -> None:
    closed_reader()
    broken_pipe()
    finished_children()


if __name__ == "__main__":
    main()
