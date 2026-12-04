def validate_raci(change_raci: dict) -> dict:
    """Nhận {vai_trò: "A"|"R"|"C"|"I"}. Trả {"valid": bool, "accountable": tên vai trò A hoặc None}.
    Hợp lệ khi có đúng một A và ít nhất một R.
    """
    a=[k for k,v in change_raci.items() if v=="A"]
    valid=len(a)==1 and "R" in change_raci.values()
    return {"valid":valid,"accountable":a[0] if valid else None}


def escalation_decision(incident: dict, charter: dict) -> dict:
    """Áp charter cho một sự cố. Trả dict gồm:
    incident_id; decider và exception_approver theo severity; respond_by = detected_at + respond_minutes
    (ISO UTC, hậu tố Z); notify = id consumer đọc ít nhất một cột bị ảnh hưởng, sắp theo id;
    consulted = các vai trò "C" trong change_raci, sắp theo tên;
    evidence = ["results/gate.json", "results/ci/summary.json", "results/lineage/full/events.jsonl"].
    Severity không có trong charter thì báo ValueError.

    Khi bị kẹt, xem Track 5 Ngày 2 (charter) và Ngày 5 (leo thang).
    """
    inc=incident; rule=next((x for x in charter["escalation"] if x["severity"]==inc["severity"]),None)
    if rule is None: raise ValueError("unknown severity")
    affected=set(inc["columns"]); notify=sorted(c["id"] for c in charter["consumers"] if affected.intersection(c["columns"]))
    respond=utc(parse_utc(inc["detected_at"])+timedelta(minutes=rule["respond_minutes"]))
    return {"incident_id":inc["id"],"decider":rule["decider"],"exception_approver":rule["exception_approver"],"respond_by":respond,"notify":notify,"consulted":sorted(k for k,v in charter["change_raci"].items() if v=="C"),"evidence":["results/gate.json","results/ci/summary.json","results/lineage/full/events.jsonl"]}
from datetime import timedelta
from lib.clock import parse_utc, utc
