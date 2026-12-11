from filmrack.contracts import binary, demand, mark, name, number, shape
from filmrack.frames.contracts import initial

BLOCK = 32768
MAX_POSITION = 2**31 - 1


def capture_name(body):
    shape(body, "capture")
    return name(body["capture"], "capture")


def capture_start(capture):
    return {
        "capture": capture,
        "sealed": False,
        "packets": 0,
        "trusted": 0,
        "scanner": initial(),
    }


def segment(body):
    shape(body, "capture request offset hex")
    source = name(body["capture"], "capture")
    request = name(body["request"], "request")
    offset = number(body["offset"], "offset", MAX_POSITION)
    data = binary(body["hex"], BLOCK)
    demand(
        bool(data) and offset + len(data) <= MAX_POSITION,
        "segment",
        "Supply a nonempty segment",
    )
    return source, request, offset, data


def progress(state, pending):
    return {
        "capture": state["capture"],
        "sealed": state["sealed"],
        "offset": state["scanner"]["cursor"],
        "packets": state["packets"],
        "trusted": state["trusted"],
        "pending": pending,
    }


def range_request(body):
    shape(body, "capture start length")
    return (
        name(body["capture"], "capture"),
        number(body["start"], "start", MAX_POSITION),
        number(body["length"], "length", BLOCK, 1),
    )


def page_request(body):
    shape(body, "capture after limit")
    capture = name(body["capture"], "capture")
    after = number(body["after"], "after offset", MAX_POSITION, -1)
    limit = number(body["limit"], "page size", 100, 1)
    return capture, after, limit


def segment_view(piece):
    length = len(piece["hex"]) // 2
    start = piece["offset"]
    return {"span": [start, start + length], "stamp": mark([start, piece["hex"]])}
