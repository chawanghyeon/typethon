import urllib.robotparser
from urllib import parse, robotparser
from urllib.robotparser import RobotFileParser

RULES = """# rules of a shop
User-agent: Googlebot/2.1
User-agent: news
Disallow: /private/
Allow: /private/open.html   # one page
Crawl-delay: 5
Request-rate: 3/20

User-agent: BadBot
Disallow: /

User-agent: *
Disallow: /cgi-bin/
Disallow: /*.pdf$
Disallow: /a%2fb/c%20d
Disallow: /find?q=
Allow:
Crawl-delay: soon
Request-rate: 1/x
Sitemap: https://shop.test/sitemap.xml
sitemap: https://shop.test/news%20map.xml

User-agent: news
Disallow: /archive
Crawl-delay: 7

Disallow: /after-a-blank-line
no colon here
: nothing before the colon
"""
PATHS = (
    "https://shop.test",
    "https://shop.test/",
    "/robots.txt",
    "https://shop.test/private/a.html",
    "https://shop.test/private/open.html",
    "/cgi-bin/run?x=1",
    "/papers/one.pdf",
    "/papers/one.pdf?page=2",
    "/a/b/c%20d/e",
    "/a%2Fb/c d",
    "/find?q=shoes#top",
    "/find?",
    "/archive/2024;v=1",
    "/after-a-blank-line",
    "//double/slash",
    "/caf\u00e9",
)
AGENTS = ("Googlebot", "googlebot-image/1.0", "BadBot/3", "News", "other", "*")


def answers(rules: RobotFileParser) -> None:
    for agent in AGENTS:
        print(agent, "".join(["y" if rules.can_fetch(agent, path) else "n" for path in PATHS]))
        rate = rules.request_rate(agent)
        print(rules.crawl_delay(agent), rate)
        if rate is not None:
            print(rate.requests, rate.seconds)


def parsed(text: str) -> RobotFileParser:
    rules = RobotFileParser()
    rules.parse(text.splitlines())
    return rules


def alone(text: str, *paths: str) -> None:
    rules = parsed(text)
    print([rules.can_fetch("bot", path) for path in paths], repr(str(rules)))


def small() -> None:
    alone("", "/")
    alone("Disallow: /", "/")
    alone("User-agent: bot", "/")
    alone("User-agent: bot\n\nDisallow: /", "/")
    alone("User-agent: *\nDisallow:", "/", "/x")
    alone("User-agent: *\nDisallow: /\nAllow: /x", "/", "/x", "/xy")
    alone("User-agent: *\nAllow: /x\nDisallow: /", "/", "/x", "/xy")
    alone("User-agent: *\nDisallow: /a\nUser-agent: *\nDisallow: /b", "/a", "/b", "/c")
    alone("User-agent: bot\nUser-agent: *\nDisallow: /a", "/a", "/b")
    alone("User-agent: *\nDisallow: /a*b**c", "/abc", "/a/b/c/d", "/acb", "/ab")
    alone("User-agent: *\nDisallow: /a*b$", "/ab", "/a/b/b", "/abc")
    alone("User-agent: *\nDisallow: /a$b\nDisallow: /b$$*", "/a$b", "/a", "/b", "/bc")
    alone("User-agent: *\nDisallow: /caf%C3%A9\nDisallow: /na\u00efve", "/caf\u00e9", "/na%c3%afve", "/cafe")
    alone("User-agent: *\nDisallow: /a?\nDisallow: /b?x=%26&y", "/a", "/a?", "/a?b", "/b?x=%26&y", "/b?x=&&y")


def state() -> None:
    rules = robotparser.RobotFileParser("https://shop.test:81/robots.txt;a?b")
    print(rules.url, rules.host, rules.path, rules.mtime() == 0)  # type: ignore
    print(rules.can_fetch("bot", "/"), rules.crawl_delay("bot"), rules.request_rate("bot"), rules.site_maps())
    rules.modified()
    print(float(rules.mtime()) > 1_600_000_000, rules.can_fetch("bot", "/"), rules.crawl_delay("bot"))
    rules.disallow_all = True  # type: ignore
    print(rules.can_fetch("bot", "/"))
    rules.disallow_all = False  # type: ignore
    rules.allow_all = True  # type: ignore
    rules.set_url(parse.urljoin(rules.url, "/other/robots.txt"))  # type: ignore
    print(rules.can_fetch("bot", "/"), rules.url, rules.path)  # type: ignore


def main() -> None:
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(RULES.splitlines())
    print(rules)
    maps = rules.site_maps()
    if maps is not None:
        print(maps)
    answers(rules)
    small()
    state()


if __name__ == "__main__":
    main()
