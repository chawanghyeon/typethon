from email.mime.base import MIMEBase


def main() -> None:
    part = MIMEBase("application", "pdf", name="\u00e9.pdf", version="1", x="2")
    print(part["Content-Type"])
    part.del_param("nothing")
    print(part["Content-Type"])
    part.del_param("version")
    print(part["Content-Type"])
    print(part.get_filename())
    other = MIMEBase("application", "pdf", name=("us-ascii", "en", "a b.pdf"), x="2", y="3")
    other.del_param("y")
    print(other["Content-Type"])
    other.set_param("x", "4")
    print(other["Content-Type"])


if __name__ == "__main__":
    main()
