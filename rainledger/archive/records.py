"""Receipts and read views for recorded minutes and assigned rainfall."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ArchivedShift:
    shift: str
    station: str
    start: int
    end: int
    tips: int
    packets: tuple[str, ...]

    def __post_init__(self):
        if not self.shift or not self.station or not 0 <= self.start < self.end:
            raise ValueError('archive row must name a station and shift and span measured minutes')
        if self.tips < 0 or not self.packets:
            raise ValueError('archive row must include its reading and evidence')

    def window_key(self):
        return self.start, self.end

    def public(self):
        return dict(shift=self.shift, station=self.station, start=self.start,
                    end=self.end, tips=self.tips, packets=list(self.packets))


@dataclass(frozen=True, slots=True)
class Settlement:
    shift: str
    status: str

    def public(self):
        return {'settlement': self.shift, 'status': self.status}


@dataclass(frozen=True, slots=True)
class StationLedger:
    station: str
    rows: tuple[ArchivedShift, ...]

    @property
    def total(self):
        return sum(row.tips for row in self.rows)

    def public(self):
        return {'station': self.station, 'rows': [row.public() for row in self.rows], 'tips': self.total}
