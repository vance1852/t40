import copy
from coldchain.models import (
    TempZone, Route, Stop, Order, Store, Vehicle, Warehouse,
    SchedulePlan, Undeliverable, zones_compatible, all_zones_compatible,
)
from coldchain.loss import calculate_route_loss, calculate_order_loss


class GreedyScheduler:
    def __init__(
        self,
        warehouse: Warehouse,
        stores: dict,
        vehicles: list,
        orders: list,
        time_matrix,
    ):
        self.warehouse = warehouse
        self.stores = stores
        self.vehicles = {v.id: v for v in vehicles}
        self.vehicle_list = vehicles
        self.orders = {o.id: o for o in orders}
        self.order_list = orders
        self.tm = time_matrix

    def schedule(self) -> SchedulePlan:
        sorted_orders = sorted(
            self.order_list,
            key=lambda o: (o.priority, self.stores[o.store_id].tw_end),
        )

        routes: dict[str, Route] = {}
        used_vehicles: set[str] = set()
        undeliverable: list[Undeliverable] = []
        assigned_orders: set[str] = set()

        for order in sorted_orders:
            store = self.stores[order.store_id]
            best_vid = None
            best_insert = None
            best_score = float("inf")

            for vid, route in routes.items():
                vehicle = self.vehicles[vid]
                result = self._try_insert(order, route, vehicle)
                if result is not None:
                    new_route, score = result
                    if score < best_score:
                        best_score = score
                        best_vid = vid
                        best_insert = new_route

            if best_vid is None:
                for vehicle in self.vehicle_list:
                    if vehicle.id in used_vehicles:
                        continue
                    if order.zone not in vehicle.supported_zones:
                        continue
                    route = Route(vehicle_id=vehicle.id)
                    result = self._try_insert(order, route, vehicle)
                    if result is not None:
                        new_route, score = result
                        if score < best_score:
                            best_score = score
                            best_vid = vehicle.id
                            best_insert = new_route

            if best_vid is not None and best_insert is not None:
                routes[best_vid] = best_insert
                used_vehicles.add(best_vid)
                assigned_orders.add(order.id)
            else:
                reasons = self._diagnose_failure(order)
                undeliverable.append(Undeliverable(order_id=order.id, reason=reasons))

        for vid, route in routes.items():
            vehicle = self.vehicles[vid]
            route.loss = calculate_route_loss(
                route, self.orders, self.stores, self.warehouse, vehicle, self.tm,
            )
            route.explanation = self._build_explanation(route, vehicle)

        self._local_adjust(routes, assigned_orders)

        return SchedulePlan(
            routes=list(routes.values()),
            undeliverable=undeliverable,
            meta={"algorithm": "greedy+local_adjust"},
        )

    def _try_insert(self, order: Order, route: Route, vehicle: Vehicle):
        store = self.stores[order.store_id]

        if order.zone not in vehicle.supported_zones:
            return None

        existing_zones = self._route_zones(route)
        for ez in existing_zones:
            if not zones_compatible(order.zone, ez):
                return None

        if route.total_volume + order.volume > vehicle.capacity:
            return None
        if route.total_weight + order.weight > vehicle.weight_limit:
            return None

        existing_stop_idx = None
        for i, stop in enumerate(route.stops):
            if stop.store_id == order.store_id:
                existing_stop_idx = i
                break

        if existing_stop_idx is not None:
            new_route = copy.deepcopy(route)
            new_route.total_volume += order.volume
            new_route.total_weight += order.weight
            new_route.stops[existing_stop_idx].order_ids.append(order.id)
            if not self._recalc_times(new_route, vehicle):
                return None
            score = self._evaluate(new_route, vehicle)
            return new_route, score

        best_pos = None
        best_new_route = None
        best_pos_score = float("inf")

        for pos in range(len(route.stops) + 1):
            new_route = copy.deepcopy(route)
            new_stop = Stop(store_id=order.store_id, order_ids=[order.id])
            new_route.stops.insert(pos, new_stop)
            new_route.total_volume += order.volume
            new_route.total_weight += order.weight

            if not self._recalc_times(new_route, vehicle):
                continue

            score = self._evaluate(new_route, vehicle)
            if score < best_pos_score:
                best_pos_score = score
                best_pos = pos
                best_new_route = new_route

        if best_new_route is not None:
            return best_new_route, best_pos_score
        return None

    def _recalc_times(self, route: Route, vehicle: Vehicle) -> bool:
        min_depart = self.warehouse.earliest_departure + self.warehouse.loading_minutes

        if not route.stops:
            route.departure_time = min_depart
            route.return_time = min_depart
            route.work_minutes = 0
            return True

        first_store = self.stores[route.stops[0].store_id]
        first_travel = self.tm.get(self.warehouse.id, route.stops[0].store_id)
        needed_depart = first_store.tw_start - first_travel
        route.departure_time = max(min_depart, needed_depart)

        current_loc = self.warehouse.id
        current_time = route.departure_time

        for stop in route.stops:
            store = self.stores[stop.store_id]
            travel = self.tm.get(current_loc, stop.store_id)
            arrival = current_time + travel

            if arrival < store.tw_start:
                arrival = store.tw_start

            stop.planned_arrival = arrival
            stop.late_minutes = max(0, arrival - store.tw_end)

            unload = store.unloading_minutes
            stop.planned_departure = arrival + unload

            current_loc = stop.store_id
            current_time = stop.planned_departure

        return_travel = self.tm.get(current_loc, self.warehouse.id)
        route.return_time = current_time + return_travel
        route.work_minutes = route.return_time - route.departure_time

        if route.work_minutes > vehicle.max_work_minutes:
            return False

        for stop in route.stops:
            store = self.stores[stop.store_id]
            if stop.planned_arrival > store.tw_end + 30:
                return False

        return True

    def _evaluate(self, route: Route, vehicle: Vehicle) -> float:
        loss = calculate_route_loss(
            route, self.orders, self.stores, self.warehouse, vehicle, self.tm,
        )
        late_penalty = sum(s.late_minutes * 5 for s in route.stops)
        return loss + late_penalty

    def _route_zones(self, route: Route) -> set:
        zones = set()
        for stop in route.stops:
            for oid in stop.order_ids:
                if oid in self.orders:
                    zones.add(self.orders[oid].zone)
        return zones

    def _diagnose_failure(self, order: Order) -> str:
        reasons = []
        store = self.stores[order.store_id]

        zone_ok = False
        for v in self.vehicle_list:
            if order.zone in v.supported_zones:
                zone_ok = True
                break
        if not zone_ok:
            reasons.append(f"无车辆支持温区[{order.zone.value}]")

        volume_ok = any(v.capacity >= order.volume for v in self.vehicle_list)
        if not volume_ok:
            reasons.append("所有车辆容量不足")

        weight_ok = any(v.weight_limit >= order.weight for v in self.vehicle_list)
        if not weight_ok:
            reasons.append("所有车辆载重不足")

        if zone_ok:
            compatible_vehicles = [
                v for v in self.vehicle_list if order.zone in v.supported_zones
            ]
            for v in compatible_vehicles:
                depart = self.warehouse.earliest_departure + v.loading_minutes
                travel = self.tm.get(self.warehouse.id, store.id)
                arrival = depart + travel
                if arrival > store.tw_end:
                    reasons.append(
                        f"到店时间({self._fmt(arrival)})超出时间窗({self._fmt(store.tw_end)})"
                    )
                    break

        if not reasons:
            reasons.append("容量/载重/工时约束组合下无法排入")
        return "; ".join(reasons)

    def _build_explanation(self, route: Route, vehicle: Vehicle) -> str:
        if not route.stops:
            return "空路线"

        parts = [f"车辆{vehicle.name}[{vehicle.id}]"]

        zones = self._route_zones(route)
        zone_str = "+".join(sorted(z.value for z in zones))
        parts.append(f"温区:{zone_str}")

        parts.append(f"装载:{route.total_volume:.1f}m³/{vehicle.capacity:.0f}m³")
        parts.append(f"载重:{route.total_weight:.0f}kg/{vehicle.weight_limit:.0f}kg")

        store_names = []
        for stop in route.stops:
            s = self.stores[stop.store_id]
            store_names.append(s.name)
        parts.append(f"路线:{'→'.join(store_names)}")

        parts.append(f"工时:{route.work_minutes}分钟/{vehicle.max_work_minutes}分钟")

        late_stops = [s for s in route.stops if s.late_minutes > 0]
        if late_stops:
            parts.append(f"迟到:{len(late_stops)}站")

        return " | ".join(parts)

    def _local_adjust(self, routes: dict, assigned: set):
        improved = True
        iterations = 0
        max_iter = 10

        while improved and iterations < max_iter:
            improved = False
            iterations += 1

            for vid, route in list(routes.items()):
                if len(route.stops) < 2:
                    continue

                vehicle = self.vehicles[vid]
                best_loss = self._evaluate(route, vehicle)
                best_route = route

                for i in range(len(route.stops)):
                    for j in range(i + 1, len(route.stops)):
                        new_route = copy.deepcopy(route)
                        new_route.stops[i], new_route.stops[j] = (
                            new_route.stops[j],
                            new_route.stops[i],
                        )
                        if self._recalc_times(new_route, vehicle):
                            new_loss = self._evaluate(new_route, vehicle)
                            if new_loss < best_loss - 0.01:
                                best_loss = new_loss
                                best_route = new_route
                                improved = True

                routes[vid] = best_route

    @staticmethod
    def _fmt(minutes: int) -> str:
        h = minutes // 60
        m = minutes % 60
        return f"{h:02d}:{m:02d}"


