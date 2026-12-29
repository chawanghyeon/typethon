import sys


def report(source, text):
    return "%s: %d" % (source, len(text.splitlines()))


def run(texts, stdin_text=None):
    inputs = []
    if not texts:
        if stdin_text is None:
            stdin_text = sys.stdin.read()
        inputs.append(("<stdin>", stdin_text))
    for name, text in texts.items():
        inputs.append((name, text))
    for source, text in inputs:
        print(report(source, text))


if __name__ == "__main__":
    run({"a": "1\n2\n", "b": ""})
