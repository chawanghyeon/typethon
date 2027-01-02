import string
from string import Template, ascii_lowercase


def failed(text: str) -> None:
    try:
        print(Template(text).substitute(a="1"))
    except KeyError as error:
        print("no", error)
    except ValueError as error:
        print(error)


def main() -> None:
    print(ascii_lowercase, string.digits, string.hexdigits, string.octdigits)
    print(repr(string.punctuation), repr(string.whitespace), len(string.printable), string.ascii_letters[-3:])
    print(string.capwords("hello  big world"), string.capwords("a-b-c", "-"))
    print(sum(1 for letter in "a1b2" if letter in string.digits))
    text = Template("$who owes ${what}s $$5, $who")
    print(text.substitute(who="Kim", what="apple"))
    print(text.substitute({"who": "Lee", "what": "pear"}), text.safe_substitute(who="Kim"))
    print(Template("$n of $m").substitute({"n": 3, "m": 4}), Template("$n").substitute(n=1.5))
    for one in ("$a $b", "x\n  $", "$a ${a", "${a}b$a_", "$1"):
        failed(one)
    print(Template("$ $a").safe_substitute(a="z"), text.template)


if __name__ == "__main__":
    main()
