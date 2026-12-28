import xml.etree.ElementTree as ET

TEXT = "<r xmlns:n='urn:n'><item id='1'><name>x</name></item><item id='2'><n:name>x</n:name></item><item id='3'/></r>"


def main() -> None:
    root = ET.fromstring(TEXT)
    for path in [
        "item/{}name",
        "item[name]",
        "item[{}name]",
        "item[{*}name]",
        "item[{urn:n}name]",
        "item[{}name='x']",
        "item[{}='x']",
        "item[{}!='y']",
        "item[{}name!='x']",
        "item[{}name!='y']",
        "item[.='x']",
        ".//item[{}*]",
    ]:
        print(path, [e.get("id") for e in root.findall(path)])


if __name__ == "__main__":
    main()
