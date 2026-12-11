from filmrack.capture.contracts import (
    capture_name,
    capture_start,
    progress,
    range_request,
    segment,
)
from filmrack.contracts import demand, mark
from filmrack.frames import Scanner
from filmrack.ledger.schema import numeric_ref


def begin(tx, body):
    capture = capture_name(body)
    state = tx.get("capture", capture, "head")
    if state is None:
        state = capture_start(capture)
        tx.put("capture", capture, "head", state)
        tx.record(capture, "begun", {})
    return progress(state, Scanner(state["scanner"]).pending())


def feed(tx, body):
    capture, request, offset, data = segment(body)
    head = tx.need("capture", capture, "head")
    fingerprint = mark([offset, data.hex()])
    old = tx.get("transport", capture, request)
    if old is not None:
        demand(
            fingerprint == old["stamp"],
            "retry-changed",
            "Same request ID has different bytes",
            409,
        )
        return old
    demand(not head["sealed"], "sealed", "Capture is sealed", 409)
    scanner = Scanner(head["scanner"])
    demand(
        offset == scanner.cursor,
        "capture-offset",
        f"Next capture byte is {scanner.cursor}",
        409,
    )
    for record in scanner.push(data):
        tx.put("frame", capture, numeric_ref(record["span"][0]), record)
        head["packets"] += 1
        head["trusted"] += record["issue"] is None
    head["scanner"] = scanner.saved()
    tx.put("capture", capture, "head", head)
    tx.put("piece", capture, numeric_ref(offset), {"offset": offset, "hex": data.hex()})
    receipt = dict(
        progress(head, scanner.pending()), request=request, stamp=fingerprint
    )
    tx.put("transport", capture, request, receipt)
    tx.record(capture, "fed", {"offset": offset, "length": len(data)})
    return receipt


def capture_state(tx, body):
    capture = capture_name(body)
    state = tx.need("capture", capture, "head")
    return progress(state, Scanner(state["scanner"]).pending())


def seal(tx, body):
    capture = capture_name(body)
    state = tx.need("capture", capture, "head")
    scanner = Scanner(state["scanner"])
    pending = scanner.pending()
    if not state["sealed"]:
        if pending:
            tx.put("frame", capture, numeric_ref(pending["span"][0]), pending)
            state["packets"] += 1
        state["sealed"] = True
        tx.put("capture", capture, "head", state)
        tx.record(capture, "sealed", {"offset": scanner.cursor})
    return progress(state, pending)


def raw_range(tx, body):
    capture, start, length = range_request(body)
    state = tx.need("capture", capture, "head")
    end = start + length
    demand(
        end <= state["scanner"]["cursor"],
        "not-received",
        "Range is beyond received bytes",
        409,
    )
    matches = bytearray()
    for row in tx.overlap_pieces(capture, start, end):
        offset = row["offset"]
        data = bytes.fromhex(row["hex"])
        matches.extend(data[max(0, start - offset) : end - offset])
    return {"capture": capture, "range": [start, end], "hex": matches.hex()}


def transfer_page(tx, body):
    """Return immutable transfer intervals without returning the wire bytes."""
    from filmrack.capture.contracts import page_request, segment_view

    capture, after, limit = page_request(body)
    head = tx.need("capture", capture, "head")
    cursor = numeric_ref(after) if after >= 0 else ""
    rows = tx.list("piece", capture, cursor, limit)
    segments = [segment_view(row) for row in rows]
    end = segments[-1]["span"][1] if segments else None
    return {
        "capture": capture,
        "next": segments[-1]["span"][0] if segments else after,
        "stored_until": head["scanner"]["cursor"],
        "last_end": end,
        "segments": segments,
    }


def feed_receipt(tx, body):
    """Read exactly the receipt created by the given transport operation."""
    from filmrack.contracts import name, shape

    shape(body, "capture request")
    capture = name(body["capture"], "capture")
    request = name(body["request"], "request")
    tx.need("capture", capture, "head")
    return tx.need("transport", capture, request)
