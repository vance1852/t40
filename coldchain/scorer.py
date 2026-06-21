from coldchain.models import SchedulePlan, ScoreBreakdown


def score_plan(
    plan: SchedulePlan,
    orders: dict,
    stores: dict,
    warehouse,
    vehicles: dict,
    time_matrix,
) -> ScoreBreakdown:
    from coldchain.loss import calculate_plan_loss

    total_loss = calculate_plan_loss(plan, orders, stores, warehouse, vehicles, time_matrix)

    total_orders = len(orders)
    delivered_orders = 0
    for route in plan.routes:
        for stop in route.stops:
            delivered_orders += len(stop.order_ids)
    delivery_rate = delivered_orders / total_orders if total_orders > 0 else 0.0

    total_stops = sum(len(r.stops) for r in plan.routes)
    late_stops = sum(
        1 for r in plan.routes for s in r.stops if s.late_minutes > 0
    )
    on_time_rate = (total_stops - late_stops) / total_stops if total_stops > 0 else 1.0

    total_capacity = sum(v.capacity for v in vehicles.values())
    used_capacity = sum(r.total_volume for r in plan.routes)
    capacity_util = used_capacity / total_capacity if total_capacity > 0 else 0.0

    overall = (
        delivery_rate * 40
        + on_time_rate * 30
        + min(capacity_util, 1.0) * 20
        - min(total_loss / 100, 10)
    )
    overall = max(0, min(100, overall))

    return ScoreBreakdown(
        total_loss=total_loss,
        delivery_rate=delivery_rate,
        on_time_rate=on_time_rate,
        capacity_util=capacity_util,
        overall=overall,
    )
