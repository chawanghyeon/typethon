import re

REQUEST = re.compile(r"(GET|POST|PUT) /(\w+)/(\d+) (\d{3}) (\d+)")


def make_log(n: int, seed: int) -> str:
    methods = ["GET", "POST", "PUT", "HEAD", "GET"]
    pages = ["items", "orders", "carts"]
    statuses = [200, 201, 302, 404, 500, 200, 200]
    lines: list[str] = []
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        method = methods[seed % len(methods)]
        page = pages[seed // 5 % len(pages)]
        status = statuses[seed // 15 % len(statuses)]
        lines.append(f"{i % 24:02d}:{seed % 60:02d} user{seed % 997} {method} /{page}/{i} {status} {seed % 5003}")
    return "\n".join(lines)


def count_users(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for user in re.findall(r"user\d+", text):
        counts[user] = counts.get(user, 0) + 1
    return counts


def sent_by_page(text: str) -> dict[str, int]:
    sent: dict[str, int] = {}
    for m in REQUEST.finditer(text):
        if m.group(4) == "200":
            page = m.group(1) + " " + m.group(2)
            sent[page] = sent.get(page, 0) + int(m.group(5))
    return sent


def main() -> None:
    n_lines = 8000
    text = make_log(n_lines, 42)
    counts = count_users(text)
    print(len(text), len(counts), max(counts.values()))
    sent = sent_by_page(text)
    for page in sorted(sent):
        print(page, sent[page])


if __name__ == "__main__":
    main()
