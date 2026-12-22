import configparser
import sys
from configparser import ConfigParser

TEXT = """
[DEFAULT]
base_dir = /srv
Debug = no

[server]
host = example.com
port = 8080
timeout = 2.5
enabled = yes
path = %(base_dir)s/www
url = http://%(host)s:%(port)s/
percent = 100%%
multi = line one
    line two

    line three
# a comment
; another comment
name: colon value
Mixed Case = kept lower

[empty]

[client]
retries = 3
debug = on
"""


def main() -> None:
    cfg = ConfigParser()
    cfg.read_string(TEXT)
    print(cfg.sections(), "server" in cfg, "DEFAULT" in cfg, "nope" in cfg, len(cfg))
    print(cfg.get("server", "host"), cfg.getint("server", "port"), cfg.getfloat("server", "timeout"))
    print(cfg.getboolean("server", "enabled"), cfg.getboolean("client", "debug"), cfg.getboolean("server", "debug"))
    print(cfg.get("server", "path"), cfg.get("server", "url"), cfg.get("server", "percent"))
    print(cfg.get("server", "path", raw=True), cfg.get("server", "percent", raw=True))
    print(repr(cfg.get("server", "multi")), cfg.get("server", "name"), cfg.get("server", "MIXED CASE"))
    print(cfg.get("server", "missing", fallback="dflt"), cfg.getint("server", "missing", fallback=7))
    print(cfg.getfloat("nosuch", "x", fallback=1.5), cfg.getboolean("server", "missing", fallback=True))
    print(cfg.has_section("empty"), cfg.has_section("DEFAULT"), cfg.has_option("server", "host"))
    print(cfg.has_option("server", "base_dir"), cfg.has_option("nope", "x"), cfg.has_option("empty", "debug"))
    print(cfg.options("server"), cfg.options("empty"), cfg.defaults())
    print(cfg.items("client"), cfg.items("client", raw=True))
    print(cfg.get("client", "retries", vars={"retries": "9"}), cfg.get("client", "extra", vars={"extra": "x"}))
    server = cfg["server"]
    print(server["host"], server.getint("port"), server.getfloat("timeout"), server.getboolean("enabled"))
    print(server.get("nope"), server.get("nope", "other"), server.getint("nope", 4), "port" in server, len(server))
    for key in cfg["client"]:
        print(key, cfg["client"][key])
    print(cfg["DEFAULT"]["base_dir"], list(cfg["empty"].keys()), list(cfg["empty"].items()))
    cfg.add_section("new")
    cfg.set("new", "key", "value %(key2)s")
    cfg.set("new", "key2", "two")
    cfg.set("DEFAULT", "shared", "yes")
    print(cfg.get("new", "key"), cfg.getboolean("new", "shared"), cfg.remove_option("new", "key2"))
    print(cfg.remove_option("new", "key2"), cfg.remove_section("new"), cfg.remove_section("new"))
    cfg["fresh"] = {"A": "1", "b": "2"}
    print(cfg.sections(), cfg.options("fresh"))
    del cfg["fresh"]
    cfg.write(sys.stdout)
    cfg.write(sys.stdout, space_around_delimiters=False)
    raw = configparser.RawConfigParser()
    raw.read_string("[s]\nv = 50%\nw = %(v)s\n")
    print(raw.get("s", "v"), raw.get("s", "w"))
    print(configparser.ConfigParser().read(["definitely-missing.ini"]))
    seeded = ConfigParser({"Color": "red"})
    seeded.read_string("[a]\nsize = 1\n")
    print(seeded.get("a", "color"), seeded.defaults())
    inline = ConfigParser(inline_comment_prefixes=("#", ";"))
    inline.read_string("[a]\nx = 1 # note\ny = 2;3\nz = 4 ; tail\n")
    print(inline.get("a", "x"), inline.get("a", "y"), inline.get("a", "z"))
    lax = ConfigParser(strict=False)
    lax.read_string("[a]\nx = 1\nx = 2\n[a]\ny = 3\n")
    print(lax.items("a"))
    tight = ConfigParser(empty_lines_in_values=False)
    tight.read_string("[a]\nx = one\n\ny = two\n  more\n")
    print(repr(tight.get("a", "x")), repr(tight.get("a", "y")), tight.options("a"))


if __name__ == "__main__":
    main()
