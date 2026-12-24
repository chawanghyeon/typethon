import shlex
from shlex import join, quote, split

from typethon import inout


def show_split(text: str) -> None:
    try:
        print(repr(text), split(text))
    except ValueError as e:
        print(repr(text), "ValueError", e)


def show_tokens(lex: inout[shlex.shlex]) -> None:
    token = lex.get_token()
    while token is not None and token != lex.eof:
        print(repr(token), lex.lineno, repr(lex.state))  # type: ignore
        token = lex.get_token()
    print("end", repr(token), repr(lex.eof), lex.lineno, repr(lex.state))  # type: ignore


def all_tokens(text: str, posix: bool, marks: str | bool) -> list[str]:
    lex = shlex.shlex(text, posix=posix, punctuation_chars=marks)
    return [token for token in lex]


def splits() -> None:
    for text in (
        "",
        "   ",
        "ls -l 'my file' \"other file\"",
        'a\\ b c\\\\d \'e\\f\' "g\\h" "i\\"j" "k\\\\l"',
        "'' \"\" x''y",
        "one#two # three",
        "tab\tnew\nline\r\nend",
        "gr\u00fc\u00dfe \ud55c\uae00 '\ud55c \uae00'",
        "say 'open",
        'say "open',
        "trailing\\",
        "a=b;c|d&&e",
    ):
        show_split(text)
    print(split("a b # rest\nc", comments=True), split("a b # rest\nc"))
    print(split("a 'b c' \"d\" e\\ f", posix=False))
    print(shlex.split("x y"))


def quotes() -> None:
    for text in ("", "plain", "a b", "it's", "$HOME", "a/b.c-d_e:f=g@h%i+j,k", "caf\u00e9", "~", "'"):
        print(quote(text), split(quote(text)) == [text])
    print(join(["ls", "-l", "my file", "", "it's"]))
    print(join([]), shlex.join(("a", "b c")))
    words = ["x y", "z'"]
    print(split(join(words)) == words)


def lexers() -> None:
    lex = shlex.shlex("name = 'a value' # note\nnext(1) x.y\n", "conf")
    print(lex.infile, lex.posix, repr(lex.punctuation_chars), lex.whitespace_split)  # type: ignore
    print(repr(lex.whitespace), repr(lex.commenters), repr(lex.quotes), repr(lex.escape), repr(lex.escapedquotes))
    print(repr(lex.wordchars))
    show_tokens(lex)
    print(lex.error_leader(), lex.error_leader("other", 7), shlex.shlex("").error_leader())
    posix = shlex.shlex("a 'b c'd # note\n\\e \"\" f", posix=True)
    show_tokens(posix)
    custom = shlex.shlex("a.b,c;note\n[d e[ f", posix=True)
    custom.wordchars += "."
    custom.whitespace += ","
    custom.commenters = ";"
    custom.quotes = "["
    show_tokens(custom)


def punctuation() -> None:
    line = "a && b||c; d >'e f'; (g*.txt ~/h) x=1"
    print(all_tokens(line, False, False))
    print(all_tokens(line, True, False))
    print(all_tokens(line, False, True))
    print(all_tokens(line, True, True))
    print(all_tokens(line, True, "|;"))
    lex = shlex.shlex("a&&b;c", punctuation_chars=True)
    print(lex.punctuation_chars, repr(lex.wordchars))
    lex.whitespace_split = True
    print(list(lex))


def sources() -> None:
    lex = shlex.shlex("a b\nc", "outer")
    print(lex.get_token())
    lex.push_token("pushed")
    lex.push_token("last")
    print(lex.get_token(), lex.get_token())
    lex.push_source("x\ny", "inner")
    print(lex.get_token(), lex.infile, lex.lineno)
    print(lex.get_token(), lex.infile, lex.lineno)
    print(lex.get_token(), lex.infile, lex.lineno)
    print(lex.get_token(), lex.infile, lex.lineno)
    print(repr(lex.get_token()), repr(lex.get_token()))
    lex.push_source("never read")
    print(lex.infile, lex.lineno)
    lex.pop_source()
    print(lex.infile, lex.lineno, repr(lex.token))
    try:
        lex.pop_source()
    except IndexError as e:
        print("IndexError", e)
    broken = shlex.shlex("ok 'open")
    print(broken.read_token())
    try:
        broken.get_token()
    except ValueError as e:
        print("ValueError", e, repr(broken.state), repr(broken.token))  # type: ignore


def main() -> None:
    splits()
    quotes()
    lexers()
    punctuation()
    sources()


if __name__ == "__main__":
    main()
