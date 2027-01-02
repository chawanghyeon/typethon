import textwrap
from textwrap import dedent

TEXT = "The quick brown fox jumps over the lazy dog, and a well-known extraordinarily long word runs off.  Twice."


def main() -> None:
    for line in textwrap.wrap(TEXT, 24):
        print(repr(line))
    print(textwrap.fill(TEXT, width=30, initial_indent="* ", subsequent_indent="  "))
    print(textwrap.shorten(TEXT, 40), textwrap.shorten("a b c d", width=5, placeholder="..."))
    print(textwrap.wrap(TEXT, 12, break_long_words=False, break_on_hyphens=False))
    print(textwrap.wrap(TEXT, 30, max_lines=2), textwrap.wrap(""))
    print(textwrap.indent("one\n\ntwo\n", "> "), textwrap.indent("one\n\ntwo", "> ", lambda line: True))
    print(dedent("""
        first
          second

        third
    """))
    wrapper = textwrap.TextWrapper(width=20, expand_tabs=True)
    wrapper.width = 16
    wrapper.initial_indent = "- "
    print(wrapper.wrap("one\ttwo three four five"), wrapper.width)
    print(wrapper.fill("one two three four five"))
    try:
        textwrap.wrap("a", 0)
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
