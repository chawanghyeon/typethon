import urllib.error
import urllib.request

from wire import address, arrived, listener


def shown(given: str) -> None:
    try:
        r = urllib.request.Request(given)
        print(repr(given), repr(r.full_url), repr(r.host), repr(r.selector), r.type, r.fragment)
    except ValueError as e:
        print(repr(given), e)


def changed() -> None:
    r = urllib.request.Request("http://h/p#a")
    r.full_url = " http://other/q?x#b "
    print(r.full_url, r.get_full_url(), r.host, r.selector, r.fragment)
    try:
        r.full_url = "nowhere"
    except ValueError as e:
        print(e)


def sent() -> None:
    server = listener()
    for tail in ("", "#top", "#a\tb", "#a\x01b", "\n"):
        try:
            urllib.request.urlopen(address(server) + "/hello" + tail, timeout=0.3).close()
        except urllib.error.URLError as e:
            print("URLError", e.reason)
        except TimeoutError as e:
            print("TimeoutError", e)
        print(repr(tail), arrived(server, "GET"))
    server.close()


def urls() -> None:
    for given in ("http://h/p\n", " http://h/p ", "<URL:http://h/p>", "< http://h/p >", "\thttp://h/p", "<http://h/p"):
        shown(given)
    for given in ("http://h/p#", "http://h/p#a#b", "http://h#x", "#x", "URL: http://h/", "h/p", ""):
        shown(given)
    changed()
    sent()
