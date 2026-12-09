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


def chain_rank(identifiers):
    """Canonical ordering for a complete contiguous chain.

    Finer readbacks (more segments) are preferred because they are the
    meter-given intermediate readings; ties break on the identifier tuple so
    that the citation never depends on packet arrival order.
    """
    return (-len(identifiers), identifiers)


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


class CoverageService:
    """Resolve a shift window to the complete contiguous readbacks that prove it.

    A certification is a chain of raw packets whose half-open minute ranges
    tile ``[start, end)`` exactly: every packet starts where the previous one
    ends, the first starts at ``start`` and the last ends at ``end``.  No
    reading is split or apportioned.  When every complete chain reports the
    same total the evidence is agreed; chains with different totals mean the
    primary/backup readbacks contradict each other.
    """

    def __init__(self, store):
        self._store = store

    def station_revision(self, station):
        return self._store.station_revision(station)

    def inspect(self, station, start, end):
        if not 0 <= start < end:
            raise ValueError('coverage requires a nonempty minute range')
        totals = self.chain_totals(station, start, end)
        if not totals:
            return Coverage(EvidenceStatus.INCOMPLETE)
        if len(totals) > 1:
            return Coverage(EvidenceStatus.DISPUTED)
        total = next(iter(totals))
        return Coverage(EvidenceStatus.AGREED, total, totals[total])

    def chain_totals(self, station, start, end):
        """Map each achievable chain total to its canonical identifier chain.

        The result is a pure function of the retained packet set: packet
        insertion order cannot change which chains exist or which one is
        cited.  The dynamic program keeps, for every position and suffix
        total, the best-ranked suffix chain; ranks compose along a fixed
        prefix, so the retained chains are exactly the canonical ones.
        """
        outgoing = {}
        positions = {start}
        pending = [start]
        while pending:
            position = pending.pop()
            if position in outgoing:
                continue
            edges = []
            for packet in self._store.packets_at_start(station, position):
                # A chain may never run past the requested window.
                if packet.end <= end:
                    edges.append(packet)
                    if packet.end not in positions:
                        positions.add(packet.end)
                        pending.append(packet.end)
            edges.sort(key=lambda packet: (packet.end, packet.identifier))
            outgoing[position] = edges

        # dp[position][suffix_total] = canonical id chain from position to end.
        dp = {end: {0: ()}}
        for position in sorted(positions, reverse=True):
            if position == end:
                continue
            best = {}
            for packet in outgoing.get(position, ()):
                suffix = dp.get(packet.end)
                if not suffix:
                    continue
                for suffix_total, suffix_ids in suffix.items():
                    total = packet.tips + suffix_total
                    identifiers = (packet.identifier,) + suffix_ids
                    current = best.get(total)
                    if current is None or chain_rank(identifiers) < chain_rank(current):
                        best[total] = identifiers
            dp[position] = best
        return dp.get(start, {})

    def verify_row(self, row):
        """Confirm a quoted row from the records it cites and current evidence.

        The quoted chain must still tile the row window and sum to the quoted
        amount, and no complete certification for the window may now disagree
        with that amount.  Adding consistent readbacks (even a finer or
        coarser equivalent chain) keeps the ticket valid.
        """
        packets = []
        for identifier in row.packets:
            packet = self._store.packet(row.station, identifier)
            if packet is None:
                return False
            packets.append(packet)
        if not covers_interval(packets, row.station, row.start, row.end):
            return False
        if sum(packet.tips for packet in packets) != row.tips:
            return False
        coverage = self.inspect(row.station, row.start, row.end)
        return coverage.status == EvidenceStatus.AGREED and coverage.tips == row.tips
