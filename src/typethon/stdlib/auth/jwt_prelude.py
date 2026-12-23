from typethon.middle.natives import Library, Native, Natives
from typethon.middle.types import DATETIME, INT

NATIVES: Natives = {
    "jwt_seconds": (
        Native((INT,), INT, "tt_jwt_whole"),
        Native((DATETIME,), INT, "tt_jwt_utc_seconds"),
    ),
}

ALGORITHMS = ("HS256", "HS384", "HS512")
PYJWT_EXCEPTIONS = (
    "PyJWTError",
    "InvalidTokenError",
    "DecodeError",
    "InvalidSignatureError",
    "ExpiredSignatureError",
    "InvalidAudienceError",
    "InvalidIssuerError",
    "InvalidIssuedAtError",
    "ImmatureSignatureError",
    "InvalidAlgorithmError",
    "MissingRequiredClaimError",
    "InvalidSubjectError",
    "InvalidJTIError",
    "InvalidKeyError",
)
JOSE_EXCEPTIONS = ("JOSEError", "JWSError", "JWTError", "JWTClaimsError", "ExpiredSignatureError", "JWKError")
TIME_KEYS = ("exp", "iat", "nbf")
TIME_CALL = "_jwt_time"
TYPE_VARIABLE = 'typethon_J = TypeVar("typethon_J")'


def same_names(names: tuple[str, ...]) -> dict[str, str]:
    return {name: name for name in names}


LIBRARIES = {
    "jwt": Library(
        {"encode": "_jwt_encode", "decode": "_jwt_decode", **same_names(PYJWT_EXCEPTIONS)},
        {"exceptions": "jwt.exceptions"},
        ("jwt_core", "jwt"),
    ),
    "jwt.exceptions": Library(same_names(PYJWT_EXCEPTIONS), {}, ("jwt_core", "jwt")),
    "jose": Library(
        same_names(JOSE_EXCEPTIONS), {"jwt": "jose.jwt", "exceptions": "jose.exceptions"}, ("jwt_core", "jose")
    ),
    "jose.jwt": Library({"encode": "_jose_encode", "decode": "_jose_decode"}, {}, ("jwt_core", "jose")),
    "jose.exceptions": Library(same_names(JOSE_EXCEPTIONS), {}, ("jwt_core", "jose")),
}
SHOWN = {
    "_jwt_encode": "jwt.encode",
    "_jwt_decode": "jwt.decode",
    "_jose_encode": "jose.jwt.encode",
    "_jose_decode": "jose.jwt.decode",
    "_jwt_time": "jwt.encode",
}

