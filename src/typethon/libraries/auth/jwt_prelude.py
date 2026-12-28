from typethon.middle.natives import PREFIX, Library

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
CLAIMS = (*TIME_KEYS, "aud", "iss", "sub", "jti")
REQUIRE = "require_"
OPTIONS = {
    "_jwt_decode": (
        "verify_signature",
        *(f"verify_{claim}" for claim in CLAIMS),
        "require",
        "strict_aud",
        "enforce_minimum_key_length",
    ),
    "_jose_decode": (
        "verify_signature",
        *(f"verify_{claim}" for claim in (*CLAIMS, "at_hash")),
        *(f"{REQUIRE}{claim}" for claim in (*CLAIMS, "at_hash")),
        "leeway",
    ),
}
CLAIM = f"{PREFIX}jwt_claim"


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
}

CORE = """
def ttw__jwt_supported(algorithm: str) -> bool:
    return algorithm == "HS256" or algorithm == "HS384" or algorithm == "HS512"


def ttw__jwt_implemented(algorithm: str, use: str) -> None:
    names = ["none", "RS256", "RS384", "RS512", "ES256", "ES256K", "ES384", "ES512", "ES521", "PS256", "PS384"]
    if algorithm in names or algorithm == "PS512" or algorithm == "EdDSA":
        raise NotImplementedError(f"typethon {use} HS256, HS384 and HS512 only, not {algorithm}")


def ttw__jwt_hash(algorithm: str) -> str:
    return "sha" + algorithm[2:]


def ttw__jwt_mac(algorithm: str, secret: bytes, signing: str) -> bytes:
    return ttw__native_hmac(ttw__jwt_hash(algorithm), secret, signing.encode("utf-8"))


def ttw__jwt_b64(data: bytes) -> str:
    encoded: bytes = ttw__native_b64_encode(data, b"-_")
    return encoded.rstrip(b"=").decode("ascii")


def ttw__jwt_unb64(text: str) -> bytes:
    raw: bytes = text.encode("utf-8")
    padded: bytes = raw + b"=" * ((4 - len(raw) % 4) % 4)
    return ttw__native_b64_decode(padded, b"-_", False)


def ttw__jwt_segment(text: str) -> tuple[bool, bytes]:
    try:
        return (True, ttw__jwt_unb64(text))
    except ValueError:
        return (False, b"")


def ttw__jwt_split(token: str) -> tuple[str, str, str]:
    signing, dot, crypto = token.rpartition(".")
    head, dot_again, body = signing.partition(".")
    if dot == "" or dot_again == "":
        return ("", "", "")
    return (signing, body, crypto)


def ttw__jwt_loads(text: str) -> str:
    return ttw__native_json_text(ttw__native_json_read(text))


def ttw__jwt_get(text: str, name: str, fallback: str) -> str:
    tree = ttw__native_json_tree(text)
    if ttw__native_json_keyed(tree, name):
        return ttw__native_json_text(ttw__native_json_find(tree, name))
    return fallback


def ttw__jwt_set(text: str, name: str, value: str) -> str:
    tree = ttw__native_json_tree(text)
    ttw__native_json_set(tree, ttw__native_json_of(name).ttw__tree, ttw__native_json_tree(value))
    return ttw__native_json_text(tree)


def ttw__jwt_unset(text: str, name: str) -> str:
    tree = ttw__native_json_tree(text)
    ttw__native_json_unset(tree, ttw__native_json_of(name).ttw__tree)
    return ttw__native_json_text(tree)


def ttw__jwt_update(text: str, other: str) -> str:
    tree = ttw__native_json_tree(text)
    ttw__native_json_update(tree, ttw__native_json_tree(other))
    return ttw__native_json_text(tree)


def ttw__jwt_true(text: str) -> bool:
    return ttw__native_json_truthy(ttw__native_json_tree(text))


def ttw__jwt_size(text: str) -> int:
    return ttw__native_json_size(ttw__native_json_tree(text))


def ttw__jwt_item(text: str, i: int) -> str:
    return ttw__native_json_text(ttw__native_json_at(ttw__native_json_tree(text), i))


def ttw__jwt_value(text: str, i: int) -> str:
    return ttw__native_json_text(ttw__native_json_value(ttw__native_json_tree(text), i))


def ttw__jwt_alike(one: str, other: str) -> bool:
    return ttw__native_json_alike(ttw__native_json_tree(one), ttw__native_json_tree(other))


def ttw__jwt_has(text: str, item: str) -> bool:
    return ttw__native_json_has(ttw__native_json_tree(text), ttw__native_json_tree(item))


def ttw__jwt_plain(text: str) -> str:
    return ttw__native_json_plain(ttw__native_json_tree(text))


def ttw__jwt_dumps(text: str, indent: int, escape: bool, sort: bool) -> str:
    return ttw__native_json_dumps(ttw__native_json_tree(text), indent, escape, sort)


def ttw__jwt_json(raw: bytes, detects: bool = False) -> tuple[bool, str]:
    try:
        return (True, ttw__jwt_loads(ttw__json_text(raw) if detects else raw.decode("utf-8")))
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
    return ttw__jwt_true(ttw__jwt_get(options.ttw__text, name, fallback))


def ttw__jwt_header(algorithm: str, headers: JsonValue | None) -> str:
    named = ttw__native_json_of(algorithm)
    header = ttw__jwt_set('{"typ":"JWT"}', "alg", named.ttw__text)
    if headers is None:
        return header
    return ttw__jwt_update(header, headers.ttw__text)


def ttw__jwt_days(year: int, month: int, day: int) -> int:
    since = year - 1 if month < 3 else year
    leaps = since // 4 - since // 100 + since // 400
    return 365 * since + leaps + (153 * ((month + 9) % 12) + 2) // 5 + day - 719469


def ttw__jwt_offset(zone: str) -> int:
    at = max(zone.find("+"), zone.find("-"))
    if at < 0:
        return 0
    parts = zone[at + 1 :].split(":")
    seconds = int(parts[0]) * 3600 + int(parts[1]) * 60
    if len(parts) > 2:
        seconds += int(parts[2][0:2])
    return -seconds if zone[at] == "-" else seconds


def ttw__jwt_seconds(moment: str) -> int:
    days = ttw__jwt_days(int(moment[0:4]), int(moment[5:7]), int(moment[8:10]))
    minutes = int(moment[11:13]) * 60 + int(moment[14:16])
    return days * 86400 + minutes * 60 + int(moment[17:19]) - ttw__jwt_offset(moment[19:])


def ttw__jwt_timed(payload: str) -> str:
    timed = payload
    for claim in ("exp", "iat", "nbf"):
        value = ttw__jwt_get(payload, claim, "")
        if value.startswith('@["datetime.datetime('):
            timed = ttw__jwt_set(timed, claim, str(ttw__jwt_seconds(ttw__jwt_plain(value))))
    return timed


def ttw__jwt_signed(header: str, payload: str, secret: bytes, algorithm: str) -> str:
    head = ttw__jwt_b64(ttw__jwt_dumps(header, -2, True, True).encode("utf-8"))
    body = ttw__jwt_b64(ttw__jwt_dumps(payload, -2, True, False).encode("utf-8"))
    signing = head + "." + body
    return signing + "." + ttw__jwt_b64(ttw__jwt_mac(algorithm, secret, signing))


def ttw__jwt_listed(items: JsonValue | None, name: str) -> bool:
    if items is None:
        return False
    if ttw__jwt_kind(items.ttw__text) == "list":
        return ttw__jwt_has(items.ttw__text, ttw__native_json_of(name).ttw__text)
    return name in ttw__jwt_plain(items.ttw__text)


def ttw__jwt_closed(rest: str, label: str) -> bool:
    for left in ("-", " "):
        for right in ("-", " "):
            if f"----{left}END {label}{right}----" in rest:
                return True
    return False


def ttw__jwt_pem(key: str, label: str, closed: bool) -> bool:
    for left in ("-", " "):
        for right in ("-", " "):
            at = key.find(f"----{left}BEGIN {label}{right}----")
            if at >= 0 and (not closed or ttw__jwt_closed(key[at + len(label) + 17 :], label)):
                return True
    return False


def ttw__jwt_asymmetric(key: str, closed: bool) -> bool:
    labels = ["CERTIFICATE", "TRUSTED CERTIFICATE", "PRIVATE KEY", "PUBLIC KEY", "ENCRYPTED PRIVATE KEY"]
    labels += ["OPENSSH PRIVATE KEY", "DSA PRIVATE KEY", "RSA PRIVATE KEY", "RSA PUBLIC KEY", "EC PRIVATE KEY"]
    labels += ["DH PARAMETERS", "NEW CERTIFICATE REQUEST", "CERTIFICATE REQUEST", "SSH2 PUBLIC KEY"]
    labels += ["SSH2 ENCRYPTED PRIVATE KEY", "X509 CRL"]
    for label in labels:
        if ttw__jwt_pem(key, label, closed):
            return True
    return False


def ttw__jwt_ssh() -> list[str]:
    return [
        "ssh-ed25519",
        "ssh-rsa",
        "ssh-dss",
        "ecdsa-sha2-nistp256",
        "ecdsa-sha2-nistp384",
        "ecdsa-sha2-nistp521",
    ]


def ttw__jwt_refusal() -> str:
    return "The specified key is an asymmetric key or x509 certificate and should not be used as an HMAC secret."


def ttw__jwt_far(negative: bool) -> int:
    if negative:
        return -1000000000000000000
    return 1000000000000000000


def ttw__jwt_float(number: float) -> tuple[int, int]:
    if number != number:
        return (1, 0)
    if number == float("inf") or number == float("-inf"):
        return (3, 0)
    if number > 1e18 or number < -1e18:
        return (0, ttw__jwt_far(number < 0.0))
    return (0, int(number))


def ttw__jwt_int(text: str) -> tuple[int, int]:
    whole = 0
    try:
        whole = int(text)
    except OverflowError:
        return (0, ttw__jwt_far("-" in text))
    except ValueError:
        return (1, 0)
    return (0, whole)


def ttw__jwt_whole(text: str) -> tuple[int, int]:
    kind = ttw__jwt_kind(text)
    if kind == "int":
        return ttw__jwt_int(text)
    if kind == "float":
        return ttw__jwt_float(float(text))
    if kind == "bool":
        return (0, 1 if text == "true" else 0)
    if kind == "str":
        return ttw__jwt_int(ttw__jwt_plain(text))
    return (2, 0)


def ttw__jwt_unwhole(title: str, name: str) -> str:
    return f"{title} claim ({name}) must be an integer."


def ttw__jwt_items(text: str) -> list[str]:
    if ttw__jwt_kind(text) == "list":
        return [ttw__jwt_item(text, i) for i in range(ttw__jwt_size(text))]
    return [text]


def ttw__jwt_texts(items: list[str]) -> bool:
    for item in items:
        if ttw__jwt_kind(item) != "str":
            return False
    return True


def ttw__jwt_same(wanted: list[str], found: list[str]) -> bool:
    for one in wanted:
        for other in found:
            if ttw__jwt_alike(one, other):
                return True
    return False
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
    def __init__(self, claim: str) -> None:
        self.claim: str = claim

    def __str__(self) -> str:
        return f'Token is missing the "{self.claim}" claim'


class InvalidSubjectError(InvalidTokenError):
    pass


class InvalidJTIError(InvalidTokenError):
    pass


class InvalidKeyError(PyJWTError):
    pass


def ttw__jwt_jwk(text: str) -> bool:
    kind = ttw__jwt_kind(text)
    if kind != "dict" and kind != "list":
        return False
    if kind == "dict" and ttw__jwt_get(text, "kty", "") != "":
        return True
    for i in range(ttw__jwt_size(text)):
        child = ttw__jwt_value(text, i) if kind == "dict" else ttw__jwt_item(text, i)
        if ttw__jwt_jwk(child):
            return True
    return False


def ttw__jwt_ssh_key(key: str) -> bool:
    for name in ttw__jwt_ssh():
        if key.startswith(name):
            return True
    return False


def ttw__jwt_secret(key: str) -> bytes:
    if key == "":
        raise InvalidKeyError("HMAC key must not be empty.")
    if ttw__jwt_asymmetric(key, True) or ttw__jwt_ssh_key(key):
        raise InvalidKeyError(ttw__jwt_refusal())
    ok, parsed = ttw__jwt_json(key.removeprefix("\\ufeff").encode("utf-8"))
    if ok and ttw__jwt_jwk(parsed):
        raise InvalidKeyError(
            "The specified key looks like a JWK and should not be used directly as an HMAC secret. "
            "Load it via PyJWK / HMACAlgorithm.from_jwk first."
        )
    return key.encode("utf-8")


def ttw__jwt_long_enough(secret: bytes, algorithm: str) -> None:
    needed = int(algorithm[2:]) // 8
    if len(secret) < needed:
        raise InvalidKeyError(
            f"The HMAC key is {len(secret)} bytes long, which is below the minimum recommended length of "
            f"{needed} bytes for SHA{algorithm[2:]}. See RFC 7518 Section 3.2."
        )


def ttw__jwt_kid(header: str) -> None:
    kid = ttw__jwt_get(header, "kid", "")
    if kid != "" and ttw__jwt_kind(kid) != "str":
        raise InvalidTokenError("Key ID header parameter must be a string")


def ttw__jwt_critical(header: str) -> None:
    crit = ttw__jwt_get(header, "crit", "")
    if crit == "":
        return
    if ttw__jwt_kind(crit) != "list" or ttw__jwt_size(crit) == 0:
        raise InvalidTokenError("Invalid 'crit' header: must be a non-empty list")
    for item in ttw__jwt_items(crit):
        if ttw__jwt_kind(item) != "str":
            raise InvalidTokenError("Invalid 'crit' header: values must be strings")
        if item != '"b64"':
            raise InvalidTokenError("Unsupported critical extension: " + ttw__jwt_plain(item))
        if ttw__jwt_get(header, "b64", "") == "":
            raise InvalidTokenError("Critical extension 'b64' is missing from headers")


def ttw__jwt_attached(header: str) -> None:
    if ttw__jwt_get(header, "b64", "true") != "false":
        return
    crit = ttw__jwt_get(header, "crit", "")
    if crit == "":
        raise InvalidTokenError("The 'b64' header parameter requires 'b64' to be listed in 'crit'.")
    raise DecodeError(
        'It is required that you pass in a value for the "detached_payload" argument '
        "to decode a message having the b64 header set to false."
    )


def _jwt_encode(
    payload: JsonValue, key: str, algorithm: str = "HS256", headers: JsonValue | None = None
) -> str:
    if not payload.ttw__text.startswith("{"):
        raise TypeError("Expecting a dict object, as JWT only supports JSON objects as payloads.")
    issuer = ttw__jwt_get(payload.ttw__text, "iss", "")
    if issuer != "" and ttw__jwt_kind(issuer) != "str":
        raise TypeError("Issuer (iss) must be a string.")
    header = ttw__jwt_header(algorithm, headers)
    chosen = algorithm
    named = ttw__jwt_get(header, "alg", "null")
    if ttw__jwt_true(named):
        chosen = ttw__jwt_plain(named)
    ttw__jwt_kid(header)
    if not ttw__jwt_true(ttw__jwt_get(header, "typ", "null")):
        header = ttw__jwt_unset(header, "typ")
    attached = ttw__jwt_get(header, "b64", "")
    if attached == "false":
        raise NotImplementedError("typethon does not make a token with a detached payload")
    if attached != "":
        header = ttw__jwt_unset(header, "b64")
    if not ttw__jwt_supported(chosen):
        ttw__jwt_implemented(chosen, "signs with")
        raise NotImplementedError("Algorithm not supported")
    return ttw__jwt_signed(header, ttw__jwt_timed(payload.ttw__text), ttw__jwt_secret(key), chosen)


def ttw__jwt_verify(
    header: str, signing: str, given: bytes, key: str, algorithms: JsonValue | None, options: JsonValue | None
) -> None:
    named = ttw__jwt_get(header, "alg", "")
    if named == "":
        raise InvalidAlgorithmError("Algorithm not specified")
    algorithm = ttw__jwt_plain(named)
    if ttw__jwt_kind(named) != "str" or algorithm == "" or not ttw__jwt_listed(algorithms, algorithm):
        raise InvalidAlgorithmError("The specified alg value is not allowed")
    if not ttw__jwt_supported(algorithm):
        ttw__jwt_implemented(algorithm, "verifies")
        raise InvalidAlgorithmError("Algorithm not supported")
    secret = ttw__jwt_secret(key)
    if ttw__jwt_option(options, "enforce_minimum_key_length", False):
        ttw__jwt_long_enough(secret, algorithm)
    if not ttw__native_equal(ttw__jwt_mac(algorithm, secret, signing), given):
        raise InvalidSignatureError("Signature verification failed")


def ttw__jwt_required(payload: str, options: JsonValue | None) -> None:
    if options is None:
        return
    required = ttw__jwt_get(options.ttw__text, "require", "[]")
    for i in range(ttw__jwt_size(required)):
        claim = ttw__jwt_plain(ttw__jwt_item(required, i))
        if ttw__jwt_get(payload, claim, "null") == "null":
            raise MissingRequiredClaimError(claim)


def ttw__jwt_times(payload: str, options: JsonValue | None, leeway: int, signed: bool) -> None:
    now = ttw__native_now()
    issued = ttw__jwt_get(payload, "iat", "")
    if issued != "" and ttw__jwt_option(options, "verify_iat", signed):
        state, value = ttw__jwt_whole(issued)
        if state != 0:
            raise InvalidIssuedAtError(ttw__jwt_unwhole("Issued At", "iat"))
        if value > now + leeway:
            raise ImmatureSignatureError("The token is not yet valid (iat)")
    before = ttw__jwt_get(payload, "nbf", "")
    if before != "" and ttw__jwt_option(options, "verify_nbf", signed):
        state, value = ttw__jwt_whole(before)
        if state != 0:
            raise DecodeError(ttw__jwt_unwhole("Not Before", "nbf"))
        if value > now + leeway:
            raise ImmatureSignatureError("The token is not yet valid (nbf)")
    expires = ttw__jwt_get(payload, "exp", "")
    if expires != "" and ttw__jwt_option(options, "verify_exp", signed):
        state, value = ttw__jwt_whole(expires)
        if state != 0:
            raise DecodeError(ttw__jwt_unwhole("Expiration Time", "exp"))
        if value <= now - leeway:
            raise ExpiredSignatureError("Signature has expired")


def ttw__jwt_strict_audience(claim: str, audience: str) -> None:
    if ttw__jwt_kind(audience) != "str":
        raise InvalidAudienceError("Invalid audience (strict)")
    if ttw__jwt_kind(claim) != "str":
        raise InvalidAudienceError("Invalid claim format in token (strict)")
    if not ttw__jwt_alike(claim, audience):
        raise InvalidAudienceError("Audience doesn't match (strict)")


def ttw__jwt_audience(payload: str, audience: JsonValue | None, strict: bool) -> None:
    claim = ttw__jwt_get(payload, "aud", "null")
    empty = not ttw__jwt_true(claim)
    if audience is None:
        if not empty:
            raise InvalidAudienceError("Invalid audience")
        return
    if empty:
        raise MissingRequiredClaimError("aud")
    if strict:
        ttw__jwt_strict_audience(claim, audience.ttw__text)
        return
    claims = ttw__jwt_items(claim)
    if not ttw__jwt_texts(claims):
        raise InvalidAudienceError("Invalid claim format in token")
    if not ttw__jwt_same(ttw__jwt_items(audience.ttw__text), claims):
        raise InvalidAudienceError("Audience doesn't match")


def ttw__jwt_issuer(payload: str, issuer: JsonValue | None) -> None:
    if issuer is None:
        return
    found = ttw__jwt_get(payload, "iss", "")
    if found == "":
        raise MissingRequiredClaimError("iss")
    if ttw__jwt_kind(found) != "str":
        raise InvalidIssuerError("Payload Issuer (iss) must be a string")
    if not ttw__jwt_same(ttw__jwt_items(issuer.ttw__text), [found]):
        raise InvalidIssuerError("Invalid issuer")


def ttw__jwt_subject(payload: str, subject: str | None) -> None:
    claim = ttw__jwt_get(payload, "sub", "")
    if claim == "":
        return
    if ttw__jwt_kind(claim) != "str":
        raise InvalidSubjectError("Subject must be a string")
    if subject is not None and ttw__jwt_plain(claim) != subject:
        raise InvalidSubjectError("Invalid subject")


def ttw__jwt_claims(
    payload: str,
    options: JsonValue | None,
    audience: JsonValue | None,
    issuer: JsonValue | None,
    subject: str | None,
    leeway: int,
    signed: bool,
) -> None:
    ttw__jwt_required(payload, options)
    ttw__jwt_times(payload, options, leeway, signed)
    if ttw__jwt_option(options, "verify_iss", signed):
        ttw__jwt_issuer(payload, issuer)
    if ttw__jwt_option(options, "verify_aud", signed):
        ttw__jwt_audience(payload, audience, ttw__jwt_option(options, "strict_aud", False))
    if ttw__jwt_option(options, "verify_sub", signed):
        ttw__jwt_subject(payload, subject)
    if ttw__jwt_option(options, "verify_jti", signed):
        token_id = ttw__jwt_get(payload, "jti", '""')
        if ttw__jwt_kind(token_id) != "str":
            raise InvalidJTIError("JWT ID must be a string")


def ttw__jwt_part(text: str, name: str) -> bytes:
    bare = text.rstrip("=")
    padding = len(text) - len(bare)
    ok, raw = ttw__jwt_segment(bare)
    if not ok or padding > 2 or (padding > 0 and len(text) % 4 != 0) or ttw__jwt_b64(raw) != bare:
        raise DecodeError(f"Invalid {name} padding")
    return raw


def ttw__jwt_object(raw: bytes, name: str) -> str:
    ok, text = ttw__jwt_json(raw, True)
    if not ok:
        raise DecodeError(f"Invalid {name} string: {text}")
    if ttw__jwt_kind(text) != "dict":
        raise DecodeError(f"Invalid {name} string: must be a json object")
    return text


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
    signed = ttw__jwt_option(options, "verify_signature", True)
    if signed and (algorithms is None or not ttw__jwt_true(algorithms.ttw__text)):
        raise DecodeError(
            'It is required that you pass in a value for the "algorithms" argument when calling decode().'
        )
    signing, body, crypto = ttw__jwt_split(token)
    if signing == "":
        raise DecodeError("Not enough segments")
    header = ttw__jwt_object(ttw__jwt_part(signing.partition(".")[0], "header"), "header")
    if ttw__jwt_get(header, "b64", "true") == "false" and body != "":
        raise DecodeError("Payload segment must be empty when 'b64' is false.")
    raw = ttw__jwt_part(body, "payload")
    given = ttw__jwt_part(crypto, "crypto")
    ttw__jwt_kid(header)
    ttw__jwt_critical(header)
    ttw__jwt_attached(header)
    if signed:
        ttw__jwt_verify(header, signing, given, key, algorithms, options)
    payload = ttw__jwt_object(raw, "payload")
    ttw__jwt_claims(payload, options, audience, issuer, subject, leeway, signed)
    return ttw__json_held(payload)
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


def ttw__jose_ssh_key(key: str) -> bool:
    for name in ttw__jwt_ssh():
        if name in key:
            return True
    words = key.split()
    return len(words) > 1 and key.startswith(words[0]) and words[0].endswith("-cert-v01@openssh.com")


def ttw__jose_refused(key: str) -> bool:
    return ttw__jwt_asymmetric(key, False) or ttw__jose_ssh_key(key)


def ttw__jose_entries(key: str) -> list[str]:
    ok, parsed = ttw__jwt_json(key.encode("utf-8"))
    kind = ttw__jwt_kind(parsed)
    if not ok:
        return [ttw__native_json_of(key).ttw__text]
    if kind == "int" or (kind == "float" and "N" not in parsed and "I" not in parsed):
        return [ttw__native_json_of(key.strip()).ttw__text]
    if kind != "dict":
        return ttw__jwt_items(parsed)
    listed = ttw__jwt_get(parsed, "keys", "")
    if listed != "":
        return ttw__jwt_items(listed)
    if ttw__jwt_get(parsed, "kty", "") != "" or ttw__jwt_size(parsed) == 0:
        return [parsed]
    return [ttw__jwt_value(parsed, i) for i in range(ttw__jwt_size(parsed))]


def ttw__jose_secret(entry: str) -> bytes:
    held = entry
    jwk = ttw__jwt_kind(entry) == "dict"
    if jwk:
        family = ttw__jwt_get(entry, "kty", "null")
        if family != '"oct"':
            raise JWKError("Incorrect key type. Expected: 'oct', Received: " + ttw__jwt_plain(family))
        held = ttw__jwt_get(entry, "k", "null")
    if ttw__jwt_kind(held) != "str" and ttw__jwt_kind(held) != "int":
        raise JWKError("Expecting a string- or bytes-formatted key.")
    text = ttw__jwt_plain(held)
    if jwk:
        return ttw__jwt_unb64(text)
    if ttw__jose_refused(text):
        raise JWKError(ttw__jwt_refusal())
    return text.encode("utf-8")


def _jose_encode(
    claims: JsonValue,
    key: str,
    algorithm: str = "HS256",
    headers: JsonValue | None = None,
    access_token: str | None = None,
) -> str:
    if access_token is not None:
        raise NotImplementedError("typethon does not add an at_hash claim")
    if not claims.ttw__text.startswith("{"):
        raise JWSError("Payload must be a JSON object")
    if not ttw__jwt_supported(algorithm):
        ttw__jwt_implemented(algorithm, "signs with")
        raise JWSError(f"Algorithm {algorithm} not supported.")
    if ttw__jose_refused(key):
        raise JWSError(ttw__jwt_refusal())
    timed = ttw__jwt_timed(claims.ttw__text)
    return ttw__jwt_signed(ttw__jwt_header(algorithm, headers), timed, key.encode("utf-8"), algorithm)


def ttw__jose_verify(header: str, signing: str, given: bytes, key: str, algorithms: JsonValue) -> None:
    named = ttw__jwt_get(header, "alg", "null")
    if not ttw__jwt_true(named):
        raise JWTError("No algorithm was specified in the JWS header.")
    algorithm = ttw__jwt_plain(named)
    if ttw__jwt_kind(named) != "str" or not ttw__jwt_listed(algorithms, algorithm):
        raise JWTError("The specified alg value is not allowed")
    if not ttw__jwt_supported(algorithm):
        ttw__jwt_implemented(algorithm, "verifies")
        raise JWKError("Unable to find an algorithm for key")
    for entry in ttw__jose_entries(key):
        if ttw__native_equal(ttw__jwt_mac(algorithm, ttw__jose_secret(entry), signing), given):
            return
    raise JWTError("Signature verification failed.")


def ttw__jose_needed(payload: str, options: JsonValue | None) -> list[str]:
    needed: list[str] = []
    if options is None:
        return needed
    for name in ["aud", "iat", "exp", "nbf", "iss", "sub", "jti", "at_hash"]:
        if ttw__jwt_option(options, "require_" + name, False):
            needed.append(name)
    for key in options.keys():
        extra = key.removeprefix("require_")
        if extra != key and extra not in needed and ttw__jwt_option(options, key, False):
            needed.append(extra)
    for name in needed:
        if ttw__jwt_get(payload, name, "") == "":
            raise JWTError(f'missing required key "{name}" among claims')
    return needed


def ttw__jose_int(text: str, title: str, name: str) -> int:
    state, value = ttw__jwt_whole(text)
    if state == 1:
        raise JWTClaimsError(ttw__jwt_unwhole(title, name))
    if state == 2:
        kind = ttw__jwt_kind(text)
        raise TypeError(f"int() argument must be a string, a bytes-like object or a real number, not '{kind}'")
    if state == 3:
        raise OverflowError("cannot convert float infinity to integer")
    return value


def ttw__jose_audience(claim: str, audience: str) -> None:
    kind = ttw__jwt_kind(claim)
    claims = ttw__jwt_items(claim)
    if (kind != "str" and kind != "list") or not ttw__jwt_texts(claims):
        raise JWTClaimsError("Invalid claim format in token")
    if not ttw__jwt_same([audience], claims):
        raise JWTClaimsError("Invalid audience")


def ttw__jose_subject(claim: str, subject: str | None) -> None:
    if ttw__jwt_kind(claim) != "str":
        raise JWTClaimsError("Subject must be a string.")
    if subject is not None and ttw__jwt_plain(claim) != subject:
        raise JWTClaimsError("Invalid subject")


def ttw__jose_access(claim: str, access_token: str | None, algorithm: str) -> None:
    if access_token is None or access_token == "":
        raise JWTClaimsError("No access_token provided to compare against at_hash claim.")
    if algorithm[2:] not in ["256", "384", "512"] or algorithm[:2] not in ["HS", "RS", "ES"]:
        raise KeyError(algorithm)
    digest: bytes = ttw__native_hash(ttw__jwt_hash(algorithm), access_token.encode("utf-8"))
    if not ttw__jwt_alike(claim, ttw__native_json_of(ttw__jwt_b64(digest[: len(digest) // 2])).ttw__text):
        raise JWTClaimsError("at_hash claim does not match access_token.")


def ttw__jose_claim(payload: str, options: JsonValue | None, needed: list[str], name: str) -> str:
    if name not in needed and not ttw__jwt_option(options, "verify_" + name, True):
        return ""
    return ttw__jwt_get(payload, name, "")


def ttw__jose_times(payload: str, options: JsonValue | None, needed: list[str]) -> None:
    leeway = 0
    if options is not None:
        leeway = ttw__jose_int(ttw__jwt_get(options.ttw__text, "leeway", "0"), "Leeway", "leeway")
    now = ttw__native_now()
    issued = ttw__jose_claim(payload, options, needed, "iat")
    if issued != "":
        ttw__jose_int(issued, "Issued At", "iat")
    before = ttw__jose_claim(payload, options, needed, "nbf")
    if before != "" and ttw__jose_int(before, "Not Before", "nbf") > now + leeway:
        raise JWTClaimsError("The token is not yet valid (nbf)")
    expires = ttw__jose_claim(payload, options, needed, "exp")
    if expires != "" and ttw__jose_int(expires, "Expiration Time", "exp") < now - leeway:
        raise ExpiredSignatureError("Signature has expired.")


def ttw__jose_issuer(payload: str, options: JsonValue | None, issuer: JsonValue | None, needed: list[str]) -> None:
    if issuer is None:
        return
    if "iss" in needed or ttw__jwt_option(options, "verify_iss", True):
        if not ttw__jwt_same(ttw__jwt_items(issuer.ttw__text), [ttw__jwt_get(payload, "iss", "null")]):
            raise JWTClaimsError("Invalid issuer")


def ttw__jose_claims(
    payload: str,
    options: JsonValue | None,
    audience: JsonValue | None,
    issuer: JsonValue | None,
    subject: str | None,
    access_token: str | None,
    algorithm: str,
) -> None:
    needed = ttw__jose_needed(payload, options)
    wanted = "null"
    if audience is not None:
        wanted = audience.ttw__text
    if wanted != "null" and ttw__jwt_kind(wanted) != "str":
        raise JWTError("audience must be a string or None")
    ttw__jose_times(payload, options, needed)
    heard = ttw__jose_claim(payload, options, needed, "aud")
    if heard != "":
        ttw__jose_audience(heard, wanted)
    ttw__jose_issuer(payload, options, issuer, needed)
    about = ttw__jose_claim(payload, options, needed, "sub")
    if about != "":
        ttw__jose_subject(about, subject)
    token_id = ttw__jose_claim(payload, options, needed, "jti")
    if token_id != "" and ttw__jwt_kind(token_id) != "str":
        raise JWTClaimsError("JWT ID must be a string.")
    hashed = ttw__jose_claim(payload, options, needed, "at_hash")
    if hashed != "":
        ttw__jose_access(hashed, access_token, algorithm)


def ttw__jose_object(raw: bytes, name: str) -> str:
    ok, text = ttw__jwt_json(raw)
    if not ok:
        raise JWTError(f"Invalid {name} string: {text}")
    if ttw__jwt_kind(text) != "dict":
        raise JWTError(f"Invalid {name} string: must be a json object")
    return text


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
    allowed = ttw__json_held('["HS256", "HS384", "HS512"]')
    if algorithms is not None:
        allowed = algorithms.ttw__own_copy()
    signing, body, crypto = ttw__jwt_split(token)
    ok, head = ttw__jwt_segment(signing.partition(".")[0])
    if signing == "" or not ok:
        raise JWTError("Not enough segments")
    header = ttw__jose_object(head, "header")
    ok, raw = ttw__jwt_segment(body)
    if not ok:
        raise JWTError("Invalid payload padding")
    ok, given = ttw__jwt_segment(crypto)
    if not ok:
        raise JWTError("Invalid crypto padding")
    if ttw__jwt_option(options, "verify_signature", True):
        ttw__jose_verify(header, signing, given, key, allowed)
    named = ttw__jwt_get(header, "alg", "")
    if named == "":
        raise KeyError("alg")
    payload = ttw__jose_object(raw, "payload")
    ttw__jose_claims(payload, options, audience, issuer, subject, access_token, ttw__jwt_plain(named))
    return ttw__json_held(payload)
"""

SOURCES = {"jwt_core": CORE, "jwt": PYJWT, "jose": JOSE}
