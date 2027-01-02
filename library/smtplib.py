from hmac import digest
import sys
from typing import Self

from _mail_bodies import one_ended
from _mail_addresses import getaddresses, parseaddr
from _mail_coding import base64_word
from _mail_folding import unpacked_word
from _mail_message import Message, sent_bytes
from _sockets import default_limit, limit_told
from socket import connected, gaierror, getfqdn, gethostbyname, gethostname, socket
from ssl import SSLContext, _create_unverified_context
from typethon import inout, own

__all__ = [
    "SMTP",
    "SMTPAuthenticationError",
    "SMTPConnectError",
    "SMTPDataError",
    "SMTPException",
    "SMTPHeloError",
    "SMTPNotSupportedError",
    "SMTPRecipientsRefused",
    "SMTPResponseException",
    "SMTPSenderRefused",
    "SMTPServerDisconnected",
    "SMTP_PORT",
    "SMTP_SSL",
    "SMTP_SSL_PORT",
    "quoteaddr",
    "quotedata",
]

__lacks__ = {
    "LMTP": "use `smtplib.SMTP`",
}

SMTP_PORT = 25
SMTP_SSL_PORT = 465
LONGEST_LINE = 8192
MOST_CHALLENGES = 5
MECHANISMS = ("CRAM-MD5", "PLAIN", "LOGIN")


class SMTPException(OSError):
    pass


class SMTPNotSupportedError(SMTPException):
    pass


class SMTPServerDisconnected(SMTPException):
    pass


class SMTPResponseException(SMTPException):
    smtp_code: int
    smtp_error: bytes

    def __init__(self, code: int, msg: bytes) -> None:
        super().__init__()
        self._BaseException__quoted = f"({code}, {msg!r})"
        self.smtp_code = code
        self.smtp_error = msg

    def __str__(self) -> str:
        return f"({self.smtp_code}, {self.smtp_error!r})"


class SMTPSenderRefused(SMTPResponseException):
    sender: str

    def __init__(self, code: int, msg: bytes, sender: str) -> None:
        super().__init__(code, msg)
        self._BaseException__quoted = f"({code}, {msg!r}, {sender!r})"
        self.sender = sender

    def __str__(self) -> str:
        return f"({self.smtp_code}, {self.smtp_error!r}, {self.sender!r})"


class SMTPRecipientsRefused(SMTPException):
    recipients: dict[str, tuple[int, bytes]]

    def __init__(self, recipients: own[dict[str, tuple[int, bytes]]]) -> None:
        super().__init__(str(recipients))
        self._BaseException__quoted = f"({recipients!r},)"
        self.recipients = recipients


class SMTPDataError(SMTPResponseException):
    pass


class SMTPConnectError(SMTPResponseException):
    pass


class SMTPHeloError(SMTPResponseException):
    pass


class SMTPAuthenticationError(SMTPResponseException):
    pass


def quoteaddr(addrstring: str) -> str:
    name, address = parseaddr(addrstring)
    if name == "" and address == "":
        return addrstring if addrstring.strip().startswith("<") else f"<{addrstring}>"
    return f"<{address}>"


def address_only(text: str) -> str:
    name, address = parseaddr(text)
    return text if name == "" and address == "" else address


def network_lines(text: str) -> str:
    return one_ended(text).replace("\n", "\r\n")


def quotedata(data: str) -> str:
    text = network_lines(data).replace("\n.", "\n..")
    return "." + text if text.startswith(".") else text


def mail_data(data: bytes) -> bytes:
    text = data.replace(b"\n.", b"\n..")
    if text.startswith(b"."):
        text = b"." + text
    return text + (b".\r\n" if text.endswith(b"\r\n") else b"\r\n.\r\n")


def reply_code(text: bytes) -> int:
    try:
        return int(text.decode("latin-1"))
    except ValueError:
        return -1


