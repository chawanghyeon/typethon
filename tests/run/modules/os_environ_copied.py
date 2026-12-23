import os
import subprocess


def main() -> None:
    environment = dict(os.environ)
    environment["TYPETHON_ADDED"] = "a=b"
    print("PATH" in environment, environment["PATH"] == os.environ["PATH"], "TYPETHON_ADDED" in os.environ)
    copied = os.environ.copy()
    print(len(copied) == len(os.environ), sorted(copied) == sorted(os.environ))
    joined = {**os.environ, "TYPETHON_ADDED": "c"}
    print(joined["TYPETHON_ADDED"], len(joined) == len(environment))
    print(sum(1 for name in os.environ if name == "PATH"), [k for k, v in os.environ.items() if k == "PATH"])
    done = subprocess.run(
        ["sh", "-c", "echo $TYPETHON_ADDED"], check=False, env=environment, capture_output=True, text=True
    )
    print(done.stdout.strip())
    print(subprocess.run(["true"], check=False, env=os.environ).returncode)


if __name__ == "__main__":
    main()
