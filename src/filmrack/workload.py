import random
import tracemalloc
from statistics import quantiles
from time import perf_counter

from filmrack.contracts import demand
from filmrack.frames.contracts import tile_frame
from filmrack.station import Station


def frame(values, ordinal=1):
    commands = bytearray()
    for value in values:
        commands.extend((0, value))
    return tile_frame(ordinal, len(values), commands)


def feed(call, capture, tape, widths):
    call("begin", {"capture": capture})
    offset = 0
    for index, width in enumerate(widths):
        if offset == len(tape):
            break
        chunk = tape[offset : offset + width]
        call(
            "feed",
            {
                "capture": capture,
                "request": f"part-{index}",
                "offset": offset,
                "hex": chunk.hex(),
            },
        )
        offset += len(chunk)
    demand(offset == len(tape), "unfinished", "Workload did not receive all bytes")
    return call("seal", {"capture": capture})


def demo():
    station = Station(":memory:")
    call = station.dispatch
    try:
        tape = frame([6, 6, 126])
        capture = feed(call, "film", tape, [3, 2, 32768])
        tile = call("publish", {"capture": "film", "start": 0})
        call(
            "declare",
            {"tray": "preview", "cells": "00060000", "editor": 1, "gather": True},
        )
        mount = call(
            "mount", {"tray": "preview", "reader": "gpu", "capture": "film", "start": 0}
        )
        receipt = call(
            "pull",
            {
                "tray": "preview",
                "reader": "gpu",
                "request": "first",
                "offset": 0,
                "length": 3,
            },
        )
        return {"capture": capture, "tile": tile, "mount": mount, "receipt": receipt}
    finally:
        station.close()


def bench(count, runs):
    demand(
        2 <= count <= 8192 and 2 <= runs <= 20,
        "benchmark",
        "Use 2 to 8192 frames and 2 to 20 runs",
    )
    tape = b"".join(frame([126, 6, 125], i) for i in range(count))
    times = []
    tracemalloc.start()
    try:
        for _ in range(runs):
            station = Station(":memory:")
            try:
                start = perf_counter()
                feed(station.dispatch, "load", tape, [1024] * (1 + len(tape) // 1024))
                times.append(perf_counter() - start)
            finally:
                station.close()
        memory = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    p95 = quantiles(times, n=20, method="inclusive")[18]
    return {
        "frames": count,
        "bytes": len(tape),
        "runs": runs,
        "p95_ms": round(1000 * p95, 3),
        "bytes_per_second": round(len(tape) * runs / sum(times)),
        "peak_bytes": memory,
    }


def signature(tape, widths):
    station = Station(":memory:")
    try:
        capture = feed(station.dispatch, "test", tape, widths)
        page = station.dispatch(
            "frame-page", {"capture": "test", "after": -1, "limit": 20}
        )
        return capture, page
    finally:
        station.close()


def fuzz(seed, rounds):
    demand(1 <= rounds <= 1000, "fuzz", "Use 1 to 1000 rounds")
    generator = random.Random(seed)
    for trial in range(rounds):
        tape = b"".join(frame(bytes((126, 125)) + generator.randbytes(5), i) for i in range(3))
        if trial % 2:
            tape = tape[:8] + b"\x00" + tape[9:]
        sizes = [generator.randint(1, 6) for _ in tape]
        if signature(tape, sizes) != signature(tape, [len(tape)]):
            return {"rounds": rounds, "seed": seed, "mismatch": trial}
    return {"rounds": rounds, "seed": seed, "mismatch": None}
