import ssl
import urllib.error


def told(e: urllib.error.URLError) -> str:
    reason = e.reason
    if isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in reason:
        return "no certificate"
    return reason


def refused(e: urllib.error.URLError) -> bool:
    return isinstance(e.reason, OSError)


def main() -> None:
    e = urllib.error.URLError("x")
    print(told(e), refused(e))


if __name__ == "__main__":
    main()
