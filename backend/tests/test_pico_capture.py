from collections import deque

import pytest

from fleet_release.pico_capture import HEADER, SCHEDULE, capture


class FakePico:
    def __init__(self, fault=None):
        self.fault = fault
        self.pending = deque()
        self.commands = []

    def write(self, data):
        self.commands.append(data)
        if data == b"ping\n":
            self.pending.extend((b"fleet timing ", b"benchmark ready\r\n"))
        else:
            late = data == b"burst batched\n"
            rows = [
                f"{time},10000,{12000 if late else 20},1,{12001 if late else 21}\r\n".encode()
                for time in SCHEDULE
            ]
            if self.fault == "short":
                rows.pop()
            elif self.fault == "bad_latency":
                rows[0] = b"0,10000,20,1,42\r\n"
            elif self.fault == "unfinished":
                rows[0] = b"0,10000,,,\r\n"
            self.pending.extend([(HEADER + "\r\n").encode(), *rows, b"end\r\n"])
        return len(data)

    def read_until(self, *, size):
        return self.pending.popleft() if self.pending else b""


def test_capture_saves_three_matched_traces(tmp_path):
    port = FakePico("unfinished")
    output = tmp_path / "capture"
    report = capture(port, output)
    assert port.commands == [b"ping\n", b"burst immediate\n", b"burst batched\n", b"burst immediate\n"]
    assert report["source"] == "pico_usb"
    assert report["baseline"]["unfinished"] == 1
    assert report["candidate"]["late"] == 83
    assert report["recovery_verified"]
    assert len((output / "burst-1-recovery.csv").read_text().splitlines()) == 85
    assert len(list(output.iterdir())) == 4


@pytest.mark.parametrize("fault", ["short", "bad_latency"])
def test_invalid_capture_does_not_publish_partial_results(tmp_path, fault):
    output = tmp_path / "capture"
    with pytest.raises(ValueError):
        capture(FakePico(fault), output)
    assert not output.exists()
