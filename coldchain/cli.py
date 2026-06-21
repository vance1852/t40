import argparse
import json
import sys

from coldchain.models import TempZone, Order
from coldchain.sample_data import build_sample
from coldchain.scheduler import GreedyScheduler, reschedule
from coldchain.validator import validate_plan
from coldchain.scorer import score_plan
from coldchain.reporter import (
    export_route_csv,
    export_loading_csv,
    export_undeliverable_csv,
    generate_markdown_report,
    write_csv_file,
    write_md_file,
)


def _load_data(data_path=None):
    if data_path:
        with open(data_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return _parse_json(raw)
    return build_sample()


def _parse_json(raw):
    from coldchain.models import Warehouse, Store, Vehicle, TimeMatrix

    wh = Warehouse(**raw["warehouse"])
    stores = {s["id"]: Store(**s) for s in raw["stores"]}
    vehicles = [
        Vehicle(**{**v, "supported_zones": [TempZone(z) for z in v["supported_zones"]]})
        for v in raw["vehicles"]
    ]
    orders = [
        Order(**{**o, "zone": TempZone(o["zone"])}) for o in raw["orders"]
    ]
    tm = TimeMatrix({tuple(k.split(",")): v for k, v in raw["time_matrix"].items()})
    return {
        "warehouse": wh,
        "stores": stores,
        "vehicles": vehicles,
        "orders": orders,
        "time_matrix": tm,
    }


def cmd_generate(args):
    data = _load_data(args.data)
    scheduler = GreedyScheduler(
        data["warehouse"], data["stores"], data["vehicles"],
        data["orders"], data["time_matrix"],
    )
    plan = scheduler.schedule()

    _output_results(plan, data, args.output_dir)

    print(f"排程完成: {len(plan.routes)}辆车, {len(plan.undeliverable)}单不可配送")


def cmd_validate(args):
    data = _load_data(args.data)
    plan = _load_plan(args.plan_file, data)
    order_dict = {o.id: o for o in data["orders"]}
    vehicle_dict = {v.id: v for v in data["vehicles"]}

    violations = validate_plan(
        plan, data["warehouse"], data["stores"], vehicle_dict,
        order_dict, data["time_matrix"],
    )

    if not violations:
        print("校验通过: 无违规项")
    else:
        errors = [v for v in violations if v.severity == "error"]
        warnings = [v for v in violations if v.severity == "warning"]
        print(f"校验发现: {len(errors)}个错误, {len(warnings)}个警告")
        for v in violations:
            print(f"  [{v.severity}] {v.vehicle_id} {v.category}: {v.detail}")

    if args.output_dir:
        _write_validation_report(violations, args.output_dir)


def cmd_reschedule(args):
    data = _load_data(args.data)
    old_plan = _load_plan(args.plan_file, data)

    add_orders = []
    if args.add_orders:
        for spec in args.add_orders:
            parts = spec.split(",")
            if len(parts) >= 5:
                add_orders.append(Order(
                    id=parts[0],
                    store_id=parts[1],
                    zone=TempZone(parts[2]),
                    volume=float(parts[3]),
                    weight=float(parts[4]),
                    priority=int(parts[5]) if len(parts) > 5 else 3,
                ))

    cancel_ids = args.cancel_orders.split(",") if args.cancel_orders else []

    new_plan = reschedule(
        old_plan, data["warehouse"], data["stores"], data["vehicles"],
        data["orders"], data["time_matrix"],
        add_orders=add_orders,
        cancel_order_ids=cancel_ids,
    )

    _output_results(new_plan, data, args.output_dir)

    affected = [r.vehicle_id for r in new_plan.routes if r.affected]
    print(f"重排完成: 受影响车辆 {affected}" if affected else "重排完成: 无受影响车辆")


def cmd_score(args):
    data = _load_data(args.data)
    plan = _load_plan(args.plan_file, data)
    order_dict = {o.id: o for o in data["orders"]}
    vehicle_dict = {v.id: v for v in data["vehicles"]}

    sb = score_plan(
        plan, order_dict, data["stores"], data["warehouse"],
        vehicle_dict, data["time_matrix"],
    )

    print(f"综合评分: {sb.overall:.1f}/100")
    print(f"  配送率: {sb.delivery_rate:.1%}")
    print(f"  准时率: {sb.on_time_rate:.1%}")
    print(f"  容量利用率: {sb.capacity_util:.1%}")
    print(f"  总损耗: {sb.total_loss:.2f}")


def cmd_report(args):
    data = _load_data(args.data)
    plan = _load_plan(args.plan_file, data)
    order_dict = {o.id: o for o in data["orders"]}
    vehicle_dict = {v.id: v for v in data["vehicles"]}

    sb = score_plan(
        plan, order_dict, data["stores"], data["warehouse"],
        vehicle_dict, data["time_matrix"],
    )
    violations = validate_plan(
        plan, data["warehouse"], data["stores"], vehicle_dict,
        order_dict, data["time_matrix"],
    )

    md = generate_markdown_report(
        plan, data["stores"], vehicle_dict, order_dict,
        data["warehouse"], sb, violations,
    )

    out_dir = args.output_dir or "."
    write_md_file(md, f"{out_dir}/report.md")
    print(f"报告已生成: {out_dir}/report.md")


def _load_plan(plan_file, data):
    from coldchain.models import Route, Stop, SchedulePlan, Undeliverable

    with open(plan_file, "r", encoding="utf-8") as f:
        raw = json.load(f)

    routes = []
    for r in raw.get("routes", []):
        stops = [
            Stop(
                store_id=s["store_id"],
                order_ids=s["order_ids"],
                planned_arrival=s["planned_arrival"],
                planned_departure=s["planned_departure"],
                late_minutes=s.get("late_minutes", 0),
            )
            for s in r.get("stops", [])
        ]
        routes.append(Route(
            vehicle_id=r["vehicle_id"],
            stops=stops,
            total_volume=r.get("total_volume", 0),
            total_weight=r.get("total_weight", 0),
            departure_time=r.get("departure_time", 0),
            return_time=r.get("return_time", 0),
            work_minutes=r.get("work_minutes", 0),
            loss=r.get("loss", 0),
            explanation=r.get("explanation", ""),
            affected=r.get("affected", False),
        ))

    undeliverable = [
        Undeliverable(order_id=u["order_id"], reason=u["reason"])
        for u in raw.get("undeliverable", [])
    ]

    return SchedulePlan(routes=routes, undeliverable=undeliverable, meta=raw.get("meta", {}))


def _save_plan(plan, output_dir):
    import os
    os.makedirs(output_dir, exist_ok=True)
    data = {
        "routes": [
            {
                "vehicle_id": r.vehicle_id,
                "stops": [
                    {
                        "store_id": s.store_id,
                        "order_ids": s.order_ids,
                        "planned_arrival": s.planned_arrival,
                        "planned_departure": s.planned_departure,
                        "late_minutes": s.late_minutes,
                    }
                    for s in r.stops
                ],
                "total_volume": r.total_volume,
                "total_weight": r.total_weight,
                "departure_time": r.departure_time,
                "return_time": r.return_time,
                "work_minutes": r.work_minutes,
                "loss": r.loss,
                "explanation": r.explanation,
                "affected": r.affected,
            }
            for r in plan.routes
        ],
        "undeliverable": [
            {"order_id": u.order_id, "reason": u.reason}
            for u in plan.undeliverable
        ],
        "meta": plan.meta,
    }
    path = f"{output_dir}/plan.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def _output_results(plan, data, output_dir):
    out = output_dir or "output"
    order_dict = {o.id: o for o in data["orders"]}
    vehicle_dict = {v.id: v for v in data["vehicles"]}

    plan_path = _save_plan(plan, out)
    print(f"计划文件: {plan_path}")

    route_csv = export_route_csv(plan, data["stores"], order_dict)
    write_csv_file(route_csv, f"{out}/routes.csv")
    print(f"路线CSV: {out}/routes.csv")

    loading_csv = export_loading_csv(plan, vehicle_dict, order_dict)
    write_csv_file(loading_csv, f"{out}/loading.csv")
    print(f"装载明细: {out}/loading.csv")

    undeliverable_csv = export_undeliverable_csv(plan)
    write_csv_file(undeliverable_csv, f"{out}/undeliverable.csv")
    print(f"未配送原因: {out}/undeliverable.csv")

    sb = score_plan(
        plan, order_dict, data["stores"], data["warehouse"],
        vehicle_dict, data["time_matrix"],
    )
    violations = validate_plan(
        plan, data["warehouse"], data["stores"], vehicle_dict,
        order_dict, data["time_matrix"],
    )
    md = generate_markdown_report(
        plan, data["stores"], vehicle_dict, order_dict,
        data["warehouse"], sb, violations,
    )
    write_md_file(md, f"{out}/report.md")
    print(f"Markdown报告: {out}/report.md")


def _write_validation_report(violations, output_dir):
    out = output_dir or "output"
    lines = ["# 校验报告\n"]
    for v in violations:
        lines.append(f"- [{v.severity}] {v.vehicle_id} {v.category}: {v.detail}\n")
    write_md_file("".join(lines), f"{out}/validation.md")


def main():
    parser = argparse.ArgumentParser(
        prog="coldchain",
        description="生鲜仓冷链车排程CLI",
    )
    sub = parser.add_subparsers(dest="command", help="子命令")

    p_gen = sub.add_parser("generate", help="生成排程计划")
    p_gen.add_argument("--data", help="数据JSON路径(默认用样例)")
    p_gen.add_argument("--output-dir", default="output", help="输出目录")
    p_gen.set_defaults(func=cmd_generate)

    p_val = sub.add_parser("validate", help="校验排程计划")
    p_val.add_argument("plan_file", help="计划JSON路径")
    p_val.add_argument("--data", help="数据JSON路径")
    p_val.add_argument("--output-dir", help="输出目录")
    p_val.set_defaults(func=cmd_validate)

    p_res = sub.add_parser("reschedule", help="重排(追加/取消订单)")
    p_res.add_argument("plan_file", help="原计划JSON路径")
    p_res.add_argument("--data", help="数据JSON路径")
    p_res.add_argument("--add-orders", nargs="*", help="追加订单: id,storeId,zone,vol,weight[,priority]")
    p_res.add_argument("--cancel-orders", help="取消订单ID(逗号分隔)")
    p_res.add_argument("--output-dir", default="output", help="输出目录")
    p_res.set_defaults(func=cmd_reschedule)

    p_sco = sub.add_parser("score", help="评分")
    p_sco.add_argument("plan_file", help="计划JSON路径")
    p_sco.add_argument("--data", help="数据JSON路径")
    p_sco.set_defaults(func=cmd_score)

    p_rep = sub.add_parser("report", help="生成Markdown报告")
    p_rep.add_argument("plan_file", help="计划JSON路径")
    p_rep.add_argument("--data", help="数据JSON路径")
    p_rep.add_argument("--output-dir", default="output", help="输出目录")
    p_rep.set_defaults(func=cmd_report)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