def reschedule(
    old_plan: SchedulePlan,
    warehouse: Warehouse,
    stores: dict,
    vehicles: list,
    orders: list,
    time_matrix,
    add_orders: list = None,
    cancel_order_ids: list = None,
) -> SchedulePlan:
    add_orders = add_orders or []
    cancel_order_ids = cancel_order_ids or []

    cancel_set = set(cancel_order_ids)

    surviving_routes = []
    affected_vehicles = set()

    for route in old_plan.routes:
        new_stops = []
        for stop in route.stops:
            surviving_oids = [oid for oid in stop.order_ids if oid not in cancel_set]
            if surviving_oids:
                new_stops.append(
                    Stop(
                        store_id=stop.store_id,
                        order_ids=surviving_oids,
                        planned_arrival=stop.planned_arrival,
                        planned_departure=stop.planned_departure,
                        late_minutes=stop.late_minutes,
                    )
                )
            else:
                affected_vehicles.add(route.vehicle_id)

        if any(oid in cancel_set for oid in _all_order_ids(route)):
            affected_vehicles.add(route.vehicle_id)

        if new_stops:
            new_route = Route(
                vehicle_id=route.vehicle_id,
                stops=new_stops,
                total_volume=sum(
                    sum(
                        o.volume
                        for o in orders
                        if o.id in s.order_ids
                    )
                    for s in new_stops
                ),
                total_weight=sum(
                    sum(
                        o.weight
                        for o in orders
                        if o.id in s.order_ids
                    )
                    for s in new_stops
                ),
                departure_time=route.departure_time,
                return_time=route.return_time,
                work_minutes=route.work_minutes,
                loss=0.0,
                explanation="",
                affected=route.vehicle_id in affected_vehicles,
            )
            surviving_routes.append(new_route)
        else:
            affected_vehicles.add(route.vehicle_id)

    order_dict = {o.id: o for o in orders}
    vehicle_dict = {v.id: v for v in vehicles}

    for route in surviving_routes:
        vehicle = vehicle_dict[route.vehicle_id]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, [], time_matrix)
        scheduler._recalc_times(route, vehicle)
        route.loss = calculate_route_loss(
            route, order_dict, stores, warehouse, vehicle, time_matrix,
        )

    surviving_order_ids = set()
    for route in surviving_routes:
        for stop in route.stops:
            surviving_order_ids.update(stop.order_ids)

    surviving_order_ids -= cancel_set

    new_add_orders = [o for o in add_orders if o.id not in surviving_order_ids]

    if new_add_orders:
        used_vids = {r.vehicle_id for r in surviving_routes}
        remaining_vehicles = [v for v in vehicles if v.id not in used_vids]

        existing_orders = [order_dict[oid] for oid in surviving_order_ids if oid in order_dict]
        scheduler = GreedyScheduler(
            warehouse, stores, remaining_vehicles, new_add_orders, time_matrix,
        )
        new_plan = scheduler.schedule()

        for route in new_plan.routes:
            route.affected = True
            affected_vehicles.add(route.vehicle_id)

        surviving_routes.extend(new_plan.routes)

        for ud in new_plan.undeliverable:
            pass

    for route in surviving_routes:
        vehicle = vehicle_dict[route.vehicle_id]
        route.affected = route.vehicle_id in affected_vehicles
        route.explanation = _rebuild_explanation(route, vehicle, stores, order_dict)

    old_undeliverable_ids = {u.order_id for u in old_plan.undeliverable}
    retry_orders = [
        order_dict[oid] for oid in old_undeliverable_ids - cancel_set
        if oid in order_dict
    ]

    if retry_orders:
        used_vids = {r.vehicle_id for r in surviving_routes}
        remaining_vehicles = [v for v in vehicles if v.id not in used_vids]
        if remaining_vehicles:
            scheduler = GreedyScheduler(
                warehouse, stores, remaining_vehicles, retry_orders, time_matrix,
            )
            retry_plan = scheduler.schedule()
            for route in retry_plan.routes:
                route.affected = True
            surviving_routes.extend(retry_plan.routes)

    final_undeliverable = _compute_undeliverable(
        surviving_routes, add_orders + [o for o in orders if o.id not in cancel_set],
        cancel_set,
    )

    return SchedulePlan(
        routes=surviving_routes,
        undeliverable=final_undeliverable,
        meta={"algorithm": "reschedule", "affected_vehicles": sorted(affected_vehicles)},
    )


