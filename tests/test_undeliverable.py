import unittest
from coldchain.models import TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix
from coldchain.scheduler import GreedyScheduler


class TestUndeliverableReason(unittest.TestCase):
    def test_no_vehicle_for_zone(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=480, unloading_minutes=20),
        }
        vehicles = [
            Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                    capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        ]
        tm = TimeMatrix({("WH", "S1"): 15})
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.FROZEN, volume=3, weight=500, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        self.assertEqual(len(plan.undeliverable), 1)
        self.assertIn("温区", plan.undeliverable[0].reason)

    def test_capacity_insufficient(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=480, unloading_minutes=20),
        }
        vehicles = [
            Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                    capacity=5, weight_limit=200, max_work_minutes=480, loading_minutes=30),
        ]
        tm = TimeMatrix({("WH", "S1"): 15})
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=10, weight=800, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        self.assertEqual(len(plan.undeliverable), 1)
        self.assertTrue(len(plan.undeliverable[0].reason) > 0)

    def test_time_window_impossible(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=600)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=480, unloading_minutes=20),
        }
        vehicles = [
            Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                    capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        ]
        tm = TimeMatrix({("WH", "S1"): 15})
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        self.assertEqual(len(plan.undeliverable), 1)

    def test_zone_incompat_prevents_combining(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=600, unloading_minutes=20),
        }
        vehicles = [
            Vehicle(id="V1", name="车1", supported_zones=[TempZone.FROZEN, TempZone.CHILLED],
                    capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        ]
        tm = TimeMatrix({("WH", "S1"): 15})
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.FROZEN, volume=3, weight=500, priority=1),
            Order(id="O2", store_id="S1", zone=TempZone.AMBIENT, volume=3, weight=500, priority=2),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        self.assertTrue(len(plan.undeliverable) > 0, "冷冻和常温不兼容，应有一单不可配送")


if __name__ == "__main__":
    unittest.main()
