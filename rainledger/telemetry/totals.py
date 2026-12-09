"""Read recorded counter windows without inventing intermediate samples."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CounterBounds:
    station: str
    start: int
    end: int
    reports: int
    min_tips: int | None
    max_tips: int | None

    def public(self):
        return {'bounds': self.station, 'start': self.start, 'end': self.end,
                'reports': self.reports, 'min_tips': self.min_tips, 'max_tips': self.max_tips}


def observed_bounds(store, station, start, end):
    count = 0
    low = high = None
    for packet in store.starting(station, start, end):
        if packet.end != end:
            continue
        if count == 0:
            low = high = packet.tips
        else:
            low, high = min(low, packet.tips), max(high, packet.tips)
        count += 1
    return CounterBounds(station, start, end, count, low, high)
