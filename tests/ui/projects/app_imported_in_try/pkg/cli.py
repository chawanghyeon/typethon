import argparse
import os

HOST = os.environ.get("API_HOST", "0.0.0.0")
PORT = os.environ.get("API_PORT", "8080")


def start(host=HOST, port=PORT):
    try:
        import uvicorn
        from pkg.server import app

        uvicorn.run("pkg.server:app", host=host, port=int(port))
    except ImportError as e:
        print(f"no {e}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["start", "stop"])
    args = p.parse_args()
    if args.command == "start":
        start()
    else:
        print("stopped")
