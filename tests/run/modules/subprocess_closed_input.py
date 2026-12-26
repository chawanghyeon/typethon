import os
import subprocess


def main() -> None:
    os.close(0)
    done = subprocess.run(["cat"], check=False, capture_output=True, timeout=20.0)
    print("ended", done.returncode != 0, done.stdout, flush=True)
    os.close(2)
    try:
        subprocess.run(["no-such-program-here"], check=False, stderr=subprocess.DEVNULL)
    except OSError as e:
        print(type(e).__name__, e)


if __name__ == "__main__":
    main()