def port_number(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise OSError("nonnumeric port") from None


def option_words(options: list[str] | None) -> str:
    if options is None or len(options) == 0:
        return ""
    return " " + " ".join(options)


def feature_name(line: str) -> str:
    end = 0
    while end < len(line) and line[end].isascii() and (line[end].isalnum() or (end > 0 and line[end] == "-")):
        end += 1
    return line[:end]


def own_name() -> str:
    name = getfqdn()
    if "." in name:
        return name
    address = "127.0.0.1"
    try:
        address = gethostbyname(gethostname())
    except gaierror:
        pass
    return f"[{address}]"


def resent_prefix(msg: Message) -> str:
    dates = msg.get_all("Resent-Date")
    if dates is None:
        return ""
    if len(dates) > 1:
        raise ValueError("message has more than one 'Resent-' header block")
    return "Resent-"


def message_sender(msg: Message, prefix: str) -> str:
    sender = msg.get(prefix + "Sender")
    given = msg.get(prefix + "From") if sender is None else sender
    return getaddresses(["None" if given is None else given])[0][1]


def message_receivers(msg: Message, prefix: str) -> list[str]:
    fields: list[str] = []
    for name in ("To", "Bcc", "Cc"):
        value = msg.get(prefix + name)
        if value is not None:
            fields.append(value)
    return [address for _, address in getaddresses(fields)]


def login_answer(mechanism: str, user: str, password: str, challenge: str, count: int) -> str:
    if mechanism == "CRAM-MD5":
        code = digest(password.encode("ascii"), unpacked_word(challenge), "md5")
        answer = f"{user} {code.hex()}"
    elif mechanism == "PLAIN":
        answer = f"\0{user}\0{password}"
    else:
        answer = user if count < 2 else password
    return base64_word(answer.encode("ascii"))


class SMTP:
    default_port: int
    timeout: float | None
    debuglevel: int
    does_esmtp: bool
    command_encoding: str
    helo_resp: bytes | None
    ehlo_resp: bytes | None
    esmtp_features: dict[str, str]
    local_hostname: str
    sock: socket | None

    def __init__(
        self, host: str = "", port: int = 0, local_hostname: str | None = None, *, _limit: float | None = None
    ) -> None:
        self._host: str = host
        self._context: SSLContext | None = None
        self._file: BinaryIO | None = None
        self.default_port = SMTP_PORT
        self.timeout = _limit
        self.debuglevel = 0
        self.does_esmtp = False
        self.command_encoding = "ascii"
        self.helo_resp = None
        self.ehlo_resp = None
        self.esmtp_features = {}
        self.local_hostname = ""
        self.sock = None
        self._greet(host, port, local_hostname)

    @inner
    def _greet(self: inout[Self], host: str, port: int, name: str | None) -> None:
        if host:
            code, msg = self.connect(host, port)
            if code != 220:
                self.close()
                raise SMTPConnectError(code, msg)
        self.local_hostname = own_name() if name is None else name

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], kind: type[BaseException] | None, error: BaseException | None, trace: object) -> None:
        try:
            code, message = self.docmd("QUIT")
            if code != 221:
                raise SMTPResponseException(code, message)
        except SMTPServerDisconnected:
            pass
        finally:
            self.close()

    def set_debuglevel(self: inout[Self], debuglevel: int) -> None:
        if debuglevel > 1:
            raise NotImplementedError("typethon prints no time before each line; write `set_debuglevel(1)`")
        self.debuglevel = debuglevel

    @inner
    def _tell(self, label: str, text: str) -> None:
        if self.debuglevel > 0:
            print(label, text, file=sys.stderr)

    def connect(self: inout[Self], host: str = "localhost", port: int = 0) -> tuple[int, bytes]:
        name = host
        wanted = port
        at = host.rfind(":")
        if port == 0 and at >= 0 and host.find(":") == at:
            name = host[:at]
            wanted = port_number(host[at + 1 :])
        if wanted == 0:
            wanted = self.default_port
        self._reach(name, wanted)
        code, msg = self.getreply()
        self._tell("connect:", repr(msg))
        return (code, msg)

    @inner
    def _reach(self: inout[Self], host: str, port: int) -> None:
        if self.timeout == 0.0:
            raise ValueError("Non-blocking socket (timeout=0) is not supported")
        self._tell("connect: to", f"{(host, port)!r} None")
        self.close()
        self._host = host
        self.sock = connected((host, port), self.timeout, None)
        context = self._context
        if context is not None:
            self._secure(context)

    @inner
    def _secure(self: inout[Self], context: SSLContext) -> None:
        self._file = None
        sock, self.sock = self.sock, None
        if sock is not None:
            self.sock = context.wrap_socket(sock, server_hostname=self._host)

    def send(self: inout[Self], s: str | bytes) -> None:
        if self.debuglevel > 0:
            self._tell("send:", repr(s))
        sock = self.sock
        if sock is None:
            raise SMTPServerDisconnected("please run connect() first")
        data = s.encode(self.command_encoding) if isinstance(s, str) else s
        try:
            sock.sendall(data)
        except OSError:
            self.close()
            raise SMTPServerDisconnected("Server not connected") from None

    def putcmd(self: inout[Self], cmd: str, args: str = "") -> None:
        text = cmd if args == "" else f"{cmd} {args}"
        if "\r" in text or "\n" in text:
            shown = text.replace("\n", "\\n").replace("\r", "\\r")
            raise ValueError(f"command and arguments contain prohibited newline characters: {shown}")
        self.send(text + "\r\n")

    @inner
    def _next_line(self: inout[Self]) -> bytes:
        sock = self.sock
        if self._file is None and sock is not None:
            self._file = sock.makefile("rb")
        file = self._file
        return b"" if file is None else file.readline(LONGEST_LINE + 1)

    @inner
    def _reply_line(self: inout[Self]) -> bytes:
        try:
            line = self._next_line()
        except OSError as e:
            reason = str(e)
            self.close()
            raise SMTPServerDisconnected("Connection unexpectedly closed: " + reason) from None
        if len(line) == 0:
            self.close()
            raise SMTPServerDisconnected("Connection unexpectedly closed")
        self._tell("reply:", repr(line))
        if len(line) > LONGEST_LINE:
            self.close()
            raise SMTPResponseException(500, b"Line too long.")
        return line

    def getreply(self: inout[Self]) -> tuple[int, bytes]:
        if self.sock is None:
            raise SMTPServerDisconnected("please run connect() first")
        lines: list[bytes] = []
        code = -1
        more = True
        while more:
            line = self._reply_line()
            lines.append(line[4:].strip(b" \t\r\n"))
            code = reply_code(line[:3])
            more = code != -1 and line[3:4] == b"-"
        text = b"\n".join(lines)
        self._tell("reply:", f"retcode ({code}); Msg: {text!r}")
        return (code, text)

    def docmd(self: inout[Self], cmd: str, args: str = "") -> tuple[int, bytes]:
        self.putcmd(cmd, args)
        return self.getreply()

    def helo(self: inout[Self], name: str = "") -> tuple[int, bytes]:
        shown = self.local_hostname if name == "" else name
        code, msg = self.docmd("helo", shown)
        self.helo_resp = msg
        return (code, msg)

    def ehlo(self: inout[Self], name: str = "") -> tuple[int, bytes]:
        self.esmtp_features = {}
        shown = self.local_hostname if name == "" else name
        code, msg = self.docmd("ehlo", shown)
        if code == -1 and len(msg) == 0:
            self.close()
            raise SMTPServerDisconnected("Server not connected")
        self.ehlo_resp = msg
        if code == 250:
            self.does_esmtp = True
            for line in msg.decode("latin-1").split("\n")[1:]:
                self._read_feature(line)
        return (code, msg)

    @inner
    def _read_feature(self: inout[Self], line: str) -> None:
        if line[:5].lower() == "auth=":
            self._add_mechanisms(line[5:])
            return
        name = feature_name(line)
        given = line[len(name) :].strip()
        key = name.lower()
        if key == "auth":
            self._add_mechanisms(given)
        elif key != "":
            self.esmtp_features[key] = given

    @inner
    def _add_mechanisms(self: inout[Self], names: str) -> None:
        known = self.esmtp_features.get("auth", "")
        self.esmtp_features["auth"] = f"{known} {names}"

    def has_extn(self, opt: str) -> bool:
        return opt.lower() in self.esmtp_features

    def help(self: inout[Self], args: str = "") -> bytes:
        return self.docmd("help", args)[1]

    def rset(self: inout[Self]) -> tuple[int, bytes]:
        self.command_encoding = "ascii"
        return self.docmd("rset")

    def noop(self: inout[Self]) -> tuple[int, bytes]:
        return self.docmd("noop")

    def mail(self: inout[Self], sender: str, options: list[str] | None = None) -> tuple[int, bytes]:
        words = option_words(options) if self.does_esmtp else ""
        if "smtputf8" in words.lower().split():
            if not self.has_extn("smtputf8"):
                raise SMTPNotSupportedError("SMTPUTF8 not supported by server")
            self.command_encoding = "utf-8"
        return self.docmd("mail", f"from:{quoteaddr(sender)}{words}")

    def rcpt(self: inout[Self], recip: str, options: list[str] | None = None) -> tuple[int, bytes]:
        words = option_words(options) if self.does_esmtp else ""
        return self.docmd("rcpt", f"to:{quoteaddr(recip)}{words}")

    def data(self: inout[Self], msg: str | bytes) -> tuple[int, bytes]:
        code, answer = self.docmd("data")
        self._tell("data:", repr((code, answer)))
        if code != 354:
            raise SMTPDataError(code, answer)
        given = network_lines(msg).encode("ascii") if isinstance(msg, str) else msg
        self.send(mail_data(given))
        code, answer = self.getreply()
        self._tell("data:", repr((code, answer)))
        return (code, answer)

    def verify(self: inout[Self], address: str) -> tuple[int, bytes]:
        return self.docmd("vrfy", address_only(address))

    def vrfy(self: inout[Self], address: str) -> tuple[int, bytes]:
        return self.docmd("vrfy", address_only(address))

    def expn(self: inout[Self], address: str) -> tuple[int, bytes]:
        return self.docmd("expn", address_only(address))

    def ehlo_or_helo_if_needed(self: inout[Self]) -> None:
        if self.helo_resp is not None or self.ehlo_resp is not None:
            return
        code, _ = self.ehlo()
        if 200 <= code <= 299:
            return
        code, resp = self.helo()
        if not 200 <= code <= 299:
            raise SMTPHeloError(code, resp)

    @inner
    def _prove(self: inout[Self], mechanism: str, user: str, password: str, first: bool) -> tuple[int, bytes]:
        count = 0
        words = mechanism
        if first and mechanism != "CRAM-MD5":
            words = f"{mechanism} {login_answer(mechanism, user, password, '', count)}"
            count = 1
        code, resp = self.docmd("AUTH", words)
        while code == 334:
            count += 1
            answer = login_answer(mechanism, user, password, resp.decode("latin-1"), count)
            code, resp = self.docmd(answer)
            if count > MOST_CHALLENGES:
                raise SMTPException(f"Server AUTH mechanism infinite loop. Last response: {(code, resp)!r}")
        if code != 235 and code != 503:
            raise SMTPAuthenticationError(code, resp)
        return (code, resp)

    def login(self: inout[Self], user: str, password: str, *, initial_response_ok: bool = True) -> tuple[int, bytes]:
        self.ehlo_or_helo_if_needed()
        if not self.has_extn("auth"):
            raise SMTPNotSupportedError("SMTP AUTH extension not supported by server.")
        offered = self.esmtp_features["auth"].split()
        tried = False
        code = 0
        answer = b""
        for mechanism in MECHANISMS:
            if mechanism in offered:
                tried = True
                try:
                    return self._prove(mechanism, user, password, initial_response_ok)
                except SMTPAuthenticationError as e:
                    code = e.smtp_code
                    answer = e.smtp_error
        if not tried:
            raise SMTPException("No suitable authentication method found.")
        raise SMTPAuthenticationError(code, answer)

    def starttls(self: inout[Self], *, context: SSLContext | None = None) -> tuple[int, bytes]:
        self.ehlo_or_helo_if_needed()
        if not self.has_extn("starttls"):
            raise SMTPNotSupportedError("STARTTLS extension not supported by server.")
        code, reply = self.docmd("STARTTLS")
        if code != 220:
            raise SMTPResponseException(code, reply)
        self._secure(_create_unverified_context() if context is None else context)
        self._forget()
        return (code, reply)

    @inner
    def _forget(self: inout[Self]) -> None:
        self.helo_resp = None
        self.ehlo_resp = None
        self.esmtp_features = {}
        self.does_esmtp = False

    @inner
    def _give_up(self: inout[Self], code: int) -> None:
        if code == 421:
            self.close()
            return
        try:
            self.rset()
        except SMTPServerDisconnected:
            pass

    @inner
    def _begin_mail(self: inout[Self], from_addr: str, size: int, mail_options: list[str] | None) -> None:
        options: list[str] = []
        if self.does_esmtp:
            if self.has_extn("size"):
                options.append(f"size={size}")
            if mail_options is not None:
                options.extend(mail_options)
        code, resp = self.mail(from_addr, options)
        if code != 250:
            self._give_up(code)
            raise SMTPSenderRefused(code, resp, from_addr)

    def sendmail(
        self: inout[Self],
        from_addr: str,
        to_addrs: str | list[str],
        msg: str | bytes,
        mail_options: list[str] | None = None,
        rcpt_options: list[str] | None = None,
    ) -> dict[str, tuple[int, bytes]]:
        self.ehlo_or_helo_if_needed()
        data = network_lines(msg).encode("ascii") if isinstance(msg, str) else msg
        self._begin_mail(from_addr, len(data), mail_options)
        refused: dict[str, tuple[int, bytes]] = {}
        receivers = [to_addrs] if isinstance(to_addrs, str) else list(to_addrs)
        for each in receivers:
            code, resp = self.rcpt(each, rcpt_options)
            if code != 250 and code != 251:
                refused[each] = (code, resp)
            if code == 421:
                self.close()
                raise SMTPRecipientsRefused(refused)
        if len(refused) == len(receivers):
            self._give_up(0)
            raise SMTPRecipientsRefused(refused)
        last, answer = self.data(data)
        if last != 250:
            self._give_up(last)
            raise SMTPDataError(last, answer)
        return refused

    def send_message(
        self: inout[Self],
        msg: Message,
        from_addr: str | None = None,
        to_addrs: str | list[str] | None = None,
        mail_options: list[str] | None = None,
        rcpt_options: list[str] | None = None,
    ) -> dict[str, tuple[int, bytes]]:
        self.ehlo_or_helo_if_needed()
        prefix = resent_prefix(msg)
        sender = message_sender(msg, prefix) if from_addr is None else from_addr
        receivers: list[str] = []
        if to_addrs is None:
            receivers = message_receivers(msg, prefix)
        elif isinstance(to_addrs, str):
            receivers.append(to_addrs)
        else:
            receivers.extend(to_addrs)
        options: list[str] = [] if mail_options is None else list(mail_options)
        wide = not (sender + "".join(receivers)).isascii()
        if wide:
            if not self.has_extn("smtputf8"):
                raise SMTPNotSupportedError(
                    "One or more source or delivery addresses require internationalized email support, but the server "
                    "does not advertise the required SMTPUTF8 capability"
                )
            options.append("SMTPUTF8")
            options.append("BODY=8BITMIME")
        return self.sendmail(sender, receivers, sent_bytes(msg, wide), options, rcpt_options)

    def close(self: inout[Self]) -> None:
        self._file = None
        self.sock = None

    def quit(self: inout[Self]) -> tuple[int, bytes]:
        answer = self.docmd("quit")
        self._forget()
        self.close()
        return answer


