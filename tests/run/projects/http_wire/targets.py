import urllib.request

import httpx
import requests
from wire import address, arrived, listener

TARGETS = ("/a|b^c{d}`e?f={g|h}^`i", "/100%?q=%zz%41", "/[a]\\b?c\\d[e]")


def targets() -> None:
    for target in TARGETS:
        for library in ("httpx", "requests", "urllib"):
            server = listener()
            try:
                if library == "httpx":
                    httpx.get(address(server) + target, timeout=0.3)
                elif library == "requests":
                    requests.get(address(server) + target, timeout=0.3)
                else:
                    urllib.request.urlopen(address(server) + target, timeout=0.3).close()
            except (httpx.ReadTimeout, requests.exceptions.ReadTimeout, TimeoutError) as e:
                print(library, type(e).__name__, arrived(server, "GET"))
            server.close()
