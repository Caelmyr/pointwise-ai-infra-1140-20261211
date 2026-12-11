from filmrack.contracts import demand, mark, name, number, shape


def mount_request(body):
    shape(body, "tray reader capture start")
    return (
        name(body["tray"], "tray"),
        name(body["reader"], "reader"),
        name(body["capture"], "capture"),
        number(body["start"], "start", 2**31 - 1),
    )


def positions(start, width, capacity):
    return [(start + index) % capacity for index in range(width)]


def ranges(slots):
    if not slots:
        return []
    found = [[slots[0], slots[0] + 1]]
    for slot in slots[1:]:
        if slot == found[-1][1]:
            found[-1][1] += 1
        else:
            found.append([slot, slot + 1])
    return found


def mount_value(config, reader, tile, slots):
    segments = ranges(slots)
    payload = {
        "tray": config["tray"],
        "reader": reader,
        "capture": tile["capture"],
        "frame": tile["frame"],
        "tile": tile["stamp"],
        "view": slots,
        "intervals": segments,
        "engine": "direct" if len(segments) == 1 else "gather",
        "width": tile["width"],
    }
    return dict(payload, stamp=mark(payload))


def matches(mount, capture, start):
    demand(
        mount["capture"] == capture and mount["frame"][0] == start,
        "reader-changed",
        "Reader already holds other material",
        409,
    )
    return mount


def reads(cfg, slots, material, cells):
    return {
        "editor_shared": cfg["editor"] in slots,
        "write_cells": sorted(
            slot for slot, item in zip(slots, material) if cells[slot] != item
        ),
        "intervals": ranges(slots),
        "start": slots[0],
    }


def query_range(body, size):
    from filmrack.contracts import shape

    shape(body, "tray offset length")
    offset = number(body["offset"], "physical offset", size - 1)
    length = number(body["length"], "physical length", size, 1)
    demand(offset + length <= size, "range", "Inspection cannot cross the ring tail")
    return range(offset, offset + length)


def logical_aliases(view, physical, done):
    return [
        {"logical": logical, "physical": slot, "delivered": logical in done}
        for logical, slot in enumerate(view)
        if slot in physical
    ]
