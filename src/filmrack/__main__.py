import argparse
import json
import sys
from pathlib import Path

from filmrack.contracts import Trouble, encode
from filmrack.httpd import PreviewHTTP
from filmrack.station import ACTIONS, Station
from filmrack.workload import bench, demo, fuzz


def parser():
    root = argparse.ArgumentParser(prog="filmrack")
    root.add_argument("--db", default="var/preview.sqlite")
    sub = root.add_subparsers(dest="action", required=True)
    for operation in sorted(ACTIONS):
        item = sub.add_parser(operation)
        item.add_argument("body", help="JSON document, @file, or -")
    server = sub.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=23253)
    sub.add_parser("demo")
    perf = sub.add_parser("bench")
    perf.add_argument("--count", type=int, default=200)
    perf.add_argument("--runs", type=int, default=5)
    random = sub.add_parser("fuzz")
    random.add_argument("--seed", type=int, default=39)
    random.add_argument("--rounds", type=int, default=30)
    return root


def document(value):
    if value == "-":
        return json.load(sys.stdin)
    if value.startswith("@"):
        return json.loads(Path(value[1:]).read_text(encoding="utf-8"))
    return json.loads(value)


def main():
    args = parser().parse_args()
    try:
        if args.action == "demo":
            print(encode(demo()))
        elif args.action == "bench":
            print(encode(bench(args.count, args.runs)))
        elif args.action == "fuzz":
            result = fuzz(args.seed, args.rounds)
            print(encode(result))
            return int(result["mismatch"] is not None)
        else:
            station = Station(args.db)
            try:
                if args.action == "serve":
                    with PreviewHTTP(args.host, args.port, station) as server:
                        print(encode({"port": server.server_port}), flush=True)
                        server.serve_forever()
                else:
                    print(encode(station.dispatch(args.action, document(args.body))))
            finally:
                station.close()
    except Trouble as fault:
        print(encode(fault.data()), file=sys.stderr)
        return 2
    except (ValueError, OSError) as fault:
        print(encode({"error": "input", "detail": str(fault)}), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
