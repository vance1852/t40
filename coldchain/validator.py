from coldchain.models import (
    TempZone, Route, Stop, SchedulePlan, Violation, zones_compatible,
)


def validate_plan(
    plan: SchedulePlan,
    warehouse,
    stores: dict,
    vehicles: dict,
    orders: dict,
    time_matrix,
) -> list:
    violations = []

    for route in plan.routes:
        vehicle = vehicles[route.vehicle_id]

        if route.total_volume > vehicle.capacity:
            violations.append(Violation(
                vehicle_id=route.vehicle_id,
                category="capacity",
                detail=f"体积超载: {route.total_volume:.1f}/{vehicle.capacity:.0f}m³",
                severity="error",
            ))

        if route.total_weight > vehicle.weight_limit:
            violations.append(Violation(
                vehicle_id=route.vehicle_id,
                category="weight",
                detail=f"重量超载: {route.total_weight:.0f}/{vehicle.weight_limit:.0f}kg",
                severity="error",
            ))

        route_zones = set()
        for stop in route.stops:
            for oid in stop.order_ids:
                if oid in orders:
                    order = orders[oid]
                    route_zones.add(order.zone)
                    if order.zone not in vehicle.supported_zones:
                        violations.append(Violation(
                            vehicle_id=route.vehicle_id,
                            category="zone_vehicle",
                            detail=f"订单{oid}温区[{order.zone.value}]不在车辆支持列表中",
                            severity="error",
                        ))

        zone_list = list(route_zones)
        for i in range(len(zone_list)):
            for j in range(i + 1, len(zone_list)):
                if not zones_compatible(zone_list[i], zone_list[j]):
                    violations.append(Violation(
                        vehicle_id=route.vehicle_id,
                        category="zone_compat",
                        detail=f"温区不兼容: {zone_list[i].value} vs {zone_list[j].value}",
                        severity="error",
                    ))

        if route.work_minutes > vehicle.max_work_minutes:
            violations.append(Violation(
                vehicle_id=route.vehicle_id,
                category="work_hours",
                detail=f"工时超限: {route.work_minutes}/{vehicle.max_work_minutes}分钟",
                severity="error",
            ))

        prev_loc = warehouse.id
        prev_time = route.departure_time

        for stop in route.stops:
            store = stores[stop.store_id]
            travel = time_matrix.get(prev_loc, stop.store_id)
            expected_arrival = prev_time + travel

            if expected_arrival < store.tw_start:
                expected_arrival = store.tw_start

            if abs(stop.planned_arrival - expected_arrival) > 1:
                violations.append(Violation(
                    vehicle_id=route.vehicle_id,
                    category="timing",
                    detail=f"到店{stop.store_id}时间不一致: 计划{stop.planned_arrival} 计算{expected_arrival}",
                    severity="warning",
                ))

            if stop.planned_arrival > store.tw_end:
                violations.append(Violation(
                    vehicle_id=route.vehicle_id,
                    category="time_window",
                    detail=f"到店{store.name}迟到{stop.late_minutes}分钟",
                    severity="warning",
                ))

            expected_departure = stop.planned_arrival + store.unloading_minutes
            if abs(stop.planned_departure - expected_departure) > 1:
                violations.append(Violation(
                    vehicle_id=route.vehicle_id,
                    category="unloading",
                    detail=f"离店{stop.store_id}装卸时间不一致",
                    severity="warning",
                ))

            prev_loc = stop.store_id
            prev_time = stop.planned_departure

        for stop in route.stops:
            seen = set()
            for oid in stop.order_ids:
                if oid in seen:
                    violations.append(Violation(
                        vehicle_id=route.vehicle_id,
                        category="duplicate",
                        detail=f"订单{oid}在同一站点重复",
                        severity="error",
                    ))
                seen.add(oid)

        all_oids = []
        for stop in route.stops:
            all_oids.extend(stop.order_ids)
        if len(all_oids) != len(set(all_oids)):
            violations.append(Violation(
                vehicle_id=route.vehicle_id,
                category="duplicate",
                detail="路线内存在重复订单",
                severity="error",
            ))

    return violations
