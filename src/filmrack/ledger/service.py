from filmrack.contracts import name, number, shape


def timeline(tx, body):
    shape(body, "owner after limit")
    owner = name(body["owner"], "owner")
    after = number(body["after"], "cursor", 2**63 - 1)
    limit = number(body["limit"], "limit", 100, 1)
    result = tx.timeline(owner, after, limit)
    return {
        "owner": owner,
        "next": result[-1]["seq"] if result else after,
        "events": result,
    }


def tally(tx, body):
    shape(body, "owner")
    owner = name(body["owner"], "owner")
    counts = tx.tally(owner)
    return {"owner": owner, "counts": counts, "total": sum(counts.values())}
