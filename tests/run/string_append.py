from dataclasses import dataclass


@dataclass
class Doc:
    text: str
    title: str


def main() -> None:
    out = ""
    word = "ab"
    for i in range(20):
        out += word
        if i % 7 == 0:
            out += str(i)
    print(out, word)
    s = "xy"
    s += s
    s += s + "!"
    print(s)
    doc = Doc("body", "T")
    doc.text += doc.title
    doc.text += doc.text
    doc.title += "itle"
    print(doc.text, doc.title)
    names = {"a": "1"}
    names["a"] += "2"
    parts = ["p", "q"]
    parts[1] += "é"
    print(names, parts)


if __name__ == "__main__":
    main()
