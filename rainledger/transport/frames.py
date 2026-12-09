"""Frame newline-delimited JSON packets received in arbitrary byte blocks."""
import codecs
from dataclasses import dataclass

from .json_record import DuplicateProperty, InvalidNumber, decode_record


DEFAULT_FRAME_LIMIT = 65536


@dataclass(frozen=True, slots=True)
class Frame:
    line: int
    body: object = None
    error: str | None = None


class FrameReader:
    def __init__(self, limit=DEFAULT_FRAME_LIMIT):
        if limit < 1:
            raise ValueError('frame limit must be positive')
        self._limit = limit
        self._buffer = bytearray()
        self._oversized = False
        self._line = 0
        self._closed = False

    @property
    def line(self):
        return self._line

    def _extend(self, part):
        if self._oversized:
            return
        if len(self._buffer) + len(part) > self._limit:
            self._buffer.clear()
            self._oversized = True
            return
        self._buffer.extend(part)

    def _record(self):
        self._line += 1
        if self._oversized:
            self._oversized = False
            return Frame(self._line, error='record_too_long')
        data = bytes(self._buffer)
        self._buffer.clear()
        if self._line == 1:
            data = data.removeprefix(codecs.BOM_UTF8)
        if not data.strip():
            return None
        try:
            value = decode_record(data)
        except UnicodeDecodeError:
            return Frame(self._line, error='invalid_utf8')
        except DuplicateProperty:
            return Frame(self._line, error='duplicate_property')
        except InvalidNumber:
            return Frame(self._line, error='invalid_number')
        except (ValueError, RecursionError):
            return Frame(self._line, error='invalid_json')
        return Frame(self._line, body=value)

    def feed(self, chunk):
        if self._closed:
            raise ValueError('stream is already closed')
        start = 0
        while True:
            boundary = chunk.find(b'\n', start)
            if boundary == -1:
                self._extend(chunk[start:])
                return
            self._extend(chunk[start:boundary])
            frame = self._record()
            if frame is not None:
                yield frame
            start = boundary + 1

    def finish(self):
        if self._closed:
            return None
        self._closed = True
        if self._buffer or self._oversized:
            return self._record()
        return None


def records(source, block_size, *, limit=DEFAULT_FRAME_LIMIT):
    if block_size < 1:
        raise ValueError('block size must be positive')
    reader = FrameReader(limit)
    while chunk := source.read1(block_size):
        yield from reader.feed(chunk)
    final = reader.finish()
    if final is not None:
        yield final
