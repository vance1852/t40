from coldchain.models import (
    TempZone, Route, Stop, Order, Store, Vehicle, Warehouse,
    zone_temp_deviation, zones_compatible,
)


class LossConfig:
    TRANSIT_LOSS_RATE = 0.5
    TEMP_DEVIATION_RATE = 0.02
    LATENESS_RATE = 2.0
    WAIT_PENALTY_RATE = 0.3


def calculate_order_loss(
    order: Order,
    store: Store,
    arrival_time: int,
    departure_from_prev: int,
    vehicle_zone: TempZone,
) -> float:
    transit_minutes = arrival_time - departure_from_prev
    transit_hours = max(transit_minutes, 0) / 60.0

    transit_loss = order.volume * LossConfig.TRANSIT_LOSS_RATE * transit_hours

    if order.zone != vehicle_zone:
        dev = zone_temp_deviation(order.zone, vehicle_zone)
        temp_loss = order.volume * LossConfig.TEMP_DEVIATION_RATE * dev
    else:
        temp_loss = 0.0

    late_minutes = max(0, arrival_time - store.tw_end)
    lateness_loss = order.volume * LossConfig.LATENESS_RATE * (late_minutes / 30.0)

    early_minutes = max(0, store.tw_start - arrival_time)
    wait_loss = order.volume * LossConfig.WAIT_PENALTY_RATE * (early_minutes / 60.0)

    return transit_loss + temp_loss + lateness_loss + wait_loss


def calculate_route_loss(
    route: Route,
    orders: dict,
    stores: dict,
    warehouse: Warehouse,
    vehicle: Vehicle,
    time_matrix,
) -> float:
    total_loss = 0.0
    prev_loc = warehouse.id
    prev_departure = route.departure_time

    for stop in route.stops:
        store = stores[stop.store_id]
        travel = time_matrix.get(prev_loc, stop.store_id)
        arrival = prev_departure + travel

        for oid in stop.order_ids:
            order = orders[oid]
            best_zone = _best_vehicle_zone_for_order(order, vehicle)
            loss = calculate_order_loss(
                order, store, arrival, prev_departure, best_zone,
            )
            total_loss += loss

        prev_loc = stop.store_id
        prev_departure = stop.planned_departure

    return total_loss


def _best_vehicle_zone_for_order(order: Order, vehicle: Vehicle) -> TempZone:
    if order.zone in vehicle.supported_zones:
        return order.zone
    for z in vehicle.supported_zones:
        if zones_compatible(order.zone, z):
            return z
    return vehicle.supported_zones[0]


def calculate_plan_loss(
    plan,
    orders: dict,
    stores: dict,
    warehouse: Warehouse,
    vehicles: dict,
    time_matrix,
) -> float:
    total = 0.0
    for route in plan.routes:
        v = vehicles[route.vehicle_id]
        total += calculate_route_loss(route, orders, stores, warehouse, v, time_matrix)
    return total
