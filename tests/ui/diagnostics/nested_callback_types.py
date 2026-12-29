import re


def spell(match):
    return "<" + match.group(1) + ">"


def fill(template, match):
    return template.replace("\\1", match.group(1) or "")


def apply_rule(text, line, rule, log):
    pattern, replacement, why = rule

    def swap(match):
        new = spell(match) if replacement == "{spell}" else fill(replacement, match)
        if new != match.group(0):
            log.append((line, match.start(), match.group(0), new, why))
        return new

    return re.sub(pattern, swap, text)


def main():
    log = []
    rules = [(r"(\d+)", "{spell}", "n"), (r"(\w)x", r"\1y", "x")]
    text = "12 ax b"
    for rule in rules:
        text = apply_rule(text, 1, rule, log)
    print(text)
    for line, at, old, new, why in log:
        print(line, at, old, new, why)


if __name__ == "__main__":
    main()
