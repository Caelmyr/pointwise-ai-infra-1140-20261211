from filmrack.contracts import demand, mark, name, number, shape


def tile_request(body):
    shape(body, "capture start")
    return name(body["capture"], "capture"), number(body["start"], "start", 2**31 - 1)


def tile_value(capture, report, material, lineage):
    data = {
        "capture": capture,
        "ordinal": report["ordinal"],
        "frame": report["span"],
        "width": report["width"],
        "hex": material.hex(),
        "origin": lineage,
    }
    return dict(data, stamp=mark(data))


def command_offsets(frame):
    cursor = frame["command_start"]
    for width in frame["wire_widths"]:
        yield cursor, cursor + width
        cursor += width


def tile_bounds(tile, start, length):
    first = number(start, "logical start", tile["width"])
    count = number(length, "length", tile["width"], 1)
    demand(
        first + count <= tile["width"],
        "tile-range",
        "Logical range exceeds the tile width",
    )
    return first, first + count


def render(tile, first, end):
    return {
        "stamp": tile["stamp"],
        "span": [first, end],
        "hex": tile["hex"][2 * first : 2 * end],
        "origin": tile["origin"][first:end],
    }
