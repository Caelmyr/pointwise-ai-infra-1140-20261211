from filmrack.contracts import Trouble, demand
from filmrack.expansion.contracts import command_offsets


def legacy_copy(output, origins, distance, count, span):
    """Expand an FV1 backreference without re-reading freshly emitted bytes."""
    picked = output[len(output) - distance :][:count]
    roots = origins[len(origins) - distance :][:count]
    output.extend(picked)
    origins.extend({"wire": span, "literal": root["literal"]} for root in roots)


def overlap_copy(output, origins, distance, count, span):
    """FV1 `01 d k`: look back `distance` bytes on the live output, one byte
    at a time, so bytes emitted by this same command may be referenced again.
    """
    for _ in range(count):
        anchor = len(output) - distance
        value = output[anchor]
        output.append(value)
        origins.append({"wire": span, "literal": origins[anchor]["literal"]})


def token_rows(frame):
    tokens = bytes.fromhex(frame["commands"])
    places = list(command_offsets(frame))
    index = 0
    while index < len(tokens):
        opcode = tokens[index]
        lengths = {0: 2, 1: 3}
        if opcode not in lengths:
            raise Trouble("opcode", f"Unknown tile opcode at {places[index][0]}")
        end = index + lengths[opcode]
        demand(
            end <= len(tokens), "short-command", "Frame ends inside a tile command", 409
        )
        args = tokens[index + 1 : end]
        yield opcode, args, [places[index][0], places[end - 1][1]]
        index = end


def expand(frame, copy=overlap_copy):
    output = bytearray()
    origins = []
    for opcode, args, span in token_rows(frame):
        if opcode == 0:
            output.append(args[0])
            origins.append({"wire": span, "literal": span})
        else:
            distance, count = args
            demand(
                1 <= distance <= len(output) and count > 0,
                "invalid-copy",
                "Copy must name a previously emitted byte",
                409,
            )
            demand(
                len(output) + count <= frame["width"],
                "tile-width",
                "Copy exceeds tile width",
                409,
            )
            copy(output, origins, distance, count, span)
        demand(
            len(output) <= frame["width"],
            "tile-width",
            "Tile output exceeds width",
            409,
        )
    demand(
        len(output) == frame["width"],
        "tile-width",
        "Tile output does not match width",
        409,
    )
    return bytes(output), origins


def count_tokens(frame):
    tally = {"literals": 0, "copy_commands": 0, "declared_output": 0}
    for opcode, args, _ in token_rows(frame):
        tally["literals"] += opcode == 0
        tally["copy_commands"] += opcode == 1
        tally["declared_output"] += 1 if opcode == 0 else args[1]
    return tally
