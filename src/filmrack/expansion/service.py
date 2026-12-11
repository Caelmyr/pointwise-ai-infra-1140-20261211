from filmrack.contracts import demand, name, shape
from filmrack.expansion.contracts import render, tile_bounds, tile_request, tile_value
from filmrack.expansion.decoder import count_tokens, expand
from filmrack.frames.service import stored
from filmrack.ledger.schema import numeric_ref


def trusted(tx, capture, start):
    row = stored(tx, capture, start)
    demand(
        row["issue"] is None, "bad-frame", "Frame cannot supply filter material", 409
    )
    return row


def decode(tx, body):
    capture, start = tile_request(body)
    frame = trusted(tx, capture, start)
    material, provenance = expand(frame)
    return tile_value(capture, frame, material, provenance)


def publish(tx, body):
    capture, start = tile_request(body)
    ref = numeric_ref(start)
    ready = tx.get("tile", capture, ref)
    if ready is not None:
        return ready
    ready = decode(tx, body)
    tx.put("tile", capture, ref, ready)
    tx.record(capture, "published", {"frame": start, "stamp": ready["stamp"]})
    return ready


def available(tx, capture, start):
    return tx.need("tile", capture, numeric_ref(start))


def tile_slice(tx, body):
    shape(body, "capture start first length")
    source, start = tile_request({"capture": body["capture"], "start": body["start"]})
    tile = available(tx, source, start)
    return render(tile, *tile_bounds(tile, body["first"], body["length"]))


def opcode_summary(tx, body):
    source, start = tile_request(body)
    frame = trusted(tx, source, start)
    return {"frame": frame["span"], "expected": frame["width"], **count_tokens(frame)}


def tile_list(tx, body):
    shape(body, "capture")
    capture = name(body["capture"], "capture")
    tx.need("capture", capture, "head")
    rows = tx.list("tile", capture)
    return {
        "capture": capture,
        "material": [
            {
                "frame": tile["frame"],
                "stamp": tile["stamp"],
                "width": tile["width"],
                "ordinal": tile["ordinal"],
            }
            for tile in rows
        ],
    }


def source_trace(tx, body):
    """Locate the raw commands that establish one emitted coefficient."""
    from filmrack.contracts import number

    shape(body, "capture start index")
    capture, start = tile_request({"capture": body["capture"], "start": body["start"]})
    tile = available(tx, capture, start)
    index = number(body["index"], "logical index", tile["width"] - 1)
    return {
        "capture": capture,
        "stamp": tile["stamp"],
        "frame": tile["frame"],
        "index": index,
        "byte": int(tile["hex"][2 * index : 2 * index + 2], 16),
        "origin": tile["origin"][index],
    }
