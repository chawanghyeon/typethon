import subprocess
import sys


def main() -> None:
    subprocess.run([sys.executable, "-V"], check=True)
    print(sys.executable)


if __name__ == "__main__":
    main()