CORE = """
def ttw__jwt_supported(algorithm: str) -> bool:
    return algorithm == "HS256" or algorithm == "HS384" or algorithm == "HS512"


def ttw__jwt_known(algorithm: str) -> bool:
    names = ["none", "RS256", "RS384", "RS512", "ES256", "ES256K", "ES384", "ES512", "ES521", "PS256", "PS384"]
    return algorithm in names or algorithm == "PS512" or algorithm == "EdDSA"


def ttw__jwt_hash(algorithm: str) -> str:
    return "sha" + algorithm[2:]


def ttw__jwt_b64(data: bytes) -> str:
    encoded: bytes = ttw__native_b64_encode(data, b"-_")
    return encoded.rstrip(b"=").decode("ascii")


def ttw__jwt_unb64(text: str) -> bytes:
    padded = text + "=" * ((4 - len(text) % 4) % 4)
    return ttw__native_b64_decode(padded, b"-_", False)


def ttw__jwt_segment(text: str) -> tuple[bool, bytes]:
    try:
        return (True, ttw__jwt_unb64(text))
    except ValueError:
        return (False, b"")


def ttw__jwt_json(raw: bytes) -> tuple[bool, str]:
    try:
        return (True, ttw__web_loads(raw.decode("utf-8")))
    except ValueError as caught:
        return (False, str(caught))


def ttw__jwt_kind(text: str) -> str:
    first = text[0:1]
    if first == '"':
        return "str"
    if first == "{":
        return "dict"
    if first == "[":
        return "list"
    if first == "t" or first == "f":
        return "bool"
    if first == "n":
        return "NoneType"
    if "." in text or "e" in text or "E" in text or first == "N" or first == "I" or "Infinity" in text:
        return "float"
    return "int"


def ttw__jwt_option(options: JsonValue | None, name: str, default: bool) -> bool:
    if options is None:
        return default
    fallback = "false"
    if default:
        fallback = "true"
    return ttw__web_truthy(ttw__web_get(options.text, name, fallback))


def ttw__jwt_header(algorithm: str, headers: JsonValue | None) -> str:
    merged: dict[str, JsonValue] = {"typ": JsonValue('"JWT"'), "alg": ttw__web_native(algorithm)}
    if headers is not None:
        for name in headers.keys():
            merged[name] = JsonValue(ttw__web_get(headers.text, name, "null"))
    if not ttw__web_truthy(merged["typ"].text):
        del merged["typ"]
    shown = ttw__web_native(merged)
    return ttw__web_dumps(shown.text, -2, True, True)


def ttw__jwt_sign(payload: str, key: str, algorithm: str, headers: JsonValue | None) -> str:
    if not ttw__jwt_supported(algorithm):
        if ttw__jwt_known(algorithm):
            raise NotImplementedError(f"typethon signs with HS256, HS384 and HS512 only, not {algorithm}")
        raise NotImplementedError("Algorithm not supported")
    head = ttw__jwt_b64(ttw__jwt_header(algorithm, headers).encode("utf-8"))
    body = ttw__jwt_b64(ttw__web_dumps(payload, -2, True, False).encode("utf-8"))
    signing = head + "." + body
    mac: bytes = ttw__native_hmac(ttw__jwt_hash(algorithm), key.encode("utf-8"), signing.encode("ascii"))
    return signing + "." + ttw__jwt_b64(mac)


def ttw__jwt_listed(items: JsonValue | None, name: str) -> bool:
    if items is None:
        return False
    if ttw__jwt_kind(items.text) == "list":
        return ttw__web_has(items.text, ttw__web_native(name).text)
    return name in ttw__web_plain(items.text)


def ttw__jwt_verify(header: str, signing: str, given: bytes, key: str, algorithms: JsonValue | None) -> tuple[int, str]:
    named = ttw__web_get(header, "alg", "")
    if named == "":
        return (3, "Algorithm not specified")
    if ttw__jwt_kind(named) != "str":
        return (3, "The specified alg value is not allowed")
    algorithm = ttw__web_plain(named)
    if algorithm == "" or not ttw__jwt_listed(algorithms, algorithm):
        return (3, "The specified alg value is not allowed")
    if not ttw__jwt_supported(algorithm):
        if ttw__jwt_known(algorithm):
            raise NotImplementedError(f"typethon verifies HS256, HS384 and HS512 only, not {algorithm}")
        return (3, "Algorithm not supported")
    expected: bytes = ttw__native_hmac(ttw__jwt_hash(algorithm), key.encode("utf-8"), signing.encode("utf-8"))
    if not ttw__native_equal(expected, given):
        return (2, "Signature verification failed")
    return (0, "")


def ttw__jwt_whole(text: str) -> tuple[int, int]:
    kind = ttw__jwt_kind(text)
    if kind == "int":
        return (0, int(text))
    if kind == "float":
        return (0, int(float(text)))
    if kind == "bool":
        return (0, 1 if text == "true" else 0)
    if kind == "str":
        whole = 0
        try:
            whole = int(ttw__web_plain(text))
        except ValueError:
            return (1, 0)
        return (0, whole)
    raise TypeError(f"int() argument must be a string, a bytes-like object or a real number, not '{kind}'")


def ttw__jwt_items(text: str) -> list[str]:
    if ttw__jwt_kind(text) == "list":
        return [ttw__web_item(text, str(i)) for i in range(ttw__web_size(text))]
    return [text]


def ttw__jwt_required(payload: str, options: JsonValue | None) -> tuple[int, str]:
    if options is None:
        return (0, "")
    required = ttw__web_get(options.text, "require", "[]")
    for i in range(ttw__web_size(required)):
        claim = ttw__web_plain(ttw__web_item(required, str(i)))
        if ttw__web_get(payload, claim, "null") == "null":
            return (9, f'Token is missing the "{claim}" claim')
    return (0, "")


def ttw__jwt_times(payload: str, options: JsonValue | None, leeway: int, signed: bool) -> tuple[int, str]:
    now = ttw__native_now()
    issued = ttw__web_get(payload, "iat", "")
    if issued != "" and ttw__jwt_option(options, "verify_iat", signed):
        state, value = ttw__jwt_whole(issued)
        if state != 0:
            return (6, "Issued At claim (iat) must be an integer.")
        if value > now + leeway:
            return (5, "The token is not yet valid (iat)")
    before = ttw__web_get(payload, "nbf", "")
    if before != "" and ttw__jwt_option(options, "verify_nbf", signed):
        state, value = ttw__jwt_whole(before)
        if state != 0:
            return (1, "Not Before claim (nbf) must be an integer.")
        if value > now + leeway:
            return (5, "The token is not yet valid (nbf)")
    expires = ttw__web_get(payload, "exp", "")
    if expires != "" and ttw__jwt_option(options, "verify_exp", signed):
        state, value = ttw__jwt_whole(expires)
        if state != 0:
            return (1, "Expiration Time claim (exp) must be an integer.")
        if value <= now - leeway:
            return (4, "Signature has expired")
    return (0, "")


def ttw__jwt_audience(payload: str, audience: JsonValue | None) -> tuple[int, str]:
    claim = ttw__web_get(payload, "aud", "")
    empty = claim == "" or not ttw__web_truthy(claim)
    if audience is None:
        if empty:
            return (0, "")
        return (7, "Invalid audience")
    if empty:
        return (9, 'Token is missing the "aud" claim')
    claims = ttw__jwt_items(claim)
    kind = ttw__jwt_kind(claim)
    for item in claims:
        if (kind != "str" and kind != "list") or ttw__jwt_kind(item) != "str":
            return (7, "Invalid claim format in token")
    for wanted in ttw__jwt_items(audience.text):
        for have in claims:
            if ttw__web_alike(wanted, have):
                return (0, "")
    return (7, "Audience doesn't match")


def ttw__jwt_issuer(payload: str, options: JsonValue | None, issuer: JsonValue | None, signed: bool) -> tuple[int, str]:
    if issuer is None or not ttw__jwt_option(options, "verify_iss", signed):
        return (0, "")
    found = ttw__web_get(payload, "iss", "")
    if found == "":
        return (9, 'Token is missing the "iss" claim')
    matches = False
    for allowed in ttw__jwt_items(issuer.text):
        matches = matches or ttw__web_alike(allowed, found)
    if not matches:
        return (8, "Invalid issuer")
    return (0, "")


def ttw__jwt_subject(payload: str, options: JsonValue | None, subject: str | None, signed: bool) -> tuple[int, str]:
    subject_claim = ttw__web_get(payload, "sub", "")
    if subject_claim != "" and ttw__jwt_option(options, "verify_sub", signed):
        if ttw__jwt_kind(subject_claim) != "str":
            return (10, "Subject must be a string")
        if subject is not None and ttw__web_plain(subject_claim) != subject:
            return (10, "Invalid subject")
    token_id = ttw__web_get(payload, "jti", "")
    if token_id != "" and ttw__jwt_option(options, "verify_jti", signed):
        if ttw__jwt_kind(token_id) != "str":
            return (11, "JWT ID must be a string")
    return (0, "")


def ttw__jwt_claims(
    payload: str,
    options: JsonValue | None,
    audience: JsonValue | None,
    issuer: JsonValue | None,
    subject: str | None,
    leeway: int,
    signed: bool,
) -> tuple[int, str]:
    needed = ttw__jwt_required(payload, options)
    if needed[0] != 0:
        return needed
    timed = ttw__jwt_times(payload, options, leeway, signed)
    if timed[0] != 0:
        return timed
    named = ttw__jwt_issuer(payload, options, issuer, signed)
    if named[0] != 0:
        return named
    if ttw__jwt_option(options, "verify_aud", signed):
        heard = ttw__jwt_audience(payload, audience)
        if heard[0] != 0:
            return heard
    return ttw__jwt_subject(payload, options, subject, signed)


def ttw__jwt_open(
    token: str,
    key: str,
    algorithms: JsonValue | None,
    options: JsonValue | None,
    audience: JsonValue | None,
    issuer: JsonValue | None,
    subject: str | None,
    leeway: int,
) -> tuple[int, str]:
    signed = ttw__jwt_option(options, "verify_signature", True)
    if signed and (algorithms is None or not ttw__web_truthy(algorithms.text)):
        return (1, 'It is required that you pass in a value for the "algorithms" argument when calling decode().')
    signing, dot, crypto = token.rpartition(".")
    if dot == "":
        return (1, "Not enough segments")
    head, dot_again, body = signing.partition(".")
    if dot_again == "":
        return (1, "Not enough segments")
    ok, header_raw = ttw__jwt_segment(head)
    if not ok:
        return (1, "Invalid header padding")
    ok, header = ttw__jwt_json(header_raw)
    if not ok:
        return (1, "Invalid header string: " + header)
    if ttw__jwt_kind(header) != "dict":
        return (1, "Invalid header string: must be a json object")
    ok, payload_raw = ttw__jwt_segment(body)
    if not ok:
        return (1, "Invalid payload padding")
    ok, given = ttw__jwt_segment(crypto)
    if not ok:
        return (1, "Invalid crypto padding")
    if signed:
        failure = ttw__jwt_verify(header, signing, given, key, algorithms)
        if failure[0] != 0:
            return failure
    ok, payload = ttw__jwt_json(payload_raw)
    if not ok:
        return (1, "Invalid payload string: " + payload)
    if ttw__jwt_kind(payload) != "dict":
        return (1, "Invalid payload string: must be a json object")
    claims = ttw__jwt_claims(payload, options, audience, issuer, subject, leeway, signed)
    if claims[0] != 0:
        return claims
    return (0, payload)
"""

