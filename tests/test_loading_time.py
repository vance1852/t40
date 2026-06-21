import unittest
from coldchain.models import TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix
from coldchain.scheduler import GreedyScheduler


class TestLoadingTime(unittest.TestCase):
    def test_warehouse_loading_included_in_departure(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=45, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=600, unloading_minutes=20),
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
        self.assertEqual(len(plan.routes), 1)
        expected_departure = 330 + 45
        self.assertEqual(plan.routes[0].departure_time, expected_departure)

    def test_store_unloading_reflects_in_departure(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=600, unloading_minutes=35),
            "S2": Store(id="S2", name="店2", tw_start=400, tw_end=700, unloading_minutes=25),
        }
        vehicles = [
            Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                    capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        ]
        tm = TimeMatrix({("WH", "S1"): 15, ("S1", "S2"): 10, ("WH", "S2"): 20})
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=1),
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED, volume=3, weight=500, priority=2),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        for route in plan.routes:
            for stop in route.stops:
                if stop.store_id == "S1":
                    dwell = stop.planned_departure - stop.planned_arrival
                    self.assertEqual(dwell, 35)
                elif stop.store_id == "S2":
                    dwell = stop.planned_departure - stop.planned_arrival
                    self.assertEqual(dwell, 25)


if __name__ == "__main__":
    unittest.main()
