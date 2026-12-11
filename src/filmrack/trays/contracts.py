from filmrack.contracts import binary, demand, mark, name, number, shape


def tray_name(body):
    shape(body, "tray")
    return name(body["tray"], "tray")


def declaration(body):
    shape(body, "tray cells editor gather")
    tray = name(body["tray"], "tray")
    cells = binary(body["cells"], 512)
    demand(len(cells) >= 2, "tray-size", "Use at least two physical cells")
    editor = number(body["editor"], "editor cell", len(cells) - 1)
    demand(type(body["gather"]) is bool, "gather", "Gather capability is Boolean")
    summary = {
        "tray": tray,
        "size": len(cells),
        "editor": editor,
        "gather": body["gather"],
        "initial": cells.hex(),
    }
    return dict(summary, stamp=mark(summary))


def write_request(body):
    shape(body, "tray request value")
    return (
        name(body["tray"], "tray"),
        name(body["request"], "request"),
        number(body["value"], "editor byte", 255),
    )


def cell_report(config, live):
    return {
        "tray": config["tray"],
        "editor": config["editor"],
        "config": config["stamp"],
        "gather": config["gather"],
        "cells": live["cells"],
        "write_count": live["write_count"],
    }


def scope(tray, offset, length):
    start = number(offset, "physical offset", tray["size"])
    count = number(length, "length", tray["size"], 1)
    demand(start + count <= tray["size"], "range", "Physical range does not wrap")
    return start, start + count


def page_request(body):
    shape(body, "tray after limit")
    tray = name(body["tray"], "tray")
    cursor = body["after"]
    if cursor != "":
        name(cursor, "cursor")
    limit = number(body["limit"], "page size", 100, 1)
    return tray, cursor, limit


def editor_view(config, live):
    slot = config["editor"]
    data = bytes.fromhex(live["cells"])
    return {
        "tray": config["tray"],
        "slot": slot,
        "value": data[slot],
        "write_count": live["write_count"],
        "first": bytes.fromhex(config["initial"])[slot],
        "config": config["stamp"],
    }
