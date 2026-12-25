import subprocess


def main() -> None:
    p = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    print(p.communicate(b"a")[0])


if __name__ == "__main__":
    main()
