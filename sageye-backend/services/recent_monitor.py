from __future__ import annotations

from collections import OrderedDict

from services.detection import get_recent_round_summaries, get_round_summary
from services.record_repository import CAMERA_POSITION_LABELS, get_record_repository

CAMERA_ORDER = ["上", "左上", "右下", "中", "下"]

PLC_RESULT_VESSEL: dict[str, str] = {
    "A_OK": "上钵",
    "A_NG": "上钵",
    "B_OK": "下钵",
    "B_NG": "下钵",
}


def _plc_code_to_vessel_type(plc_code: str | None) -> str:
    if plc_code and plc_code in PLC_RESULT_VESSEL:
        return PLC_RESULT_VESSEL[plc_code]
    return "上钵"


def _plc_code_to_result(plc_code: str | None, has_ng: bool) -> str:
    if plc_code in ("A_NG", "B_NG"):
        return "NG"
    if plc_code in ("A_OK", "B_OK"):
        return "OK"
    return "NG" if has_ng else "OK"


def _build_camera_items(records: list) -> list[dict]:
    by_position = {record.cameraPosition: record for record in records}
    items: list[dict] = []
    for position in CAMERA_ORDER:
        record = by_position.get(position)
        if record is None:
            continue
        items.append(
            {
                "cameraPosition": position,
                "cameraName": CAMERA_POSITION_LABELS.get(position, position),
                "result": record.result,
                "defectType": record.defectType,
                "vesselType": getattr(record, "vesselType", None),
            }
        )
    return items


def _majority_vessel_type(records: list) -> str:
    upper = sum(1 for record in records if getattr(record, "vesselType", None) == "上钵")
    lower = sum(1 for record in records if getattr(record, "vesselType", None) == "下钵")
    if upper or lower:
        return "上钵" if upper >= lower else "下钵"
    return "上钵"


def _build_round_item(saggar_id: str, records: list, summary: dict | None) -> dict:
    ordered = sorted(
        records,
        key=lambda item: CAMERA_ORDER.index(item.cameraPosition)
        if item.cameraPosition in CAMERA_ORDER
        else 99,
    )
    cameras = _build_camera_items(ordered)
    ng_records = [record for record in ordered if record.result == "NG"]
    defect_types = list(
        dict.fromkeys(
            record.defectType
            for record in ng_records
            if record.defectType and record.defectType != "无缺陷"
        )
    )
    has_ng = len(ng_records) > 0
    plc_code = summary.get("plcResultCode") if summary else None
    result = summary.get("result") if summary else _plc_code_to_result(plc_code, has_ng)
    vessel_type = (
        summary.get("vesselType")
        if summary
        else _majority_vessel_type(ordered)
        if ordered
        else _plc_code_to_vessel_type(plc_code)
    )

    item: dict = {
        "id": f"round-{saggar_id}",
        "kind": "round",
        "saggarId": saggar_id,
        "timestamp": ordered[-1].timestamp if ordered else "",
        "vesselType": vessel_type,
        "result": result,
        "defectTypes": defect_types,
        "cameras": cameras,
    }

    if result == "NG":
        item["liftCompleted"] = summary.get("liftCompleted", False) if summary else False
        item["replenishCompleted"] = summary.get("replenishCompleted", False) if summary else False
    else:
        item["liftCompleted"] = None
        item["replenishCompleted"] = None

    return item


def build_recent_feed(limit: int = 50) -> list[dict]:
    """
    构建「最近监测」feed：同一轮 5 路相机合并为一条记录。
    """
    repo = get_record_repository()
    records = repo.list_recent(limit=max(limit * 8, 120))
    if not records:
        runtime_only = get_recent_round_summaries(limit)
        return runtime_only

    rounds: OrderedDict[str, list] = OrderedDict()
    for record in records:
        key = record.objectId or record.id
        rounds.setdefault(key, []).append(record)

    runtime_map = {item["saggarId"]: item for item in get_recent_round_summaries(limit * 2)}

    feed: list[dict] = []
    for saggar_id, round_records in rounds.items():
        summary = runtime_map.get(saggar_id) or get_round_summary(saggar_id)
        feed.append(_build_round_item(saggar_id, round_records, summary))
        if len(feed) >= limit:
            break

    return feed[:limit]
