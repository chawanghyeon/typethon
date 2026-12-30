from typethon import own
class G:
    def greet(self, name: str) -> str:
        return f"hi {name}"
class Service:
    def __init__(self, g: own[G]) -> None:
        self.g: G = g
def main() -> None:
    s = Service(G())
    print(s.g.greet("a"))
if __name__ == "__main__":
    main()
