from filmrack.contracts import name, number, shape
from filmrack.ledger.schema import numeric_ref


def stored(tx, capture, start):
    return tx.need("frame", name(capture, "capture"), numeric_ref(start))


def report(tx, body):
    shape(body, "capture start")
    start = number(body["start"], "start", 2**31 - 1)
    return stored(tx, body["capture"], start)


def frame_page(tx, body):
    shape(body, "capture after limit")
    capture = name(body["capture"], "capture")
    tx.need("capture", capture, "head")
    after = number(body["after"], "cursor", 2**31 - 1, -1)
    limit = number(body["limit"], "limit", 100, 1)
    rows = tx.list("frame", capture, numeric_ref(after) if after >= 0 else "", limit)
    next_value = rows[-1]["span"][0] if rows else after
    return {"capture": capture, "next": next_value, "frames": rows}


def summarize(rows):
    found = {}
    trusted = []
    for row in rows:
        issue = row["issue"]
        if issue is None:
            trusted.append(
                {
                    "start": row["span"][0],
                    "end": row["span"][1],
                    "ordinal": row["ordinal"],
                    "width": row["width"],
                }
            )
        else:
            found[issue] = found.get(issue, 0) + 1
    return trusted, found


def frame_summary(tx, body):
    shape(body, "capture")
    capture = name(body["capture"], "capture")
    tx.need("capture", capture, "head")
    rows = tx.list("frame", capture)
    trusted, problems = summarize(rows)
    return {
        "capture": capture,
        "packets": len(rows),
        "trusted": trusted,
        "problems": problems,
    }
