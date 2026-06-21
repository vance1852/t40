import unittest
from coldchain.models import TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix, Route, Stop, SchedulePlan
from coldchain.scheduler import GreedyScheduler, reschedule


def _make_base_data():
    warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
    stores = {
        "S1": Store(id="S1", name="店1", tw_start=360, tw_end=480, unloading_minutes=20),
        "S2": Store(id="S2", name="店2", tw_start=500, tw_end=660, unloading_minutes=20),
        "S3": Store(id="S3", name="店3", tw_start=700, tw_end=900, unloading_minutes=20),
    }
    vehicles = [
        Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        Vehicle(id="V2", name="车2", supported_zones=[TempZone.CHILLED],
                capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
    ]
    tm = TimeMatrix({
        ("WH", "S1"): 20, ("WH", "S2"): 20, ("WH", "S3"): 20,
        ("S1", "S2"): 15, ("S1", "S3"): 15, ("S2", "S3"): 15,
    })
    return warehouse, stores, vehicles, tm


class TestRescheduleAddOrder(unittest.TestCase):
    def test_add_order_uses_remaining_vehicle(self):
        warehouse, stores, vehicles, tm = _make_base_data()
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        add_orders = [
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        new_plan = reschedule(
            plan, warehouse, stores, vehicles, orders, tm,
            add_orders=add_orders,
        )

        all_oids = set()
        for route in new_plan.routes:
            for stop in route.stops:
                all_oids.update(stop.order_ids)
        self.assertIn("O2", all_oids)

    def test_add_order_marks_affected(self):
        warehouse, stores, vehicles, tm = _make_base_data()
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        add_orders = [
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        new_plan = reschedule(
            plan, warehouse, stores, vehicles, orders, tm,
            add_orders=add_orders,
        )

        affected = [r for r in new_plan.routes if r.affected]
        self.assertTrue(len(affected) > 0, "新增订单应标记受影响车辆")


class TestRescheduleCancelOrder(unittest.TestCase):
    def test_cancel_order_removes_from_route(self):
        warehouse, stores, vehicles, tm = _make_base_data()
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED, volume=3, weight=500, priority=2),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        new_plan = reschedule(
            plan, warehouse, stores, vehicles, orders, tm,
            cancel_order_ids=["O2"],
        )

        all_oids = set()
        for route in new_plan.routes:
            for stop in route.stops:
                all_oids.update(stop.order_ids)
        self.assertNotIn("O2", all_oids)

    def test_cancel_marks_affected_vehicle(self):
        warehouse, stores, vehicles, tm = _make_base_data()
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED, volume=3, weight=500, priority=2),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        new_plan = reschedule(
            plan, warehouse, stores, vehicles, orders, tm,
            cancel_order_ids=["O1"],
        )

        affected_vids = [r.vehicle_id for r in new_plan.routes if r.affected]
        self.assertTrue(len(affected_vids) > 0, "取消订单应标记受影响车辆")


class TestRescheduleBoth(unittest.TestCase):
    def test_add_and_cancel(self):
        warehouse, stores, vehicles, tm = _make_base_data()
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        add_orders = [
            Order(id="O3", store_id="S3", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        new_plan = reschedule(
            plan, warehouse, stores, vehicles, orders, tm,
            add_orders=add_orders,
            cancel_order_ids=["O1"],
        )

        all_oids = set()
        for route in new_plan.routes:
            for stop in route.stops:
                all_oids.update(stop.order_ids)
        self.assertNotIn("O1", all_oids)
        self.assertIn("O3", all_oids)


if __name__ == "__main__":
    unittest.main()