class SMTP_SSL(SMTP):
    def __init__(
        self,
        host: str = "",
        port: int = 0,
        local_hostname: str | None = None,
        *,
        context: SSLContext | None = None,
        _limit: float | None = None,
    ) -> None:
        super().__init__("", 0, "", _limit=_limit)
        self.default_port = SMTP_SSL_PORT
        self._context = _create_unverified_context() if context is None else context
        self._greet(host, port, local_hostname)


def SMTP__made(host: str = "", port: int = 0, local_hostname: str | None = None) -> SMTP:
    return SMTP(host, port, local_hostname, _limit=default_limit())


def SMTP__timeout(
    host: str = "", port: int = 0, local_hostname: str | None = None, timeout: int | float | None = None
) -> SMTP:
    return SMTP(host, port, local_hostname, _limit=limit_told(timeout))


def SMTP_SSL__made(
    host: str = "", port: int = 0, local_hostname: str | None = None, *, context: SSLContext | None = None
) -> SMTP_SSL:
    return SMTP_SSL(host, port, local_hostname, context=context, _limit=default_limit())


def SMTP_SSL__timeout(
    host: str = "",
    port: int = 0,
    local_hostname: str | None = None,
    *,
    timeout: int | float | None = None,
    context: SSLContext | None = None,
) -> SMTP_SSL:
    return SMTP_SSL(host, port, local_hostname, context=context, _limit=limit_told(timeout))
