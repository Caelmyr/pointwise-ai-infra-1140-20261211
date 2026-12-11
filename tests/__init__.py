from unittest import TestCase

from filmrack.contracts import Trouble
from filmrack.station import Station
from filmrack.workload import feed, frame


class Lab(TestCase):
    def setUp(self):
        self.station = Station(":memory:")
        self.addCleanup(self.station.close)

    def call(self, action, **body):
        return self.station.dispatch(action, body)

    def fails(self, expected, action, **body):
        with self.assertRaises(Trouble) as issue:
            self.call(action, **body)
        self.assertEqual(issue.exception.code, expected)

    def input(self, tape, capture="film", span=None):
        return feed(self.station.dispatch, capture, tape, span or [len(tape)])

    def declare(self, cells="00060000", gather=True, editor=1):
        return self.call(
            "declare", tray="preview", cells=cells, gather=gather, editor=editor
        )

    def prepare(self, values=(6, 6, 8), capture="film"):
        tape = frame(values)
        self.input(tape, capture=capture)
        return self.call("publish", capture=capture, start=0)

    def mount(self, reader="gpu", capture="film"):
        return self.call(
            "mount", tray="preview", reader=reader, capture=capture, start=0
        )

    def pull(self, offset, length, request="first", reader="gpu"):
        return self.call(
            "pull",
            tray="preview",
            reader=reader,
            offset=offset,
            length=length,
            request=request,
        )
