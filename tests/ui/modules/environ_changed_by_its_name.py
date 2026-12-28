import os


def mode() -> str:
    return os.environ.get("HUNT_MODE", "unset")


def main() -> None:
    env = os.environ
    env["HUNT_MODE"] = "fast"
    print(mode(), env["HUNT_MODE"])
    env.pop("HUNT_MODE")
    print(mode())


if __name__ == "__main__":
    main()
