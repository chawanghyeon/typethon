from pathlib import Path


def prose(text):
    return text.splitlines()


def shown(name):
    print(name)


def audit(paths):
    for path in paths:
        for line in prose(path.read_text(encoding="utf-8")):
            shown(line.strip())


if __name__ == "__main__":
    note = Path("text_read_from_a_path.txt")
    note.write_text(" a\nb \n")
    audit([note])
    note.unlink()
