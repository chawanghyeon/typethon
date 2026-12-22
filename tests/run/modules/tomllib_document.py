import tomllib

DOCUMENT = """# a comment
title = "TOML Example"
int_dec = 1_000
hex = 0xDEAD_beef
oct = 0o755
bin = 0b1101
neg = -17
plus = +99
zero = 0
pi = 3.14
exp = 5e+22
spaced = 1_0.5e1_0
yes = true
no = false
basic = "tab\\there \\u00e9 \\U0001F600 \\"q\\" \\\\ end"
literal = 'C:\\path\\to'
multi = \"\"\"
Roses are red
Violets are \\
    blue\"\"\"
multilit = '''
raw \\n text'''
empty = ""
"" = 1

[owner]
name = "Tom"
tags = ["a", "b", ]
mixed = [1, 2.5, "x", [true], {k = 1}]

[database]
ports = [ 8000, 8001,
  8002 ]  # trailing comment
inline = { a = 1, b.c = 2, d = [1, 2] }

[servers.alpha]
ip = "10.0.0.1"

[servers.beta]
ip = "10.0.0.2"

[[products]]
name = "Hammer"
sku = 738594937

[[products]]

[[products]]
name = "Nail"
color = "gray"

[[fruit]]
name = "apple"

[fruit.physical]
color = "red"

[[fruit.varieties]]
name = "red delicious"

[[fruit]]
name = "banana"

[a.b.c]
d = 1

[a]
e.f.g = 2
"quoted key" = 3
'lit key' = 4
"""


def main() -> None:
    data = tomllib.loads(DOCUMENT)
    print(len(data))
    print(
        data["title"], data["int_dec"], data["hex"], data["oct"], data["bin"], data["neg"], data["plus"], data["zero"]
    )
    print(data["pi"], data["exp"], data["spaced"], data["yes"], data["no"])
    print(repr(data["basic"]), repr(data["literal"]), repr(data["multi"]), repr(data["multilit"]), repr(data["empty"]))
    print(data["owner"])
    print(data["database"])
    print(data["servers"])
    print(data["products"])
    print(data["fruit"])
    print(data["a"])
    print(data["owner"]["mixed"][4]["k"], len(data["products"]), data["products"][1])
    print(tomllib.loads(""), tomllib.loads("# only a comment\n"), tomllib.loads("a=1\r\nb=2\r\n"))


if __name__ == "__main__":
    main()
