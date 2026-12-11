"""Helpers for scripts/verify.sh: build feed bodies and assert receipts.

Runs with ``python3 -I`` so the fixture directory can never shadow stdlib
modules through a planted ``json.py``.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def fixture_body(name, **overrides):
    data = json.loads((ROOT / "fixtures" / name).read_text(encoding="utf-8"))
    data.update(overrides)
    return json.dumps(data)


def split_feed(name, cut):
    tape = json.loads((ROOT / "fixtures" / name).read_text(encoding="utf-8"))["hex"]
    head = json.dumps(
        {
            "capture": "film",
            "request": "head",
            "offset": 0,
            "hex": tape[: 2 * cut],
        }
    )
    tail = json.dumps(
        {
            "capture": "film",
            "request": "tail",
            "offset": cut,
            "hex": tape[2 * cut :],
        }
    )
    return head, tail


def expect(kind, payload):
    data = json.loads(payload)
    if kind == "escape-tile":
        assert data["hex"] == "7e7e7e", data
        assert data["frame"] == [0, 18], data
        assert data["origin"][0] == {"wire": [9, 12], "literal": [9, 12]}
        assert data["origin"][1] == {"wire": [12, 15], "literal": [9, 12]}
        print("escape tile provenance ok")
    elif kind == "repeat-tile":
        assert data["hex"] == "060606", data
        assert [origin["literal"] for origin in data["origin"]] == [[8, 10]] * 3
        print("repeat tile ok: 060606 with shared literal origin")
    elif kind == "direct-mount":
        assert data["view"] == [0, 1, 2] and data["engine"] == "direct", data
        print("direct mount shares editor cell 1")
    elif kind == "wrapped-mount":
        assert data["view"] == [2, 3, 0], data
        assert data["intervals"] == [[2, 4], [0, 1]], data
        print("gather mount bypasses editor cell 1")
    elif kind == "one-byte":
        assert data["hex"] == "06", data
        print("middle byte delivered before calibration")
    elif kind == "replayed-ticket":
        assert data["hex"] == "06", data
        print("old ticket keeps its original byte after calibration")
    elif kind == "http-ticket":
        assert data["hex"] == "06", data
        assert data["range"] == [1, 2], data
        print("HTTP pull receipt ok")
    else:
        raise SystemExit(f"unknown assertion {kind}")


def main():
    command, *args = sys.argv[1:]
    if command == "body":
        name, *pairs = args
        overrides = dict(zip(pairs[0::2], pairs[1::2]))
        print(fixture_body(name, **overrides))
    elif command == "split":
        name = args[0]
        cut = int(args[1])
        head, tail = split_feed(name, cut)
        print(head)
        print(tail)
    elif command == "escape-cut":
        tape = json.loads(
            (ROOT / "fixtures" / "escape-feed.json").read_text(encoding="utf-8")
        )["hex"]
        print(tape.find("7d") // 2)
    elif command == "expect":
        expect(args[0], args[1])
    else:
        raise SystemExit(f"unknown command {command}")


if __name__ == "__main__":
    main()
