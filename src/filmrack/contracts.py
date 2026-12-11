import hashlib
import json
import re

NAME = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
HEX = re.compile(r"(?:[0-9a-fA-F]{2})*\Z")


class Trouble(Exception):
    def __init__(self, code, detail, status=409):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status = status

    def data(self):
        return {"error": self.code, "detail": self.detail}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def mark(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def demand(condition, error, detail, status=400):
    if not condition:
        raise Trouble(error, detail, status)


def shape(body, keys):
    demand(
        isinstance(body, dict) and set(body) == set(keys.split()),
        "fields",
        f"Expected {keys}",
    )


def name(value, label):
    demand(isinstance(value, str) and NAME.fullmatch(value), "name", f"Invalid {label}")
    return value


def number(value, label, maximum, minimum=0):
    demand(
        type(value) is int and minimum <= value <= maximum,
        "number",
        f"{label} must be from {minimum} through {maximum}",
    )
    return value


def binary(value, limit):
    demand(
        isinstance(value, str) and len(value) <= 2 * limit and HEX.fullmatch(value),
        "hex",
        f"Expected up to {limit} bytes in hexadecimal",
    )
    return bytes.fromhex(value)
