import unittest
from coldchain.models import TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix
from coldchain.scheduler import GreedyScheduler


def _make_data():
    warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
    stores = {
        "S1": Store(id="S1", name="店1", tw_start=360, tw_end=480, unloading_minutes=20),
        "S2": Store(id="S2", name="店2", tw_start=500, tw_end=660, unloading_minutes=20),
        "S3": Store(id="S3", name="店3", tw_start=700, tw_end=900, unloading_minutes=20),
    }
    vehicles = [
        Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                capacity=10, weight_limit=2000, max_work_minutes=480, loading_minutes=30),
        Vehicle(id="V2", name="车2", supported_zones=[TempZone.CHILLED],
                capacity=10, weight_limit=2000, max_work_minutes=480, loading_minutes=30),
    ]
    tm = TimeMatrix({
        ("WH", "S1"): 20, ("WH", "S2"): 20, ("WH", "S3"): 20,
        ("S1", "S2"): 15, ("S1", "S3"): 15, ("S2", "S3"): 15,
    })
    return warehouse, stores, vehicles, tm


class TestCapacityConstraint(unittest.TestCase):
    def test_volume_overflow_creates_new_route(self):
        warehouse, stores, vehicles, tm = _make_data()
        orders = [
            Order(id=f"O{i}", store_id="S1", zone=TempZone.CHILLED,
                  volume=8, weight=500, priority=1)
            for i in range(3)
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()
        self.assertEqual(len(plan.routes), 2)

    def test_weight_overflow_creates_new_route(self):
        warehouse, stores, vehicles, tm = _make_data()
        orders = [
            Order(id=f"O{i}", store_id="S1", zone=TempZone.CHILLED,
                  volume=2, weight=1800, priority=1)
            for i in range(3)
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()
        self.assertEqual(len(plan.routes), 2)


class TestWorkHoursConstraint(unittest.TestCase):
    def test_max_work_minutes_respected(self):
        warehouse, stores, vehicles, tm = _make_data()
        vehicles[0].max_work_minutes = 120
        vehicles[1].max_work_minutes = 120
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED,
                  volume=1, weight=100, priority=1),
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED,
                  volume=1, weight=100, priority=2),
            Order(id="O3", store_id="S3", zone=TempZone.CHILLED,
                  volume=1, weight=100, priority=3),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()
        for route in plan.routes:
            self.assertLessEqual(route.work_minutes, 120)

    def test_work_hours_causes_undeliverable(self):
        warehouse, stores, vehicles, tm = _make_data()
        vehicles[0].max_work_minutes = 60
        vehicles[1].max_work_minutes = 60
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED,
                  volume=1, weight=100, priority=1),
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED,
                  volume=1, weight=100, priority=1),
            Order(id="O3", store_id="S3", zone=TempZone.CHILLED,
                  volume=1, weight=100, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()
        self.assertTrue(len(plan.undeliverable) > 0)


if __name__ == "__main__":
    unittest.main()
