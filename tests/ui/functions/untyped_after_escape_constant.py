class Colors:
    RED = "\033[91m"
    END = "\033[0m"


class Shell:
    def framed(self, text):
        return "[" + text + "]"

    def greet(self, name: str) -> None:
        line = self.framed(f"{Colors.RED}{name!r:>8}{Colors.END}")
        print(line)


if __name__ == "__main__":
    Shell().greet("ada")
