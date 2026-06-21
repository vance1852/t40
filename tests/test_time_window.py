import unittest
from coldchain.models import TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix
from coldchain.scheduler import GreedyScheduler


class TestTimeWindow(unittest.TestCase):
    def _make_data(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="朝阳店", tw_start=360, tw_end=480, unloading_minutes=20),
            "S2": Store(id="S2", name="海淀店", tw_start=840, tw_end=960, unloading_minutes=25),
        }
        vehicles = [
            Vehicle(id="V1", name="冷链1号", supported_zones=[TempZone.CHILLED],
                    capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        ]
        tm = TimeMatrix({("WH", "S1"): 15, ("WH", "S2"): 15, ("S1", "S2"): 10})
        return warehouse, stores, vehicles, tm

    def test_close_stores_distant_windows_not_combined(self):
        warehouse, stores, vehicles, tm = self._make_data()
        orders = [
            Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=3, weight=500, priority=2),
            Order(id="O2", store_id="S2", zone=TempZone.CHILLED, volume=3, weight=500, priority=2),
        ]
        scheduler = GreedyScheduler(warehouse, stores, vehicles, orders, tm)
        plan = scheduler.schedule()

        same_vehicle = False
        for route in plan.routes:
            store_ids = [s.store_id for s in route.stops]
            if "S1" in store_ids and "S2" in store_ids:
                same_vehicle = True
        self.assertFalse(same_vehicle, "距离近但时间窗冲突的门店不应排入同一车")

    def test_late_delivery_detected(self):
        warehouse = stores = vehicles = tm = None
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=600)
        stores = {
            "S1": Store(id="S1", name="早窗店", tw_start=360, tw_end=480, unloading_minutes=20),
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
        for route in plan.routes:
            for stop in route.stops:
                if stop.store_id == "S1":
                    self.assertGreater(stop.late_minutes, 0)


if __name__ == "__main__":
    unittest.main()
