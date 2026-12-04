"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana).

Job batch không sống đủ lâu để Prometheus scrape, nên mẫu chuẩn là đẩy lên Pushgateway
rồi Prometheus scrape Pushgateway với honor_labels: true. Bài này viết định dạng text exposition
bằng tay để hiểu nó; khi làm thật có thể dùng prometheus-client (CollectorRegistry + push_to_gateway).
"""

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}
from datetime import timezone
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from lib.clock import parse_utc


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Nhận kết quả luật [{"rule_id", "dimension", "pass_rate" (0–100 hoặc None), "eligible_count"}],
    hành động của batch (PASS/WARN/QUARANTINE/HOLD) và mốc kết thúc UTC "...Z".
    Trả văn bản text exposition 0.0.4, mỗi họ metric có dòng # HELP và # TYPE gauge:
    - n20_quality_rule_pass_ratio{dimension,rule_id}: pass_rate / 100, làm tròn 4 chữ số.
      Luật có pass_rate None (không có hàng đủ điều kiện) thì bỏ qua, không phát NaN.
    - n20_quality_rule_eligible_rows{dimension,rule_id}: eligible_count (mọi luật).
    - n20_quality_batch_action_level: theo ACTION_LEVEL.
    - n20_quality_last_success_timestamp_seconds: epoch giây của finished_at, chỉ khi batch PASS hoặc WARN.
    Nhãn sắp theo tên; giá trị nhãn thoát \\ thành \\\\, " thành \\" và xuống dòng thành \\n.
    Mẫu trong cùng họ sắp theo rule_id. Văn bản kết thúc bằng một ký tự xuống dòng.
    """
    if batch_action not in ACTION_LEVEL: raise ValueError("invalid action")
    names={"n20_quality_rule_pass_ratio":"Quality pass ratio per rule","n20_quality_rule_eligible_rows":"Eligible rows per rule","n20_quality_batch_action_level":"Batch action severity level","n20_quality_last_success_timestamp_seconds":"Last successful batch timestamp"}
    out=[]
    def esc(v): return str(v).replace("\\","\\\\").replace('"','\\"').replace("\n","\\n")
    def family(name, samples):
        out.extend([f"# HELP {name} {names[name]}",f"# TYPE {name} gauge"])
        out.extend(samples)
    family("n20_quality_rule_pass_ratio",[f'n20_quality_rule_pass_ratio{{dimension="{esc(r["dimension"])}",rule_id="{esc(r["rule_id"])}"}} {r["pass_rate"]/100:.4g}' for r in sorted(rules,key=lambda x:x["rule_id"]) if r["pass_rate"] is not None])
    family("n20_quality_rule_eligible_rows",[f'n20_quality_rule_eligible_rows{{dimension="{esc(r["dimension"])}",rule_id="{esc(r["rule_id"])}"}} {r["eligible_count"]}' for r in sorted(rules,key=lambda x:x["rule_id"])])
    family("n20_quality_batch_action_level",[f"n20_quality_batch_action_level {ACTION_LEVEL[batch_action]}"])
    if batch_action in {"PASS","WARN"}: family("n20_quality_last_success_timestamp_seconds",[f"n20_quality_last_success_timestamp_seconds {parse_utc(finished_at).timestamp()}"])
    return "\n".join(out)+"\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Tùy chọn, cần Pushgateway (compose profile obs). Gửi PUT {gateway_url}/metrics/job/{job}
    với Content-Type "text/plain; version=0.0.4". Trả mã HTTP. Chỉ chạy với địa chỉ 127.0.0.1.
    """
    from urllib.parse import urlsplit
    parsed=urlsplit(gateway_url)
    if parsed.hostname not in {"127.0.0.1","localhost","::1"}: raise ValueError("Pushgateway must be local")
    url=gateway_url.rstrip("/")+"/metrics/job/"+quote(job,safe="")
    req=Request(url,data=text.encode(),method="PUT",headers={"Content-Type":"text/plain; version=0.0.4"})
    try:
        with urlopen(req,timeout=5) as resp: return resp.status
    except HTTPError as exc: return exc.code
