from coldchain.models import (
    TempZone, Warehouse, Store, Vehicle, Order, TimeMatrix,
)


def build_sample() -> dict:
    warehouse = Warehouse(
        id="WH01",
        name="生鲜总仓",
        loading_minutes=30,
        earliest_departure=330,
    )

    stores = [
        Store(id="S01", name="朝阳店", tw_start=360, tw_end=480, unloading_minutes=20),
        Store(id="S02", name="海淀店", tw_start=840, tw_end=960, unloading_minutes=25),
        Store(id="S03", name="通州店", tw_start=360, tw_end=540, unloading_minutes=30),
        Store(id="S04", name="丰台店", tw_start=480, tw_end=660, unloading_minutes=20),
        Store(id="S05", name="大兴店", tw_start=420, tw_end=600, unloading_minutes=25),
    ]

    vehicles = [
        Vehicle(
            id="V01", name="冷链1号",
            supported_zones=[TempZone.FROZEN, TempZone.CHILLED],
            capacity=20, weight_limit=5000, max_work_minutes=480,
            loading_minutes=30,
        ),
        Vehicle(
            id="V02", name="冷链2号",
            supported_zones=[TempZone.CHILLED, TempZone.AMBIENT],
            capacity=25, weight_limit=6000, max_work_minutes=480,
            loading_minutes=30,
        ),
        Vehicle(
            id="V03", name="冷链3号",
            supported_zones=[TempZone.FROZEN],
            capacity=15, weight_limit=4000, max_work_minutes=480,
            loading_minutes=30,
        ),
        Vehicle(
            id="V04", name="冷链4号",
            supported_zones=[TempZone.CHILLED],
            capacity=20, weight_limit=5000, max_work_minutes=480,
            loading_minutes=30,
        ),
    ]

    orders = [
        Order(id="O01", store_id="S01", zone=TempZone.FROZEN,  volume=3, weight=800,  priority=1),
        Order(id="O02", store_id="S01", zone=TempZone.CHILLED, volume=5, weight=1200, priority=2),
        Order(id="O03", store_id="S02", zone=TempZone.CHILLED, volume=4, weight=900,  priority=2),
        Order(id="O04", store_id="S02", zone=TempZone.AMBIENT, volume=6, weight=1500, priority=3),
        Order(id="O05", store_id="S03", zone=TempZone.FROZEN,  volume=8, weight=2000, priority=1),
        Order(id="O06", store_id="S03", zone=TempZone.CHILLED, volume=4, weight=1000, priority=2),
        Order(id="O07", store_id="S04", zone=TempZone.CHILLED, volume=6, weight=1400, priority=2),
        Order(id="O08", store_id="S04", zone=TempZone.AMBIENT, volume=3, weight=600,  priority=3),
        Order(id="O09", store_id="S05", zone=TempZone.FROZEN,  volume=5, weight=1200, priority=1),
        Order(id="O10", store_id="S05", zone=TempZone.CHILLED, volume=7, weight=1800, priority=2),
    ]

    tm_data = {
        ("WH01", "S01"): 15,
        ("WH01", "S02"): 15,
        ("WH01", "S03"): 40,
        ("WH01", "S04"): 25,
        ("WH01", "S05"): 45,
        ("S01", "S02"): 10,
        ("S01", "S03"): 35,
        ("S01", "S04"): 20,
        ("S01", "S05"): 40,
        ("S02", "S03"): 30,
        ("S02", "S04"): 15,
        ("S02", "S05"): 35,
        ("S03", "S04"): 25,
        ("S03", "S05"): 20,
        ("S04", "S05"): 30,
    }
    time_matrix = TimeMatrix(tm_data)

    return {
        "warehouse": warehouse,
        "stores": {s.id: s for s in stores},
        "vehicles": vehicles,
        "orders": orders,
        "time_matrix": time_matrix,
    }
