"""Track counter reports by station and starting minute."""
from collections.abc import Iterator
from dataclasses import dataclass


class PacketConflict(ValueError):
    """A retained packet identifier was reused for a different measurement."""


@dataclass(frozen=True, slots=True)
class Packet:
    station: str
    identifier: str
    start: int
    end: int
    tips: int

    def __post_init__(self):
        if not self.station or not self.identifier:
            raise ValueError('packet station and identifier are required')
        if type(self.start) is not int or type(self.end) is not int or self.start < 0 or self.start >= self.end:
            raise ValueError('packet must span a nonempty minute range')
        if type(self.tips) is not int or self.tips < 0:
            raise ValueError('packet tips must be a nonnegative integer')


@dataclass(frozen=True, slots=True)
class StationStats:
    packets: int
    first_minute: int | None
    last_minute: int | None
    revision: int


class StationReports:
    def __init__(self):
        self.by_id = {}
        self.by_start = {}
        self.first_minute = None
        self.last_minute = None
        self.revision = 0

    def add(self, packet):
        existing = self.by_id.get(packet.identifier)
        if existing is not None:
            if existing != packet:
                raise PacketConflict(packet.identifier)
            return False
        self.by_id[packet.identifier] = packet
        self.by_start.setdefault(packet.start, []).append(packet)
        self.first_minute = packet.start if self.first_minute is None else min(self.first_minute, packet.start)
        self.last_minute = packet.end if self.last_minute is None else max(self.last_minute, packet.end)
        self.revision += 1
        return True

    def stats(self):
        return StationStats(len(self.by_id), self.first_minute, self.last_minute, self.revision)

    def candidates(self, start, end):
        return tuple(packet for packet in self.by_start.get(start, ()) if packet.end <= end)

    def edges_from(self, position):
        """All retained packets whose inclusive minute starts at ``position``.

        The returned order follows insertion; callers that need a stable
        citation sort the result themselves.
        """
        return tuple(self.by_start.get(position, ()))


class ObservationStore:
    def __init__(self):
        self._stations = {}

    def add(self, packet):
        station = self._stations.get(packet.station)
        if station is None:
            station = StationReports()
            self._stations[packet.station] = station
        return station.add(packet)

    def stats(self, station):
        reports = self._stations.get(station)
        return reports.stats() if reports is not None else StationStats(0, None, None, 0)

    def station_revision(self, station):
        reports = self._stations.get(station)
        return 0 if reports is None else reports.revision

    def starting(self, station, start, end):
        reports = self._stations.get(station)
        return () if reports is None else reports.candidates(start, end)

    def packets_at_start(self, station, position):
        reports = self._stations.get(station)
        return () if reports is None else reports.edges_from(position)

    def packet(self, station, identifier):
        reports = self._stations.get(station)
        return None if reports is None else reports.by_id.get(identifier)

    def observations(self, station) -> Iterator[Packet]:
        reports = self._stations.get(station)
        if reports is not None:
            yield from reports.by_id.values()
