from filmrack.contracts import Trouble, demand, name, shape
from filmrack.expansion.service import available
from filmrack.mapping.contracts import (
    matches,
    mount_request,
    mount_value,
    positions,
    reads,
)
from filmrack.trays.service import live_cells, overlay, read_config


def live_mount(tx, tray, reader):
    return tx.need("mount", tray, reader)


def mounts(tx, tray):
    return tx.list("mount", tray)


def pending_cells(tx, tray):
    """Physical cells still backing undelivered bytes of some mount."""
    protected = set()
    for view in mounts(tx, tray):
        reader = view["reader"]
        state = tx.get("reader", tray, reader)
        done = set(state["done"]) if state else set()
        protected.update(
            slot
            for logical, slot in enumerate(view["view"])
            if logical not in done
        )
    return protected


def admissible(config, slots, data, cells):
    slot = config["editor"]
    return slot not in slots or data[slots.index(slot)] == cells[slot]


def blocked_slots(slots, data, cells, protected):
    return sorted(
        slot
        for slot, item in zip(slots, data)
        if slot in protected and cells[slot] != item
    )


def options(config, data, cells, protected=None):
    protected = protected or frozenset()
    width = len(data)
    if width > config["size"]:
        return
    for first in range(config["size"]):
        span = positions(first, width, config["size"])
        direct = first + width <= config["size"]
        if (
            (direct or config["gather"])
            and admissible(config, span, data, cells)
            and not blocked_slots(span, data, cells, protected)
        ):
            yield span


def choose(tx, tray, config, material, cells):
    """Pick the first physically readable mounting with no protected cell."""
    protected = pending_cells(tx, tray)
    first = next(options(config, material, cells, protected), None)
    if first is None:
        raise Trouble("no-layout", "No safe physical mounting fits the filter")
    return first


def mount(tx, body):
    tray, reader, capture, start = mount_request(body)
    config = read_config(tx, tray)
    previous = tx.get("mount", tray, reader)
    if previous is not None:
        return matches(previous, capture, start)
    tile = available(tx, capture, start)
    material = bytes.fromhex(tile["hex"])
    cells = bytes.fromhex(live_cells(tx, tray)["cells"])
    protected = pending_cells(tx, tray)
    slots = choose(tx, tray, config, material, cells)
    demand(
        not blocked_slots(slots, material, cells, protected),
        "cell-busy",
        "Mount would rewrite a cell with undelivered bytes",
        409,
    )
    item = mount_value(config, reader, tile, slots)
    overlay(tx, tray, zip(slots, material))
    tx.put("mount", tray, reader, item)
    tx.record(
        tray, "mounted", {"reader": reader, "stamp": item["stamp"], "view": slots}
    )
    return item


def mounting(tx, body):
    shape(body, "tray reader")
    tray = name(body["tray"], "tray")
    reader = name(body["reader"], "reader")
    return live_mount(tx, tray, reader)


def layouts(tx, body):
    tray, _, capture, start = mount_request(body)
    config = read_config(tx, tray)
    material = bytes.fromhex(available(tx, capture, start)["hex"])
    cells = bytes.fromhex(live_cells(tx, tray)["cells"])
    protected = pending_cells(tx, tray)
    candidates = []
    if len(material) <= config["size"]:
        for first in range(config["size"]):
            slots = positions(first, len(material), config["size"])
            direct = first + len(material) <= config["size"]
            if not (direct or config["gather"]):
                continue
            item = reads(config, slots, material, cells)
            item["gather"] = not direct
            item["blocked"] = blocked_slots(slots, material, cells, protected)
            candidates.append(item)
    return {
        "tray": tray,
        "width": len(material),
        "protected": sorted(protected),
        "candidates": candidates,
    }


def all_views(tx, body):
    shape(body, "tray")
    tray = name(body["tray"], "tray")
    config = read_config(tx, tray)
    return {"tray": tray, "size": config["size"], "views": mounts(tx, tray)}


def occupancy(tx, body):
    """List which live or historical read addresses alias a physical window."""
    from filmrack.mapping.contracts import logical_aliases, query_range

    shape(body, "tray offset length")
    tray = name(body["tray"], "tray")
    config = read_config(tx, tray)
    window = query_range(body, config["size"])
    views = []
    for view in mounts(tx, tray):
        reader = view["reader"]
        state = tx.get("reader", tray, reader)
        completed = set(state["done"]) if state else set()
        aliases = logical_aliases(view["view"], window, completed)
        if aliases:
            views.append({"reader": reader, "stamp": view["stamp"], "aliases": aliases})
    return {
        "tray": tray,
        "span": [window.start, window.stop],
        "views": views,
        "editor_in_range": config["editor"] in window,
    }


def projected_window(tx, body):
    """Return physical bursts for a logical request without consuming it."""
    from filmrack.contracts import number
    from filmrack.mapping.contracts import ranges

    shape(body, "tray reader offset length")
    tray = name(body["tray"], "tray")
    reader = name(body["reader"], "reader")
    view = live_mount(tx, tray, reader)
    offset = number(body["offset"], "logical offset", view["width"] - 1)
    length = number(body["length"], "logical length", view["width"], 1)
    demand(
        offset + length <= view["width"], "reader-range", "Window is outside the mount"
    )
    selected = view["view"][offset : offset + length]
    return {
        "mount": view["stamp"],
        "logical": [offset, offset + length],
        "bursts": ranges(selected),
    }
