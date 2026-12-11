from binascii import crc_hqx
from struct import Struct

FLAG = 0x7E
ESC = 0x7D
MAX_WIRE = 2 * 4096 + 32
HEADER = Struct(">2sBHH")
MAX_WIDTH = 512
MAX_COMMANDS = 4096


def quote(body):
    wire = bytearray((FLAG,))
    for item in body:
        if item in (FLAG, ESC):
            wire.extend((ESC, item ^ 0x20))
        else:
            wire.append(item)
    wire.append(FLAG)
    return bytes(wire)


def tile_frame(ordinal, width, commands):
    """Create the wire packet emitted by a filter writer."""
    body = HEADER.pack(b"FV", 1, ordinal, width) + commands
    return quote(body + crc_hqx(body, 0xFFFF).to_bytes(2, "big"))


def initial():
    return {"start": None, "cursor": 0, "body": "", "escape": None, "fault": None}


def wire_note(start, end, issue):
    return {"span": [start, end], "issue": issue}


def inspect_header(decoded):
    if len(decoded) < HEADER.size + 2:
        return None, "short-frame"
    packet = decoded[:-2]
    if crc_hqx(packet, 0xFFFF) != int.from_bytes(decoded[-2:], "big"):
        return None, "crc"
    magic, version, ordinal, width = HEADER.unpack_from(packet)
    if magic != b"FV" or version != 1:
        return None, "header"
    if not 1 <= width <= MAX_WIDTH:
        return None, "width"
    if len(packet) - HEADER.size > MAX_COMMANDS:
        return None, "command-budget"
    return {
        "ordinal": ordinal,
        "width": width,
        "commands": packet[HEADER.size :].hex(),
    }, None


def command_locations(wire):
    """Each decoded body byte remembers its original wire interval."""
    index = 0
    result = []
    while index < len(wire):
        size = 2 if wire[index] == ESC else 1
        result.append(size)
        index += size
    return result[HEADER.size : -2]


def locate(start, raw, note):
    lengths = command_locations(raw)
    first = start + 1
    index = 0
    for _ in range(HEADER.size):
        index += 2 if raw[index] == ESC else 1
    return dict(note, command_start=first + index, wire_widths=lengths)
