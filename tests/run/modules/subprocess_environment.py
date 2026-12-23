import subprocess


def child(env: dict[str, str]) -> str:
    try:
        done = subprocess.run(["sh", "-c", "echo $SHOWN$EXTRA"], env=env, capture_output=True, text=True, check=False)
        return done.stdout.strip()
    except ValueError:
        return "refused"


def main() -> None:
    path = "/usr/bin:/bin"
    print(child({"PATH": path, "SHOWN": "a=b"}))
    print(child({"PATH": path, "SHOWN": "x\x00EXTRA=y"}))
    print(child({"PATH": path, "SHOWN\x00EXTRA": "y"}))
    print(child({"PATH": path, "SHOWN=": "y"}))


if __name__ == "__main__":
    main()