PYJWT = """
class PyJWTError(Exception):
    pass


class InvalidTokenError(PyJWTError):
    pass


class DecodeError(InvalidTokenError):
    pass


class InvalidSignatureError(DecodeError):
    pass


class ExpiredSignatureError(InvalidTokenError):
    pass


class InvalidAudienceError(InvalidTokenError):
    pass


class InvalidIssuerError(InvalidTokenError):
    pass


class InvalidIssuedAtError(InvalidTokenError):
    pass


class ImmatureSignatureError(InvalidTokenError):
    pass


class InvalidAlgorithmError(InvalidTokenError):
    pass


class MissingRequiredClaimError(InvalidTokenError):
    pass


class InvalidSubjectError(InvalidTokenError):
    pass


class InvalidJTIError(InvalidTokenError):
    pass


class InvalidKeyError(PyJWTError):
    pass


def ttw__jwt_fail(kind: int, text: str) -> None:
    if kind == 2:
        raise InvalidSignatureError(text)
    if kind == 3:
        raise InvalidAlgorithmError(text)
    if kind == 4:
        raise ExpiredSignatureError(text)
    if kind == 5:
        raise ImmatureSignatureError(text)
    if kind == 6:
        raise InvalidIssuedAtError(text)
    if kind == 7:
        raise InvalidAudienceError(text)
    if kind == 8:
        raise InvalidIssuerError(text)
    if kind == 9:
        raise MissingRequiredClaimError(text)
    if kind == 10:
        raise InvalidSubjectError(text)
    if kind == 11:
        raise InvalidJTIError(text)
    raise DecodeError(text)


def _jwt_encode(
    payload: JsonValue, key: str, algorithm: str = "HS256", headers: JsonValue | None = None
) -> str:
    if not payload.text.startswith("{"):
        raise TypeError("Expecting a mapping object, as JWT only supports JSON objects as payloads.")
    return ttw__jwt_sign(payload.text, key, algorithm, headers)


def _jwt_decode(
    token: str,
    key: str = "",
    algorithms: JsonValue | None = None,
    options: JsonValue | None = None,
    audience: JsonValue | None = None,
    subject: str | None = None,
    issuer: JsonValue | None = None,
    leeway: int = 0,
) -> JsonValue:
    kind, text = ttw__jwt_open(token, key, algorithms, options, audience, issuer, subject, leeway)
    if kind != 0:
        ttw__jwt_fail(kind, text)
    return JsonValue(text)
"""

