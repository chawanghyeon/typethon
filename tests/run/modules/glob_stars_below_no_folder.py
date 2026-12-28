import glob
import os

BASE = "/tmp/typethon_glob_stars"


def show(pattern: str) -> None:
    print(pattern, sorted(glob.glob(pattern, recursive=True)))


def main() -> None:
    os.makedirs(os.path.join(BASE, "a", "deep"), exist_ok=True)
    with open(os.path.join(BASE, "a", "notes"), "w") as f:
        f.write("x")
    show(BASE + "/a/**")
    show(BASE + "/missing/**")
    show(BASE + "/a/notes/**")
    show(BASE + "/*/notes/**")
    show(BASE + "/missing/**/")
    print(sorted(glob.glob("**", root_dir=BASE, recursive=True)))
    print(sorted(glob.glob("**", root_dir=BASE + "/missing", recursive=True)))
    print(sorted(glob.glob("missing/**", root_dir=BASE, recursive=True)))


if __name__ == "__main__":
    main()
