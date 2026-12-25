import smtplib
import ssl


class Client(smtplib.SMTP):
    pass


def main() -> None:
    print(smtplib.LMTP("localhost"), Client("localhost"))
    context = ssl.create_default_context(cafile="a.pem")
    print(context.check_hostname, ssl.SSLContext(), ssl._create_unverified_context())
    print(ssl.PROTOCOL_TLS_CLIENT, ssl.wrap_socket)


if __name__ == "__main__":
    main()
