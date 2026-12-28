import zlib
from dataclasses import dataclass, replace

from typethon.middle.types import ClassT, Type

POSTGRES = (
    "postgres",
    "postgresql",
    "postgresql+asyncpg",
    "postgresql+pg8000",
    "postgresql+psycopg",
    "postgresql+psycopg2",
    "postgresql+psycopg2cffi",
    "postgresql+py-postgresql",
    "postgresql+pygresql",
)
MYSQL = (
    "mysql",
    "mysql+mysqlconnector",
    "mysql+aiomysql",
    "mysql+asyncmy",
    "mysql+mysqldb",
    "mysql+pymysql",
    "mysql+cymysql",
    "mysql+pyodbc",
)
CLICKHOUSE = ("clickhouse+native", "clickhouse+asynch", "clickhouse+http", "clickhouse", "clickhouses", "clickhousedb")
MAX_LENGTH = 2083
WEB_URL = "server/weburl.h"
NORMAL_FORMS = "text/ucd_normal.h"


@dataclass(frozen=True)
class UrlRule:
    schemes: tuple[str, ...] = ()
    max_length: int | None = None
    multi: bool = False
    host_required: bool = False
    default_host: str | None = None
    default_port: int | None = None
    default_path: str | None = None
    host_text: bool = False

    def spec(self) -> str:
        lines = ["m"] if self.multi else []
        lines += ["h"] if self.host_required else []
        lines += [] if self.max_length is None else [f"x{self.max_length}"]
        lines += [f"s{','.join(self.schemes)}"] if self.schemes else []
        lines += [] if self.default_host is None else [f"H{self.default_host}"]
        lines += [] if self.default_port is None else [f"P{self.default_port}"]
        lines += [] if self.default_path is None else [f"D{self.default_path}"]
        return "\n".join(lines)


WEB = UrlRule(("http", "https"), MAX_LENGTH)
SOCKET = UrlRule(("ws", "wss"), MAX_LENGTH)
BASES: dict[str, UrlRule] = {
    "AnyUrl": UrlRule(),
    "AnyHttpUrl": replace(WEB, max_length=None),
    "HttpUrl": WEB,
    "AnyWebsocketUrl": replace(SOCKET, max_length=None),
    "WebsocketUrl": SOCKET,
    "FileUrl": UrlRule(("file",)),
    "FtpUrl": UrlRule(("ftp",)),
    "PostgresDsn": UrlRule(POSTGRES, multi=True, host_required=True),
    "CockroachDsn": UrlRule(
        ("cockroachdb", "cockroachdb+psycopg2", "cockroachdb+asyncpg"), host_required=True, host_text=True
    ),
    "AmqpDsn": UrlRule(("amqp", "amqps")),
    "RedisDsn": UrlRule(
        ("redis", "rediss"),
        default_host="localhost",
        default_port=6379,
        default_path="/0",
        host_required=True,
        host_text=True,
    ),
    "MongoDsn": UrlRule(("mongodb", "mongodb+srv"), multi=True, default_port=27017),
    "KafkaDsn": UrlRule(("kafka",), default_host="localhost", default_port=9092),
    "NatsDsn": UrlRule(("nats", "tls", "ws", "wss"), multi=True, default_host="localhost", default_port=4222),
    "MySQLDsn": UrlRule(MYSQL, default_port=3306, host_required=True),
    "MariaDBDsn": UrlRule(
        ("mariadb", "mariadb+mariadbconnector", "mariadb+pymysql"), default_port=3306, host_required=True
    ),
    "ClickHouseDsn": UrlRule(CLICKHOUSE, default_host="localhost", default_port=9000),
    "SnowflakeDsn": UrlRule(("snowflake",), host_required=True, host_text=True),
}
CONSTRAINTS = "UrlConstraints"
NAMES = frozenset((*BASES, CONSTRAINTS))
DERIVED: dict[str, tuple[str, UrlRule]] = {}


def derived_name(base: str, rule: UrlRule) -> str:
    if rule == BASES[base]:
        return base
    name = f"${base}_c{zlib.crc32(rule.spec().encode()):08x}"
    DERIVED[name] = (base, rule)
    return name


def base_of(name: str) -> str | None:
    if name in BASES:
        return name
    return DERIVED[name][0] if name in DERIVED else None


def rule_of(name: str) -> UrlRule:
    return BASES[name] if name in BASES else DERIVED[name][1]


def is_url(t: Type) -> bool:
    return isinstance(t, ClassT) and base_of(t.name) is not None
