import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main() -> None:
    opener = urllib.request.build_opener(NoRedirect)
    try:
        print(opener.open("gopher://a/b").status)
    except OSError as error:
        print(error)


if __name__ == "__main__":
    main()
