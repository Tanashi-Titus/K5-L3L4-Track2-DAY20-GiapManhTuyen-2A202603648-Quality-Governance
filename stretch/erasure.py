from collections import defaultdict, deque

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.clock import parse_utc


def erasure_plan(assets, source, *, effective_date):
    """Nhận tài sản, ID nguồn và thời điểm áp dụng UTC.
    Trả {"actions": [...], "audit": [...]} theo thứ tự duyệt theo chiều rộng từ source
    (tài sản con xếp theo ID). Mỗi phần tử có asset_id, action (delete, retain_legal_hold,
    escalate), reason_code, effective_date, owner. Bỏ tài sản có contains_customer_id = false.
    Thiếu owner thì escalate, xét trước legal hold. audit lặp lại actions, thêm trường event.
    Xét legal hold, thiếu owner và chu trình lineage.
    Một nguồn và 2 dẫn xuất đủ điều kiện có thể sinh 3 mục kế hoạch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch7 s73 và s75–s77.
    """
    by_id={a["id"]:a for a in assets}; children=defaultdict(list)
    for a in assets:
        for p in a.get("parent_ids",[]): children[p].append(a["id"])
    actions=[]; seen=set(); queue=deque([source]); cycle=False
    while queue:
        current=queue.popleft()
        if current in seen: cycle=True; continue
        seen.add(current); asset=by_id.get(current)
        if asset and asset.get("contains_customer_id",True):
            owner=asset.get("owner")
            if not owner: action,reason="escalate","MISSING_OWNER"
            elif asset.get("legal_hold"): action,reason="retain_legal_hold","LEGAL_HOLD"
            else: action,reason="delete","PERSONAL_DATA"
            actions.append({"asset_id":current,"action":action,"reason_code":reason,"effective_date":effective_date,"owner":owner})
        for child in sorted(children.get(current,[])):
            if child in seen: cycle=True
            else: queue.append(child)
    if cycle:
        for a in actions:
            if a["action"]=="delete": a["action"],a["reason_code"]="escalate","LINEAGE_CYCLE"
    return {"actions":actions,"audit":[x|{"event":"erasure_decision"} for x in actions]}


if __name__ == "__main__":
    import argparse
    from lib.io import read_json, write_json
    from lib.paths import FIXTURES, RESULTS

    parser = argparse.ArgumentParser(description="Lập kế hoạch xóa dữ liệu theo lineage")
    parser.add_argument("--graph", type=Path, default=FIXTURES / "s8/asset_graph.json")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/erasure_plan.json")
    args = parser.parse_args()
    graph = read_json(args.graph)
    write_json(args.out, erasure_plan(graph["assets"], graph["source"],
                                    effective_date=graph["effective_date"]))
