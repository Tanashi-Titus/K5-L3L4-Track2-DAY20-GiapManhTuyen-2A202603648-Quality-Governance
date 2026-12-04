"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra.

Một DAG run có job tên dag_id, jobType DAG. Mỗi task có job tên "{dag_id}.{task_id}", jobType TASK,
và facet parent trỏ về DAG run (root cũng là DAG run). Nhờ đó Marquez/DataHub nối task với DAG.
Hằng số và hàm kiểm nằm ở stretch/ol_facets.py; runId dùng lib.clock.run_id(batch, job).
"""
from datetime import timedelta
from lib.clock import parse_utc, utc, run_id
from stretch.ol_facets import NAMESPACE, PRODUCER, RUN_SCHEMA, PARENT_SCHEMA, JOB_TYPE_SCHEMA, validate_full


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Nhận dag_id, logical_date UTC dạng "...Z", danh sách task theo thứ tự chạy
    [{"task_id", "inputs": [tên dataset], "outputs": [tên dataset]}] và task lỗi (nếu có).
    Trả danh sách RunEvent 2-0-2 theo thứ tự thời gian:
    DAG START, rồi mỗi task START và COMPLETE (task lỗi phát FAIL, các task sau không chạy),
    cuối cùng DAG COMPLETE hoặc FAIL.

    Quy ước:
    - batch = "{dag_id}/{logical_date}"; runId = run_id(batch, tên job).
    - eventTime = logical_date + i giây, i là chỉ số sự kiện trong danh sách (0, 1, 2, ...).
    - job.facets.jobType: processingType "BATCH", integration "AIRFLOW", jobType "DAG" hoặc "TASK".
    - Sự kiện task có run.facets.parent: run.runId và job của DAG, root cũng trỏ về DAG run.
    - Dataset dùng namespace NAMESPACE, facets rỗng. Sự kiện DAG không có inputs/outputs.
    Mọi facet có _producer = PRODUCER và _schemaURL đúng phiên bản. validate_full phải qua.

    Khi bị kẹt, xem docs/STRETCH.md mục S11 và tài liệu Airflow OpenLineage "Job hierarchy".
    """
    start=parse_utc(logical_date); batch=f"{dag_id}/{logical_date}"; drid=run_id(batch,dag_id); events=[]
    def base(job, rid, typ, i, et, inputs=None, outputs=None, facets=None):
        jf={"_producer":PRODUCER,"_schemaURL":JOB_TYPE_SCHEMA,"processingType":"BATCH","integration":"AIRFLOW","jobType":typ}
        return {"eventType":et,"eventTime":utc(start+timedelta(seconds=i)),"producer":PRODUCER,"schemaURL":RUN_SCHEMA+"#/$defs/RunEvent","run":{"runId":rid,"facets":facets or {}},"job":{"namespace":NAMESPACE,"name":job,"facets":{"jobType":jf}},"inputs":[{"namespace":NAMESPACE,"name":n,"facets":{}} for n in (inputs or [])],"outputs":[{"namespace":NAMESPACE,"name":n,"facets":{}} for n in (outputs or [])]}
    events.append(base(dag_id,drid,"DAG",0,"START"))
    ix=1; failed=False
    for task in tasks:
        if failed: break
        name=f"{dag_id}.{task['task_id']}"; rid=run_id(batch,name)
        parent={"_producer":PRODUCER,"_schemaURL":PARENT_SCHEMA,"run":{"runId":drid},"job":{"namespace":NAMESPACE,"name":dag_id},"root":{"run":{"runId":drid},"job":{"namespace":NAMESPACE,"name":dag_id}}}
        events.append(base(name,rid,"TASK",ix,"START",task.get("inputs"),task.get("outputs"),{"parent":parent})); ix+=1
        bad=task["task_id"]==failed_task; events.append(base(name,rid,"TASK",ix,"FAIL" if bad else "COMPLETE",task.get("inputs"),task.get("outputs"),{"parent":parent})); ix+=1; failed=bad
    events.append(base(dag_id,drid,"DAG",ix,"FAIL" if failed else "COMPLETE"));
    for e in events: validate_full(e)
    return events


def derive_task_graph(events: list) -> list:
    """Nhận danh sách sự kiện do dag_run_events tạo.
    Chỉ xét sự kiện COMPLETE của task (có facet parent). Một cạnh nối task A → task B khi một output
    của A là input của B và cả hai cùng DAG run. Trả [{"upstream", "downstream", "dataset"}]
    với upstream/downstream là tên job, sắp theo (upstream, downstream, dataset).
    """
    complete=[e for e in events if e["eventType"]=="COMPLETE" and "parent" in e["run"].get("facets",{})]
    edges=set()
    for a in complete:
        for b in complete:
            if a["run"]["facets"]["parent"]["run"]["runId"]!=b["run"]["facets"]["parent"]["run"]["runId"]: continue
            for out in a["outputs"]:
                for inp in b["inputs"]:
                    if (out["namespace"],out["name"])==(inp["namespace"],inp["name"]) and a["job"]["name"]!=b["job"]["name"]: edges.add((a["job"]["name"],b["job"]["name"],out["name"]))
    return [{"upstream":a,"downstream":b,"dataset":d} for a,b,d in sorted(edges)]
