"""Derive station evidence for an indivisible reporting interval."""
from dataclasses import dataclass
from enum import Enum


class EvidenceStatus(str, Enum):
    AGREED = 'agreed'
    INCOMPLETE = 'incomplete'
    DISPUTED = 'disputed'


@dataclass(frozen=True, slots=True)
class Coverage:
    status: EvidenceStatus
    tips: int | None = None
    packets: tuple[str, ...] = ()

    def __post_init__(self):
        if self.status == EvidenceStatus.AGREED:
            if self.tips is None or self.tips < 0 or not self.packets:
                raise ValueError('agreed evidence requires a nonnegative amount and packet identifiers')
        elif self.tips is not None or self.packets:
            raise ValueError('unconfirmed evidence cannot carry a settled amount')


class CoverageService:
    def __init__(self, store):
        self._store = store

    def station_revision(self, station):
        return self._store.station_revision(station)

    def inspect(self, station, start, end):
        if not 0 <= start < end:
            raise ValueError('coverage requires a nonempty minute range')
        for packet in self._store.starting(station, start, end):
            if packet.end == end:
                return Coverage(EvidenceStatus.AGREED, packet.tips, (packet.identifier,))
        return Coverage(EvidenceStatus.INCOMPLETE)


def covers_interval(trace, station, start, end):
    position = start
    for packet in trace:
        if packet.station != station or packet.start != position or packet.end > end:
            return False
        position = packet.end
    return start < end and position == end


def coverage_for_trace(trace, station, start, end):
    packets = tuple(trace)
    if not covers_interval(packets, station, start, end):
        return Coverage(EvidenceStatus.INCOMPLETE)
    return Coverage(EvidenceStatus.AGREED, sum(packet.tips for packet in packets),
                    tuple(packet.identifier for packet in packets))
