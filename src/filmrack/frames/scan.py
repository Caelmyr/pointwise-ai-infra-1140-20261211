from filmrack.frames.contracts import (
    ESC,
    FLAG,
    MAX_WIRE,
    inspect_header,
    locate,
    wire_note,
)


class Scanner:
    def __init__(self, saved):
        self.start = saved["start"]
        self.cursor = saved["cursor"]
        self.escape = saved["escape"]
        self.fault = saved["fault"]
        self.raw = bytearray.fromhex(saved["body"])

    def saved(self):
        return {
            "start": self.start,
            "cursor": self.cursor,
            "escape": self.escape,
            "fault": self.fault,
            "body": self.raw.hex(),
        }

    def push(self, part):
        for item in part:
            pos = self.cursor
            self.cursor += 1
            if item == FLAG:
                if self.start is not None and (self.raw or self.fault):
                    yield self.finish(pos)
                self.start = pos
                self.escape = self.fault = None
                self.raw.clear()
            elif self.start is not None and self.fault is None:
                self.append(item, pos)

    def append(self, item, pos):
        if len(self.raw) == MAX_WIRE:
            self.fault = "frame-budget"
            self.raw.clear()
        elif self.escape is not None:
            if item not in (FLAG ^ 0x20, ESC ^ 0x20):
                self.fault = "bad-escape"
            self.escape = None
            self.raw.append(item)
        else:
            self.raw.append(item)
            if item == ESC:
                self.escape = pos

    def finish(self, end):
        if self.fault or self.escape is not None:
            return wire_note(self.start, end + 1, self.fault or "dangling-escape")
        body = bytes(self.unstuff())
        report, issue = inspect_header(body)
        if issue:
            return wire_note(self.start, end + 1, issue)
        report = locate(self.start, self.raw, report)
        return dict(report, span=[self.start, end + 1], issue=None)

    def unstuff(self):
        escaped = False
        for value in self.raw:
            if escaped:
                yield value ^ 0x20
                escaped = False
            elif value == ESC:
                escaped = True
            else:
                yield value

    def pending(self):
        if self.start is None or self.cursor == self.start + 1:
            return None
        return wire_note(self.start, self.cursor, self.fault or "unclosed-frame")
