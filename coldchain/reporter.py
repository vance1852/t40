import csv
import io
import os
from coldchain.models import SchedulePlan


def _fmt(minutes: int) -> str:
    h = minutes // 60
    m = minutes % 60
    return f"{h:02d}:{m:02d}"


def export_route_csv(plan: SchedulePlan, stores: dict, orders: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "车辆ID", "站点序号", "门店ID", "门店名称",
        "到达时间", "离开时间", "迟到(分钟)", "订单列表",
    ])
    for route in plan.routes:
        for idx, stop in enumerate(route.stops, 1):
            store = stores.get(stop.store_id)
            store_name = store.name if store else stop.store_id
            oid_str = ";".join(stop.order_ids)
            writer.writerow([
                route.vehicle_id, idx, stop.store_id, store_name,
                _fmt(stop.planned_arrival), _fmt(stop.planned_departure),
                stop.late_minutes, oid_str,
            ])
    return buf.getvalue()


def export_loading_csv(plan: SchedulePlan, vehicles: dict, orders: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "车辆ID", "车辆名称", "温区", "装载体积(m³)", "车辆容量(m³)",
        "装载重量(kg)", "车辆载重(kg)", "利用率", "订单数",
    ])
    for route in plan.routes:
        v = vehicles.get(route.vehicle_id)
        vname = v.name if v else route.vehicle_id
        cap = v.capacity if v else 0
        wlimit = v.weight_limit if v else 0
        zones = set()
        for stop in route.stops:
            for oid in stop.order_ids:
                if oid in orders:
                    zones.add(orders[oid].zone.value)
        zone_str = "+".join(sorted(zones))
        util = route.total_volume / cap * 100 if cap > 0 else 0
        n_orders = sum(len(s.order_ids) for s in route.stops)
        writer.writerow([
            route.vehicle_id, vname, zone_str,
            f"{route.total_volume:.1f}", f"{cap:.0f}",
            f"{route.total_weight:.0f}", f"{wlimit:.0f}",
            f"{util:.1f}%", n_orders,
        ])
    return buf.getvalue()


def export_undeliverable_csv(plan: SchedulePlan) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["订单ID", "不可配送原因"])
    for ud in plan.undeliverable:
        writer.writerow([ud.order_id, ud.reason])
    return buf.getvalue()


def generate_markdown_report(
    plan: SchedulePlan,
    stores: dict,
    vehicles: dict,
    orders: dict,
    warehouse,
    score_breakdown=None,
    violations=None,
) -> str:
    lines = []
    lines.append("# 生鲜仓冷链车排程报告")
    lines.append("")

    lines.append("## 概览")
    lines.append("")
    total_orders = sum(len(s.order_ids) for r in plan.routes for s in r.stops)
    total_undeliverable = len(plan.undeliverable)
    total_stops = sum(len(r.stops) for r in plan.routes)
    late_stops = sum(1 for r in plan.routes for s in r.stops if s.late_minutes > 0)
    lines.append(f"- 仓库: {warehouse.name}")
    lines.append(f"- 车辆数: {len(plan.routes)}")
    lines.append(f"- 配送订单数: {total_orders}")
    lines.append(f"- 不可配送订单数: {total_undeliverable}")
    lines.append(f"- 配送站点数: {total_stops}")
    lines.append(f"- 迟到站点数: {late_stops}")
    lines.append("")

    if score_breakdown:
        lines.append("## 评分")
        lines.append("")
        lines.append(f"| 指标 | 值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 配送率 | {score_breakdown.delivery_rate:.1%} |")
        lines.append(f"| 准时率 | {score_breakdown.on_time_rate:.1%} |")
        lines.append(f"| 容量利用率 | {score_breakdown.capacity_util:.1%} |")
        lines.append(f"| 总损耗 | {score_breakdown.total_loss:.2f} |")
        lines.append(f"| 综合评分 | {score_breakdown.overall:.1f} |")
        lines.append("")

    lines.append("## 车辆路线详情")
    lines.append("")
    for route in plan.routes:
        v = vehicles.get(route.vehicle_id)
        vname = v.name if v else route.vehicle_id
        affected_tag = " ⚠️重排受影响" if route.affected else ""
        lines.append(f"### {vname} ({route.vehicle_id}){affected_tag}")
        lines.append("")
        lines.append(f"- 出发时间: {_fmt(route.departure_time)}")
        lines.append(f"- 返仓时间: {_fmt(route.return_time)}")
        lines.append(f"- 工时: {route.work_minutes}分钟")
        lines.append(f"- 装载: {route.total_volume:.1f}m³ / 载重: {route.total_weight:.0f}kg")
        lines.append(f"- 损耗: {route.loss:.2f}")
        lines.append(f"- 排程理由: {route.explanation}")
        lines.append("")
        lines.append("| 序号 | 门店 | 到达 | 离开 | 迟到 | 订单 |")
        lines.append("|------|------|------|------|------|------|")
        for idx, stop in enumerate(route.stops, 1):
            store = stores.get(stop.store_id)
            sname = store.name if store else stop.store_id
            oid_str = ", ".join(stop.order_ids)
            lines.append(
                f"| {idx} | {sname} | {_fmt(stop.planned_arrival)} "
                f"| {_fmt(stop.planned_departure)} | {stop.late_minutes}min "
                f"| {oid_str} |"
            )
        lines.append("")

    if plan.undeliverable:
        lines.append("## 不可配送订单")
        lines.append("")
        lines.append("| 订单ID | 原因 |")
        lines.append("|--------|------|")
        for ud in plan.undeliverable:
            lines.append(f"| {ud.order_id} | {ud.reason} |")
        lines.append("")

    if violations:
        lines.append("## 校验结果")
        lines.append("")
        errors = [v for v in violations if v.severity == "error"]
        warnings = [v for v in violations if v.severity == "warning"]
        lines.append(f"- 错误: {len(errors)} 项")
        lines.append(f"- 警告: {len(warnings)} 项")
        lines.append("")
        if errors:
            lines.append("### 错误")
            lines.append("")
            for v in errors:
                lines.append(f"- [{v.category}] 车辆{v.vehicle_id}: {v.detail}")
            lines.append("")
        if warnings:
            lines.append("### 警告")
            lines.append("")
            for v in warnings:
                lines.append(f"- [{v.category}] 车辆{v.vehicle_id}: {v.detail}")
            lines.append("")

    return "\n".join(lines)


def write_csv_file(content: str, filepath: str):
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
    with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
        f.write(content)


def write_md_file(content: str, filepath: str):
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
