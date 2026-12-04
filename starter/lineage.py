from collections import defaultdict, deque
from datetime import datetime

from lib.runevent import column_lineage_facet, dataset, to_wire
from lib.types import ColumnEdge, ColumnRef, DatasetRef, ImpactResult, RunContext


def reachable(origin: ColumnRef, edges: set[ColumnEdge]) -> dict[ColumnRef, list[ColumnRef]]:
    """Cấp sẵn: duyệt theo chiều rộng, trả {cột tới được: đường đi từ origin}, kể cả origin."""
    neighbors = defaultdict(list)
    for edge in sorted(edges):
        neighbors[edge.source].append(edge.target)
    visited = {origin: [origin]}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for child in neighbors[node]:
            if child not in visited:
                visited[child] = visited[node] + [child]
                queue.append(child)
    return visited


def build_run_event(context: RunContext, event_type: str, inputs: list[DatasetRef],
                    outputs: list[DatasetRef], column_edges: list[ColumnEdge]) -> dict:
    """Nhận ngữ cảnh run, loại sự kiện, danh sách dataset vào, ra và cạnh cấp cột.
    Trả đối tượng RunEvent hợp lệ theo schema OpenLineage kèm facet thích hợp.
    FAIL và START không công bố output thành công. Dataset thiếu version bỏ qua facet version.
    Một job thành công có 2 sự kiện chung runId, START và COMPLETE, với input có thể mang delta:14.
    Helper: dataset(ref) hoặc dataset(ref, column_lineage_facet(ref, column_edges)) và
    to_wire(context, event_type, inputs, outputs). dataset tự thêm facet version khi ref.version có giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58, Ch7 s75–s77 và s96.
    """
    if event_type not in {"START", "COMPLETE", "FAIL"}:
        raise ValueError("Loại sự kiện lineage chưa được hỗ trợ")
    sources = [dataset(ref) for ref in sorted(inputs)]
    targets = []
    if event_type == "COMPLETE":
        targets = [
            dataset(ref, column_lineage_facet(ref, column_edges))
            for ref in sorted(outputs)
        ]
    return to_wire(context, event_type, sources, targets)


def trace_impact(events: list[dict], origin: ColumnRef, run_ids: set[str],
                 expected_edges: set[ColumnEdge]) -> ImpactResult:
    """Nhận RunEvent, cột gốc, tập runId của lô và tập cạnh kỳ vọng.
    Trả ImpactResult(coverage, observed_edges, impacts, paths):
    coverage là chuỗi "n/m"; observed_edges là danh sách ColumnEdge không trùng, đã sắp xếp;
    impacts là {"serving.orders_agent/order_status": "CONFIRMED_IMPACT" hoặc "POSSIBLE_IMPACT"},
    khóa dạng "<dataset>/<field>", không gồm origin; paths cùng khóa, giá trị là list[ColumnRef].
    Hàm reachable ở trên đã cấp phần duyệt đồ thị.
    Bỏ run thiếu terminal thành công. Đồ thị có thể lặp cạnh hoặc có chu trình.
    Quan sát 2 trong 3 cạnh kỳ vọng cho độ phủ 2/3. Đường phụ thuộc cạnh thiếu chỉ có thể là POSSIBLE_IMPACT.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58, Ch7 s75–s77 và s96.
    """
    grouped: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        run = event.get("run")
        run_id = run.get("runId") if isinstance(run, dict) else None
        if run_id in run_ids:
            grouped[run_id].append(event)

    observed: set[ColumnEdge] = set()
    for run_events in grouped.values():
        if len(run_events) != 2:
            continue
        try:
            ordered = sorted(
                run_events,
                key=lambda event: datetime.fromisoformat(
                    event["eventTime"].replace("Z", "+00:00")
                ),
            )
        except (KeyError, TypeError, ValueError):
            continue

        start, complete = ordered
        if (start.get("eventType") != "START"
                or complete.get("eventType") != "COMPLETE"
                or start.get("job") != complete.get("job")):
            continue

        for output in complete.get("outputs", []):
            if not isinstance(output, dict):
                continue
            namespace, name = output.get("namespace"), output.get("name")
            facets = output.get("facets", {})
            lineage = facets.get("columnLineage", {}) if isinstance(facets, dict) else {}
            fields = lineage.get("fields", {}) if isinstance(lineage, dict) else {}
            if not isinstance(namespace, str) or not isinstance(name, str) or not isinstance(fields, dict):
                continue
            for target_field, details in fields.items():
                if not isinstance(target_field, str) or not isinstance(details, dict):
                    continue
                input_fields = details.get("inputFields", [])
                if not isinstance(input_fields, list):
                    continue
                target = ColumnRef(namespace, name, target_field)
                for source in input_fields:
                    if not isinstance(source, dict):
                        continue
                    source_namespace = source.get("namespace")
                    source_name = source.get("name")
                    source_field = source.get("field")
                    if all(isinstance(value, str) for value in
                           (source_namespace, source_name, source_field)):
                        observed.add(ColumnEdge(
                            ColumnRef(source_namespace, source_name, source_field), target
                        ))

    expected = set(expected_edges)
    confirmed_paths = reachable(origin, observed)
    possible_paths = reachable(origin, observed | expected)
    coverage = f"{len(observed & expected)}/{len(expected)}"

    impacts: dict[str, str] = {}
    paths: dict[str, list[ColumnRef]] = {}
    for node in sorted(possible_paths):
        if node == origin:
            continue
        key = f"{node.name}/{node.field}"
        if node in confirmed_paths:
            impacts[key] = "CONFIRMED_IMPACT"
            paths[key] = confirmed_paths[node]
        else:
            impacts[key] = "POSSIBLE_IMPACT"
            paths[key] = possible_paths[node]

    return ImpactResult(coverage, sorted(observed), impacts, paths)
