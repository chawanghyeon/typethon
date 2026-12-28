import os


def main() -> None:
    env = os.environ
    print(env.get("NO_SUCH_NAME_HERE", "unset"))


if __name__ == "__main__":
    main()
