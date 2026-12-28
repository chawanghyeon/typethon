import ssl


def main() -> None:
    context = ssl.create_default_context()
    for mode in (ssl.CERT_OPTIONAL, 3, -1, 2**40, ssl.CERT_NONE):
        try:
            context.verify_mode = mode  # type: ignore
            print("taken")
        except (ValueError, OverflowError) as e:
            print("no", str(e) if abs(mode) < 5 else "")
    print(context.verify_mode == ssl.CERT_OPTIONAL, context.check_hostname)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    print(context.verify_mode == ssl.CERT_NONE)


if __name__ == "__main__":
    main()
