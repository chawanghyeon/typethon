from http.server import BaseHTTPRequestHandler


class Log:
    def write(self, text: str, *args: int) -> str:
        return text + str(len(args))


class Loud(Log):
    def write(self, text, *args):
        return text.upper() + str(sum(args))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(fmt % args)


def main() -> None:
    print(Loud().write("a", 1, 2), Log().write("b", 3))


if __name__ == "__main__":
    main()
