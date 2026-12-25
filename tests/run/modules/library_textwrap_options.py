import textwrap

TEXT = "The quick\tbrown fox jumped over the lazy-dog.  It was an extraordinarilylongword day.\nNext   line here."


def main() -> None:
    wrapper = textwrap.TextWrapper(width=20, initial_indent="* ", subsequent_indent="  ")
    for line in wrapper.wrap(TEXT):
        print(repr(line))
    wrapper.width = 30
    print(wrapper.fill(TEXT))
    print(textwrap.wrap(TEXT, 20, max_lines=3))
    print(textwrap.wrap(TEXT, 20, max_lines=2, placeholder="..."))
    print(textwrap.wrap(TEXT, 14, break_on_hyphens=False, break_long_words=False))
    print(textwrap.wrap(TEXT, 40, expand_tabs=False, replace_whitespace=False, drop_whitespace=False))
    print(textwrap.wrap("One ends.  Two begins. three", 40, fix_sentence_endings=True))
    print(textwrap.wrap("a\tb", 40, tabsize=4), textwrap.wrap("", 10), textwrap.fill("a b c", 1))
    print(textwrap.shorten("Hello   wide world!", width=12), textwrap.shorten("Hello world", 8, placeholder=".."))
    print(textwrap.indent("a\n\nb\n", "> ", lambda line: True))
    print(textwrap.indent("a\n\nb\n", "> "))
    try:
        textwrap.wrap(TEXT, 0)
    except ValueError as e:
        print(e)
    try:
        textwrap.wrap(TEXT, 3, max_lines=1, placeholder="too long")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
