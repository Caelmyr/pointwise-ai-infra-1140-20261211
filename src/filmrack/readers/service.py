from filmrack.contracts import demand, name, number, shape
from filmrack.expansion.service import available
from filmrack.mapping.contracts import ranges
from filmrack.mapping.service import live_mount
from filmrack.readers.contracts import (
    completion,
    contiguous_runs,
    exact_retry,
    pull_request,
    read_range,
    read_ticket,
)
from filmrack.trays.service import live_cells


def progress(tx, tray, reader):
    plan = live_mount(tx, tray, reader)
    state = completion(plan, tx.get("reader", tray, reader))
    return plan, state


def pull(tx, body):
    tray, reader, request, offset, length = pull_request(body)
    previous = tx.get("pull", tray, request)
    if previous is not None:
        return exact_retry(previous, reader, offset, offset + length)
    plan, state = progress(tx, tray, reader)
    end, slots = read_range(plan, offset, length)
    indices = set(range(offset, end))
    done = set(state["done"])
    demand(
        not done & indices,
        "already-read",
        "Read overlaps a range already delivered",
        409,
    )
    physical = bytes.fromhex(live_cells(tx, tray)["cells"])
    intervals = ranges(slots)
    values = b"".join(physical[first:last] for first, last in intervals)
    tile = available(tx, plan["capture"], plan["frame"][0])
    note = read_ticket(
        plan, request, offset, end, values, slots, tile["origin"][offset:end], intervals
    )
    state["done"] = sorted(done | indices)
    tx.put("reader", tray, reader, state)
    tx.put("pull", tray, request, note)
    tx.record(
        tray, "read", {"reader": reader, "span": note["range"], "stamp": note["stamp"]}
    )
    return note


def reader_state(tx, body):
    shape(body, "tray reader")
    tray, reader = name(body["tray"], "tray"), name(body["reader"], "reader")
    plan, state = progress(tx, tray, reader)
    done = set(state["done"])
    remains = set(range(plan["width"])) - done
    return {
        "tray": tray,
        "reader": reader,
        "mount": plan["stamp"],
        "done": contiguous_runs(done),
        "pending": contiguous_runs(remains),
        "count": len(remains),
    }


def pull_receipt(tx, body):
    shape(body, "tray request")
    return tx.need("pull", name(body["tray"], "tray"), name(body["request"], "request"))


def pull_page(tx, body):
    shape(body, "tray after limit")
    tray = name(body["tray"], "tray")
    after = body["after"]
    if after != "":
        name(after, "cursor")
    limit = number(body["limit"], "limit", 100, 1)
    rows = tx.list("pull", tray, after=after, limit=limit)
    return {
        "tray": tray,
        "receipts": rows,
        "next": rows[-1]["request"] if rows else after,
    }


def reader_summary(tx, body):
    """Summarize receipts for the mounted filter without rereading the ring."""
    from filmrack.readers.contracts import burst_summary

    shape(body, "tray reader")
    tray = name(body["tray"], "tray")
    reader = name(body["reader"], "reader")
    mount = live_mount(tx, tray, reader)
    receipts = tx.reader_receipts(tray, reader)
    return {
        "tray": tray,
        "reader": reader,
        "mount": mount["stamp"],
        **burst_summary(receipts, mount["width"]),
    }


def read_activity(tx, body):
    """Expose exact delivered and pending byte counts for an existing mount."""
    current = reader_state(tx, body)
    extent = sum(end - start for start, end in current["done"])
    return {
        "mount": current["mount"],
        "delivered": extent,
        "pending": current["count"],
        "completed_ranges": len(current["done"]),
    }
