"""Track the readout agreed to when a shift ticket was issued."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Handover:
    shift: str
    station: str
    start: int
    end: int
    tips: int
    packets: tuple[str, ...]

    def __post_init__(self):
        if not self.shift or not self.station or not 0 <= self.start < self.end:
            raise ValueError('handover requires a shift, station and nonempty window')
        if self.tips < 0 or not self.packets:
            raise ValueError('handover requires a nonnegative signed reading and its packets')

    def public(self):
        return dict(shift=self.shift, station=self.station, start=self.start, end=self.end,
                    tips=self.tips, packets=list(self.packets))


@dataclass(frozen=True, slots=True)
class Ticket:
    row: Handover
    issued_revision: int


@dataclass(frozen=True, slots=True)
class QuoteResult:
    shift: str
    evidence: str
    row: Handover | None

    def public(self):
        return {'quote': self.shift, 'row': self.row.public() if self.row is not None else None,
                'evidence': self.evidence}


class TicketBook:
    def __init__(self):
        self._by_shift = {}

    def put(self, row, revision):
        ticket = Ticket(row, revision)
        self._by_shift[row.shift] = ticket
        return ticket

    def get(self, shift):
        return self._by_shift.get(shift)

    def remove(self, shift):
        return self._by_shift.pop(shift, None)
