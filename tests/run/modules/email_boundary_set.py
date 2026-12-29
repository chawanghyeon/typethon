from email.mime.multipart import MIMEMultipart


def main() -> None:
    msg = MIMEMultipart("mixed", boundary="first", charset="utf-8")
    msg.set_boundary("second")
    print(msg["Content-Type"])
    msg.replace_header("Content-Type", 'multipart/mixed; flag; boundary="x"; y=z')
    msg.set_boundary("third")
    print(msg["Content-Type"])
    msg.replace_header("Content-Type", "multipart/mixed; flag")
    msg.set_boundary("fourth")
    print(msg["Content-Type"], msg.get_boundary())
    coded = MIMEMultipart("mixed", boundary="B", title=("us-ascii", "en", "abc"))
    coded.set_boundary("C")
    print(coded["Content-Type"], coded.get_boundary())


if __name__ == "__main__":
    main()