def _all_order_ids(route: Route) -> list:
    ids = []
    for stop in route.stops:
        ids.extend(stop.order_ids)
    return ids


def _rebuild_explanation(route, vehicle, stores, orders):
    if not route.stops:
        return "空路线"
    parts = [f"车辆{vehicle.name}[{vehicle.id}]"]
    if route.affected:
        parts.append("(重排受影响)")
    zone_str = "+".join(
        sorted(set(
            orders[oid].zone.value
            for stop in route.stops
            for oid in stop.order_ids
            if oid in orders
        ))
    )
    parts.append(f"温区:{zone_str}")
    parts.append(f"装载:{route.total_volume:.1f}m³/{vehicle.capacity:.0f}m³")
    parts.append(f"载重:{route.total_weight:.0f}kg/{vehicle.weight_limit:.0f}kg")
    store_names = [stores[s.store_id].name for s in route.stops]
    parts.append(f"路线:{'→'.join(store_names)}")
    parts.append(f"工时:{route.work_minutes}分钟/{vehicle.max_work_minutes}分钟")
    return " | ".join(parts)


def _compute_undeliverable(routes, all_orders, cancel_set):
    delivered = set()
    for route in routes:
        for stop in route.stops:
            delivered.update(stop.order_ids)

    undeliverable = []
    for o in all_orders:
        if o.id not in delivered and o.id not in cancel_set:
            undeliverable.append(Undeliverable(order_id=o.id, reason="重排后仍无法配送"))
    return undeliverable
