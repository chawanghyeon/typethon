from pydantic import BaseModel, Field, ValidationError


class Code(BaseModel):
    letters: str = Field(default="a", pattern=r"^[a-z]+$")
    pairs: str = Field(default="ab", pattern=r"^(ab|cd){1,3}$")
    nested: str = Field(default="ab", pattern=r"^(a+)+b$")
    inside: str = Field(default="b", pattern=r"b|c?d")
    word: str = Field(default="a cat", pattern=r"\bcat\b")
    lazy: str = Field(default="xy", pattern=r"^x*?y??$")
    empty: str = Field(default="", pattern=r"(a|b)*")


def wrong(e: ValidationError) -> str:
    return str(e).split("\n")[1]


def check(name: str, text: str) -> str:
    try:
        Code.model_validate({name: text})
        return "fits"
    except ValidationError as e:
        return wrong(e)


def main() -> None:
    for name, texts in [
        ("letters", ["a", "", "aB", "a\n", "é"]),
        ("pairs", ["ab", "abcdab", "abcdabcd", "abc", ""]),
        ("nested", ["aaab", "a" * 200, "b"]),
        ("inside", ["xxbxx", "xcd", "c", ""]),
        ("word", ["a cat", "cat", "concat", "cat's", "cats"]),
        ("lazy", ["", "x", "xxy", "xyx"]),
        ("empty", ["", "zzz"]),
    ]:
        for text in texts:
            print(name, len(text), check(name, text))
    print(check("letters", "a" * 5_000_000), check("nested", "a" * 100_000 + "b"))


if __name__ == "__main__":
    main()
