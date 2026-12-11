from filmrack.contracts import demand, mark, name, number, shape


def pull_request(body):
    shape(body, "tray reader request offset length")
    return (
        name(body["tray"], "tray"),
        name(body["reader"], "reader"),
        name(body["request"], "request"),
        number(body["offset"], "offset", 512),
        number(body["length"], "length", 512, 1),
    )


def read_range(mount, offset, length):
    end = offset + length
    demand(
        end <= mount["width"],
        "reader-range",
        "Read exceeds the mounted filter width",
        409,
    )
    return end, mount["view"][offset:end]


def completion(mount, old):
    return {
        "reader": mount["reader"],
        "mount": mount["stamp"],
        "done": old["done"] if old else [],
    }


def read_ticket(mount, request, offset, end, values, positions, origins, intervals):
    payload = {
        "tray": mount["tray"],
        "reader": mount["reader"],
        "mount": mount["stamp"],
        "request": request,
        "range": [offset, end],
        "hex": bytes(values).hex(),
        "slots": positions,
        "origin": origins,
        "bursts": intervals,
        "accumulator": sum(values),
    }
    return dict(payload, stamp=mark(payload))


def exact_retry(ticket, reader, offset, end):
    demand(
        ticket["reader"] == reader and ticket["range"] == [offset, end],
        "pull-changed",
        "Request already used under another read",
        409,
    )
    return ticket


def contiguous_runs(indices):
    finish = []
    for index in sorted(indices):
        if finish and finish[-1][1] == index:
            finish[-1][1] += 1
        else:
            finish.append([index, index + 1])
    return finish


def burst_summary(receipts, width):
    requests = [note["request"] for note in receipts]
    intervals = [note["range"] for note in receipts]
    count = sum(end - start for start, end in intervals)
    total = sum(note["accumulator"] for note in receipts)
    bursts = sum(len(note["bursts"]) for note in receipts)
    return {
        "requests": requests,
        "bytes": count,
        "bursts": bursts,
        "accumulator": total,
        "complete": count == width,
    }
