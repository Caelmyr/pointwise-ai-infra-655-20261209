"""Read the immutable past measurements cited by a posted shift."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CitedReading:
    identifier: str
    start: int
    end: int
    tips: int

    def public(self):
        return {'id': self.identifier, 'start': self.start, 'end': self.end, 'tips': self.tips}


@dataclass(frozen=True, slots=True)
class HandoverTrace:
    shift: str
    station: str | None
    readings: tuple[CitedReading, ...]
    outcome: str

    def public(self):
        return {'trace': self.shift, 'station': self.station, 'outcome': self.outcome,
                'readings': [reading.public() for reading in self.readings]}


def audit_record(shift, posted, fetch):
    if posted is None:
        return HandoverTrace(shift, None, (), 'not_posted')
    position = posted.start
    amount = 0
    readings = []
    for identifier in posted.packets:
        packet = fetch(posted.station, identifier)
        if packet is None:
            return HandoverTrace(shift, posted.station, tuple(readings), 'reading_unavailable')
        readings.append(CitedReading(identifier, packet.start, packet.end, packet.tips))
        if packet.start != position or packet.end > posted.end:
            return HandoverTrace(shift, posted.station, tuple(readings), 'window_mismatch')
        position = packet.end
        amount += packet.tips
    if position != posted.end:
        outcome = 'window_mismatch'
    elif amount != posted.tips:
        outcome = 'amount_mismatch'
    else:
        outcome = 'verified'
    return HandoverTrace(shift, posted.station, tuple(readings), outcome)
