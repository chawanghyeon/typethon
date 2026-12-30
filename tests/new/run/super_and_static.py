class G:
    def greet(self) -> str:
        return "hi"
class P(G):
    def greet(self) -> str:
        return super().greet() + "!"
    @staticmethod
    def make() -> "P":
        return P()
def meet(g: G) -> str:
    return g.greet()
def main() -> None:
    print(G().greet())
    print(meet(P()), meet(G()))
    print(P.make().greet())
if __name__ == "__main__":
    main()
