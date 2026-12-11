from filmrack.contracts import demand, name, shape
from filmrack.trays.contracts import (
    cell_report,
    declaration,
    scope,
    tray_name,
    write_request,
)


def declare(tx, body):
    config = declaration(body)
    tray = config["tray"]
    old = tx.get("tray", tray, "config")
    if old is not None:
        demand(
            old == config, "tray-config", "Tray is already configured differently", 409
        )
        return old
    tx.put("tray", tray, "config", config)
    tx.put("cells", tray, "live", {"cells": config["initial"], "write_count": 0})
    tx.record(tray, "declared", {"stamp": config["stamp"]})
    return config


def read_config(tx, tray):
    return tx.need("tray", tray, "config")


def live_cells(tx, tray):
    return tx.need("cells", tray, "live")


def overlay(tx, tray, writes):
    live = live_cells(tx, tray)
    data = bytearray.fromhex(live["cells"])
    changed = []
    for slot, value in writes:
        if data[slot] != value:
            data[slot] = value
            changed.append(slot)
    live["cells"] = data.hex()
    tx.put("cells", tray, "live", live)
    return changed


def edit_guard(tx, tray, slot, old, value):
    """The calibration editor owns its cell, but a cell still backing an
    undelivered mount byte may only keep its current value.
    """
    if value == old:
        return None
    from filmrack.mapping.service import pending_cells

    demand(
        slot not in pending_cells(tx, tray),
        "cell-busy",
        "Editor cell still has undelivered reads; calibration must wait",
        409,
    )
    return None


def edit(tx, body):
    tray, request, value = write_request(body)
    config = read_config(tx, tray)
    old = tx.get("edit", tray, request)
    if old is not None:
        demand(
            value == old["value"],
            "edit-changed",
            "Edit request reuses another byte",
            409,
        )
        return old
    live = live_cells(tx, tray)
    slot = config["editor"]
    before = bytes.fromhex(live["cells"])[slot]
    edit_guard(tx, tray, slot, before, value)
    changed = overlay(tx, tray, [(slot, value)])
    state = live_cells(tx, tray)
    state["write_count"] += 1
    tx.put("cells", tray, "live", state)
    result = {
        "tray": tray,
        "request": request,
        "slot": slot,
        "before": before,
        "value": value,
        "changed": bool(changed),
        "revision": state["write_count"],
    }
    tx.put("edit", tray, request, result)
    tx.record(tray, "edited", result)
    return result


def cells(tx, body):
    tray = tray_name(body)
    return cell_report(read_config(tx, tray), live_cells(tx, tray))


def physical_slice(tx, body):
    shape(body, "tray offset length")
    tray = name(body["tray"], "tray")
    first, end = scope(read_config(tx, tray), body["offset"], body["length"])
    state = live_cells(tx, tray)
    return {
        "tray": tray,
        "span": [first, end],
        "hex": state["cells"][2 * first : 2 * end],
    }


def edit_receipt(tx, body):
    shape(body, "tray request")
    tray = name(body["tray"], "tray")
    return tx.need("edit", tray, name(body["request"], "request"))


def editor_cell(tx, body):
    from filmrack.trays.contracts import editor_view

    tray = tray_name(body)
    return editor_view(read_config(tx, tray), live_cells(tx, tray))


def edit_page(tx, body):
    from filmrack.trays.contracts import page_request

    tray, cursor, limit = page_request(body)
    read_config(tx, tray)
    edits = tx.list("edit", tray, cursor, limit)
    return {
        "tray": tray,
        "edits": edits,
        "next": edits[-1]["request"] if edits else cursor,
    }
