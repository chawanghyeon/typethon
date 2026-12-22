from string import Template


def main() -> None:
    greeting = Template("$who likes ${what}s and $$5, $who!")
    print(greeting.substitute(who="tim", what="kung pao"))
    print(greeting.substitute({"who": "ann", "what": "tea"}))
    print(greeting.substitute({"who": "ann", "what": "tea"}, who="bob"))
    print(greeting.safe_substitute(who="tim"))
    print(Template("no placeholders").substitute(), Template("").safe_substitute(a="b"))
    print(Template("$a_1-$b.$c9 ${d_}x $é").safe_substitute(a_1="1", b="2", c9="3", d_="4"))
    values = {"x": "1"}
    for text in ("$x $y", "a\n$", "ab\r\ncd $ e", "${x", "${}", "$1"):
        try:
            print(Template(text).substitute(values))
        except KeyError as e:
            print("missing", e)
        except ValueError as e:
            print(e)
        print(Template(text).safe_substitute(values))


if __name__ == "__main__":
    main()
