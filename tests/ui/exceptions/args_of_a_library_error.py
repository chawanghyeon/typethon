import subprocess


def main() -> None:
    try:
        subprocess.run(["false"], check=True)
    except subprocess.CalledProcessError as e:
        print(e.args)


if __name__ == "__main__":
    main()
