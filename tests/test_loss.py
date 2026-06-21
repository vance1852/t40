import unittest
from coldchain.models import TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix
from coldchain.loss import calculate_order_loss, calculate_route_loss, LossConfig


class TestLossCalculation(unittest.TestCase):
    def _make_data(self):
        warehouse = Warehouse(id="WH", name="仓", loading_minutes=30, earliest_departure=330)
        stores = {
            "S1": Store(id="S1", name="店1", tw_start=360, tw_end=480, unloading_minutes=20),
        }
        vehicles = [
            Vehicle(id="V1", name="车1", supported_zones=[TempZone.CHILLED],
                    capacity=20, weight_limit=5000, max_work_minutes=480, loading_minutes=30),
        ]
        return warehouse, stores, vehicles

    def test_transit_loss_increases_with_time(self):
        order = Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=5, weight=500)
        store = Store(id="S1", name="店", tw_start=0, tw_end=9999, unloading_minutes=20)

        loss_short = calculate_order_loss(order, store, arrival_time=60, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)
        loss_long = calculate_order_loss(order, store, arrival_time=180, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)

        self.assertGreater(loss_long, loss_short)

    def test_temp_deviation_increases_loss(self):
        order = Order(id="O1", store_id="S1", zone=TempZone.AMBIENT, volume=5, weight=500)
        store = Store(id="S1", name="店", tw_start=0, tw_end=9999, unloading_minutes=20)

        loss_match = calculate_order_loss(order, store, arrival_time=60, departure_from_prev=0, vehicle_zone=TempZone.AMBIENT)
        loss_deviation = calculate_order_loss(order, store, arrival_time=60, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)

        self.assertGreater(loss_deviation, loss_match)

    def test_lateness_increases_loss(self):
        order = Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=5, weight=500)
        store = Store(id="S1", name="店", tw_start=0, tw_end=60, unloading_minutes=20)

        loss_on_time = calculate_order_loss(order, store, arrival_time=55, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)
        loss_late = calculate_order_loss(order, store, arrival_time=120, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)

        self.assertGreater(loss_late, loss_on_time)

    def test_zero_loss_no_transit(self):
        order = Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=5, weight=500)
        store = Store(id="S1", name="店", tw_start=0, tw_end=9999, unloading_minutes=20)

        loss = calculate_order_loss(order, store, arrival_time=0, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)
        self.assertEqual(loss, 0.0)

    def test_loss_scales_with_volume(self):
        store = Store(id="S1", name="店", tw_start=0, tw_end=60, unloading_minutes=20)
        order_small = Order(id="O1", store_id="S1", zone=TempZone.CHILLED, volume=1, weight=100)
        order_big = Order(id="O2", store_id="S1", zone=TempZone.CHILLED, volume=10, weight=1000)

        loss_small = calculate_order_loss(order_small, store, arrival_time=90, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)
        loss_big = calculate_order_loss(order_big, store, arrival_time=90, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)

        self.assertGreater(loss_big, loss_small)

    def test_frozen_in_chilled_vehicle_has_deviation(self):
        order = Order(id="O1", store_id="S1", zone=TempZone.FROZEN, volume=5, weight=500)
        store = Store(id="S1", name="店", tw_start=0, tw_end=9999, unloading_minutes=20)

        loss_match = calculate_order_loss(order, store, arrival_time=60, departure_from_prev=0, vehicle_zone=TempZone.FROZEN)
        loss_dev = calculate_order_loss(order, store, arrival_time=60, departure_from_prev=0, vehicle_zone=TempZone.CHILLED)

        self.assertGreater(loss_dev, loss_match)


if __name__ == "__main__":
    unittest.main()
