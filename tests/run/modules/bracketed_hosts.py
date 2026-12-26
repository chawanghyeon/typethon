from urllib.parse import urlsplit

HOSTS = (
    *("[::1]", "[::1]:80", "me@[fe80::1%eth0]:8", "[v1.a]", "[v1]", "[vZ.a]", "[v.a]", "[va.]", "[1.2.3.4]", "[zz]"),
    *("[::1", "a]", "[::1]]", "[[::1]", "[]", "a[::1]", "[::1]a", "a]b[c", "[::ffff:1.2.3.4]", "[1::2::3]", "[::1/8]"),
    *("[<!--::1]:80", "[::1%]", "[v1.a:b]", "[12345::]", "u:p@h:1"),
)


def main() -> None:
    for host in HOSTS:
        try:
            split = urlsplit("http://" + host + "/x")
            print(host, split.hostname, split.path)
        except ValueError as e:
            print(host, e)


if __name__ == "__main__":
    main()
