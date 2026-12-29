import http.client


class Local(http.client.HTTPConnection):
    default_port = 8080


def main() -> None:
    for host in ("app.test", "app.test:", "app.test:81"):
        conn = Local(host)
        print(conn.host, conn.port, conn.default_port)
    plain = http.client.HTTPConnection("app.test")
    print(plain.port, plain.default_port)


if __name__ == "__main__":
    main()
