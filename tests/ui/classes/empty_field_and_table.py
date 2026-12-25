class Command:
    registry = {}

    def __init__(self, name, help=""):
        self.name = name
        self.help = help
        Command.registry[name] = self


HANDLERS = {}
SEEN = []
COUNTS = {}


def register(name):
    HANDLERS[name] = len(name)
    SEEN.append(name)
    COUNTS[name] = COUNTS.get(name, 0) + 1


class Bot:
    def __init__(self):
        self.users = {}
        self.groups = {}
        self.tags = {}
        self.seen = set()
        self.log = []
        self.cache = {}
        self.last = None

    def handle(self, user, text):
        self.users[user] = self.users.get(user, 0) + 1
        self.groups.setdefault(user, []).append(text)
        if user not in self.tags:
            self.tags[user] = []
        self.tags[user].append(text)
        self.seen.add(user)
        self.log.append((user, text))
        self.last = text
        if text in self.cache:
            return self.cache[text]
        self.cache[text] = text.upper()
        return self.cache[text]


def main():
    register("a")
    c = Command("start", "x")
    print(sorted(Command.registry), HANDLERS, SEEN, COUNTS)
    b = Bot()
    print(b.handle("u", "hello"), b.handle("u", "hello"))
    print(b.users, b.groups, b.tags, b.seen, b.log, b.last)
    print(c.name)


if __name__ == "__main__":
    main()