JOSE = """
class JOSEError(Exception):
    pass


class JWSError(JOSEError):
    pass


class JWTError(JOSEError):
    pass


class JWTClaimsError(JWTError):
    pass


class ExpiredSignatureError(JWTError):
    pass


class JWKError(JOSEError):
    pass


def ttw__jose_fail(kind: int, text: str) -> None:
    if kind == 4:
        raise ExpiredSignatureError("Signature has expired.")
    if kind == 2:
        raise JWTError("Signature verification failed.")
    if kind >= 5:
        raise JWTClaimsError(text)
    raise JWTError(text)


def ttw__jose_leeway(options: JsonValue | None) -> int:
    if options is None:
        return 0
    state, value = ttw__jwt_whole(ttw__web_get(options.text, "leeway", "0"))
    return value


def _jose_encode(
    claims: JsonValue,
    key: str,
    algorithm: str = "HS256",
    headers: JsonValue | None = None,
    access_token: str | None = None,
) -> str:
    if access_token is not None:
        raise NotImplementedError("typethon does not add an at_hash claim")
    if not claims.text.startswith("{"):
        raise JWSError("Payload must be a JSON object")
    return ttw__jwt_sign(claims.text, key, algorithm, headers)


def _jose_decode(
    token: str,
    key: str,
    algorithms: JsonValue | None = None,
    options: JsonValue | None = None,
    audience: JsonValue | None = None,
    issuer: JsonValue | None = None,
    subject: str | None = None,
    access_token: str | None = None,
) -> JsonValue:
    if access_token is not None:
        raise NotImplementedError("typethon does not check an at_hash claim")
    allowed = JsonValue('["HS256", "HS384", "HS512"]')
    if algorithms is not None:
        allowed = JsonValue(algorithms.text)
    leeway = ttw__jose_leeway(options)
    kind, text = ttw__jwt_open(token, key, allowed, options, audience, issuer, subject, leeway)
    if kind != 0:
        ttw__jose_fail(kind, text)
    return JsonValue(text)
"""

TIME = (
    TYPE_VARIABLE
    + """


def _jwt_time(value: typethon_J) -> JsonValue:
    return JsonValue(str(ttw__native_jwt_seconds(value)))
"""
)

SOURCES = {"jwt_core": CORE, "jwt": PYJWT, "jose": JOSE, "jwt_time": TIME}
