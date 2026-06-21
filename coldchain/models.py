from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class TempZone(str, Enum):
    FROZEN = "frozen"
    CHILLED = "chilled"
    AMBIENT = "ambient"


_COMPATIBLE_PAIRS = {
    frozenset({TempZone.FROZEN, TempZone.CHILLED}),
    frozenset({TempZone.CHILLED, TempZone.AMBIENT}),
}

_ZONE_TEMP = {
    TempZone.FROZEN: -18,
    TempZone.CHILLED: 4,
    TempZone.AMBIENT: 20,
}


def zones_compatible(z1: TempZone, z2: TempZone) -> bool:
    if z1 == z2:
        return True
    return frozenset({z1, z2}) in _COMPATIBLE_PAIRS


def zone_temp_deviation(z1: TempZone, z2: TempZone) -> float:
    return abs(_ZONE_TEMP[z1] - _ZONE_TEMP[z2])


def all_zones_compatible(zones: List[TempZone]) -> bool:
    for i in range(len(zones)):
        for j in range(i + 1, len(zones)):
            if not zones_compatible(zones[i], zones[j]):
                return False
    return True


@dataclass
class Warehouse:
    id: str
    name: str
    loading_minutes: int = 30
    earliest_departure: int = 330


@dataclass
class Store:
    id: str
    name: str
    tw_start: int
    tw_end: int
    unloading_minutes: int = 20


@dataclass
class Vehicle:
    id: str
    name: str
    supported_zones: List[TempZone]
    capacity: float
    weight_limit: float
    max_work_minutes: int = 480
    loading_minutes: int = 30


@dataclass
class Order:
    id: str
    store_id: str
    zone: TempZone
    volume: float
    weight: float
    priority: int = 3


class TimeMatrix:
    def __init__(self, data: Dict[Tuple[str, str], int]):
        self._data = dict(data)

    def get(self, from_id: str, to_id: str) -> int:
        if (from_id, to_id) in self._data:
            return self._data[(from_id, to_id)]
        if (to_id, from_id) in self._data:
            return self._data[(to_id, from_id)]
        raise KeyError(f"No travel time between {from_id} and {to_id}")

    def has(self, from_id: str, to_id: str) -> bool:
        return (from_id, to_id) in self._data or (to_id, from_id) in self._data

    def all_pairs(self) -> Dict[Tuple[str, str], int]:
        return dict(self._data)


@dataclass
class Stop:
    store_id: str
    order_ids: List[str] = field(default_factory=list)
    planned_arrival: int = 0
    planned_departure: int = 0
    late_minutes: int = 0


@dataclass
class Route:
    vehicle_id: str
    stops: List[Stop] = field(default_factory=list)
    total_volume: float = 0.0
    total_weight: float = 0.0
    departure_time: int = 0
    return_time: int = 0
    work_minutes: int = 0
    loss: float = 0.0
    explanation: str = ""
    affected: bool = False


@dataclass
class Undeliverable:
    order_id: str
    reason: str


@dataclass
class SchedulePlan:
    routes: List[Route] = field(default_factory=list)
    undeliverable: List[Undeliverable] = field(default_factory=list)
    meta: Dict = field(default_factory=dict)


@dataclass
class Violation:
    vehicle_id: str
    category: str
    detail: str
    severity: str = "error"


@dataclass
class ScoreBreakdown:
    total_loss: float = 0.0
    delivery_rate: float = 0.0
    on_time_rate: float = 0.0
    capacity_util: float = 0.0
    overall: float = 0.0
