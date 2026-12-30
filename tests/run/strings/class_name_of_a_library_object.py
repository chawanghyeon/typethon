import collections
import datetime
import decimal
import email.message
import email.mime.application
import email.mime.base
import email.mime.multipart
import email.mime.text
import io
import ipaddress
import logging
import random
import re
import sys
import time
import uuid
import zoneinfo
from fractions import Fraction
from pathlib import Path, PurePath


def kind(p: Path | int) -> str:
    return type(p).__name__


def messages() -> None:
    print(type(email.message.EmailMessage()).__name__, type(email.message.Message()).__name__)
    print(type(email.mime.multipart.MIMEMultipart()).__name__, type(email.mime.text.MIMEText("a")).__name__)
    print(type(email.mime.application.MIMEApplication(b"a")).__name__)
    parts = [email.mime.base.MIMEBase("a", "b"), email.message.EmailMessage()]
    print([type(p).__name__ for p in parts])


def loggers() -> None:
    log = logging.getLogger("class-name")
    log.addHandler(logging.StreamHandler(sys.stdout))
    log.addHandler(logging.NullHandler())
    print([type(h).__name__ for h in log.handlers], [h.__class__.__name__ for h in log.handlers])
    print(type(log).__name__, type(logging.getLogger()).__name__)


def paths() -> None:
    odd: Path | None = Path("x")
    print(kind(Path("a")), kind(3), type(PurePath("a")).__name__, type(odd).__name__)


def main() -> None:
    messages()
    loggers()
    paths()
    print(type(io.StringIO()).__name__, type(io.BytesIO()).__name__, type(random.Random(1)).__name__)
    print(type(ipaddress.ip_address("1.2.3.4")).__name__, type(ipaddress.ip_network("::/8")).__name__)
    print(type(re.compile("a")).__name__, type(re.match("a", "a")).__name__, type(time.gmtime(0)).__name__)
    print(type(uuid.uuid4()).__name__, type(Fraction(1, 2)).__name__, type(zoneinfo.ZoneInfo("UTC")).__name__)
    print(type(datetime.UTC).__name__, type(datetime.timedelta(1)).__name__, type(decimal.Decimal(1)).__name__)
    print(type(collections.Counter("ab")).__name__, type(collections.deque([1])).__name__)
    table: collections.defaultdict[str, int] = collections.defaultdict(int)
    print(type(collections.OrderedDict([(1, 2)])).__name__, type(table).__name__)


if __name__ == "__main__":
    main()
