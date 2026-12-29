class Entry:
    def __init__(self, day, pid, text):
        self.day = day
        self.pid = pid
        self.text = text
        self.repeats = 1


def parse(lines):
    entries = []
    for line in lines:
        day, pid, text = line.split(",")
        entries.append(Entry(int(day), int(pid) if pid else None, text))
    return entries


def main():
    for e in parse(["1,22,a", "2,,b"]):
        print(e.day, e.pid, e.text, e.repeats)


if __name__ == "__main__":
    main()
