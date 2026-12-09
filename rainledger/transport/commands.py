"""Decode public command objects without importing application services."""
from dataclasses import dataclass


MAX_MINUTE = 2**53 - 1
MAX_TIPS = 2**31 - 1
MAX_KEY_LENGTH = 96
MAX_SETTLEMENT = 1024


class CommandError(ValueError):
    def __init__(self, code, field):
        self.code = code
        self.field = field
        super().__init__(f'{code}: {field}')


@dataclass(frozen=True, slots=True)
class PacketCommand:
    station: str
    identifier: str
    start: int
    end: int
    tips: int


@dataclass(frozen=True, slots=True)
class QuoteCommand:
    station: str
    shift: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class SettleCommand:
    shifts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReadCommand:
    station: str
    start: int | None
    end: int | None


@dataclass(frozen=True, slots=True)
class StatusCommand:
    station: str


@dataclass(frozen=True, slots=True)
class TraceCommand:
    shift: str


@dataclass(frozen=True, slots=True)
class BoundsCommand:
    station: str
    start: int
    end: int


def key(data, field):
    value = data.get(field)
    if (not isinstance(value, str) or not value.strip() or len(value) > MAX_KEY_LENGTH
            or any(ord(character) < 32 or 0xD800 <= ord(character) <= 0xDFFF for character in value)):
        raise CommandError('invalid_key', field)
    return value


def integer(data, field, maximum):
    value = data.get(field)
    if type(value) is not int or not 0 <= value <= maximum:
        raise CommandError('integer_out_of_range', field)
    return value


def time_range(data):
    start = integer(data, 'start', MAX_MINUTE)
    end = integer(data, 'end', MAX_MINUTE)
    if start >= end:
        raise CommandError('empty_window', 'end')
    return start, end


def packet_command(data):
    start, end = time_range(data)
    return PacketCommand(key(data, 'station'), key(data, 'id'), start, end,
                         integer(data, 'tips', MAX_TIPS))


def quote_command(data):
    start, end = time_range(data)
    return QuoteCommand(key(data, 'station'), key(data, 'shift'), start, end)


def settle_command(data):
    values = data.get('shifts')
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_SETTLEMENT:
        raise CommandError('invalid_batch_size', 'shifts')
    shifts = tuple(key({'shift': value}, 'shift') for value in values)
    return SettleCommand(shifts)


def read_command(data):
    station = key(data, 'station')
    if 'start' in data or 'end' in data:
        start, end = time_range(data)
        return ReadCommand(station, start, end)
    return ReadCommand(station, None, None)


def status_command(data):
    return StatusCommand(key(data, 'station'))


def trace_command(data):
    return TraceCommand(key(data, 'shift'))


def bounds_command(data):
    start, end = time_range(data)
    return BoundsCommand(key(data, 'station'), start, end)


_FIELDS = {
    'packet': frozenset({'op', 'id', 'station', 'start', 'end', 'tips'}),
    'quote': frozenset({'op', 'shift', 'station', 'start', 'end'}),
    'settle': frozenset({'op', 'shifts'}),
    'read': frozenset({'op', 'station', 'start', 'end'}),
    'status': frozenset({'op', 'station'}),
    'trace': frozenset({'op', 'shift'}),
    'bounds': frozenset({'op', 'station', 'start', 'end'}),
}


_DECODERS = {'packet': packet_command, 'quote': quote_command, 'settle': settle_command,
             'read': read_command, 'status': status_command, 'trace': trace_command, 'bounds': bounds_command}


def decode(data):
    if not isinstance(data, dict):
        raise CommandError('expected_object', 'record')
    operation = data.get('op')
    if not isinstance(operation, str) or operation not in _DECODERS:
        raise CommandError('unknown_operation', 'op')
    for field in data:
        if field not in _FIELDS[operation]:
            # Keep the response encodable even when an input key has an unpaired surrogate.
            public_field = field.encode('utf-8', errors='backslashreplace').decode('utf-8')
            raise CommandError('unknown_field', public_field)
    return _DECODERS[operation](data)
