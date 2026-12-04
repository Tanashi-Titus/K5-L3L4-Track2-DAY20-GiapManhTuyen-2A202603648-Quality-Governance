"""S14: lưu giữ dữ liệu (retention) và hạn xử lý yêu cầu của chủ thể dữ liệu.

Căn cứ (đọc docs/LEGAL_NOTES.md, không phải tư vấn pháp lý):
- Luật 91/2025/QH15 Điều 3 khoản 4: dữ liệu chỉ lưu trong thời gian phù hợp mục đích.
- Nghị định 356/2025/NĐ-CP Điều 9 khoản 2: dữ liệu lớn phải có chính sách lưu, xóa, hủy.
- Nghị định 356/2025/NĐ-CP Điều 29 khoản 1 điểm c: hồ sơ vi phạm lưu tối thiểu 5 năm kể từ ngày khắc phục xong.
- Nghị định 356/2025/NĐ-CP Điều 5 khoản 2–5: phản hồi 02 ngày làm việc, thực hiện trong 10/15/20 ngày.
"""
from datetime import timedelta
import re

BREACH_MIN_YEARS = 5
UNIT_DAYS = {"d": 1, "day": 1, "days": 1, "y": 365, "year": 365, "years": 365}
# (thời hạn thực hiện, gia hạn tối đa) theo ngày, Điều 5 Nghị định 356/2025/NĐ-CP.
DSAR_RULES = {
    "withdraw": (15, 15), "restrict": (15, 15), "object": (15, 15),
    "access": (10, 10), "rectify": (10, 10),
    "delete": (20, 20),
    "protect": (15, 15),
}


def contract_retention_days(contract: dict) -> dict:
    """Nhận hợp đồng ODCS 3.2.0 đã nạp thành dict. Đọc slaProperties có property "retention".
    Trả {element: số ngày}; element thiếu thì dùng khóa "*". Đơn vị theo UNIT_DAYS
    (1 năm = 365 ngày, ghi rõ giả định). Đơn vị lạ thì ném ValueError.
    """
    out={}
    for row in contract.get("slaProperties",[]):
        if row.get("property")!="retention": continue
        element=row.get("element","*"); value=row.get("value")
        if isinstance(value,str):
            match=re.fullmatch(r"\s*(\d+)\s*([A-Za-z]+)\s*",value)
            if not match: raise ValueError("invalid retention")
            amount,unit=int(match.group(1)),match.group(2).lower()
        elif isinstance(value,dict): amount=value.get("period",value.get("value")); unit=str(value.get("unit","d")).lower()
        else: amount=value; unit=str(row.get("unit","d")).lower()
        if unit not in UNIT_DAYS or type(amount) is not int or amount<0: raise ValueError("invalid retention unit/value")
        out[element]=amount*UNIT_DAYS[unit]
    return out


def retention_plan(assets: list, now: str) -> list:
    """Nhận tài sản [{"id", "kind": "personal" | "breach_record" | "aggregate",
    "created_at", "retention_days" (hoặc None), "legal_hold", "remediated_at" (chỉ breach_record)}]
    và thời điểm now UTC. Trả [{"id", "action", "expires_at"}] sắp theo id, action là:
    - "policy_violation" (expires_at None): personal thiếu retention_days; breach_record thiếu
      retention_days, có retention_days ngắn hơn 5 năm, hoặc chưa có remediated_at.
    - "keep": chưa hết hạn.
    - "retain_legal_hold": đã hết hạn nhưng legal_hold true.
    - "purge": đã hết hạn và không bị giữ.
    Mốc hết hạn = created_at + retention_days, riêng breach_record tính từ remediated_at và
    không sớm hơn remediated_at cùng ngày tháng của 5 năm sau. aggregate thiếu retention thì "keep"
    với expires_at None. expires_at dạng "...Z" hoặc None.
    """
    from lib.clock import parse_utc, utc
    now_dt=parse_utc(now); result=[]
    for a in assets:
        kind=a["kind"]; days=a.get("retention_days"); expiry=None
        if kind=="aggregate" and days is None: action="keep"
        elif kind=="breach_record" and (days is None or days<BREACH_MIN_YEARS*365 or not a.get("remediated_at")): action="policy_violation"
        elif kind=="personal" and days is None: action="policy_violation"
        else:
            start=parse_utc(a["remediated_at"] if kind=="breach_record" else a["created_at"]); expiry_dt=start+timedelta(days=days)
            if kind=="breach_record":
                try: min_dt=start.replace(year=start.year+BREACH_MIN_YEARS)
                except ValueError: min_dt=start.replace(year=start.year+BREACH_MIN_YEARS,day=28)
                expiry_dt=max(expiry_dt,min_dt)
            expiry=utc(expiry_dt); action="keep" if now_dt<expiry_dt else "retain_legal_hold" if a.get("legal_hold") else "purge"
        result.append({"id":a["id"],"action":action,"expires_at":expiry})
    return sorted(result,key=lambda x:x["id"])


def dsar_deadlines(request_type: str, received_at: str, holidays: list | None = None,
                   extended: bool = False) -> dict:
    """Nhận loại yêu cầu (khóa của DSAR_RULES), mốc nhận UTC, danh sách ngày nghỉ "YYYY-MM-DD"
    và cờ đã gia hạn. Trả {"respond_by", "complete_by"} dạng "...Z":
    - respond_by: cộng 02 ngày làm việc (bỏ thứ Bảy, Chủ nhật và ngày nghỉ), giữ giờ nhận.
    - complete_by: cộng số ngày theo lịch của DSAR_RULES, cộng thêm phần gia hạn nếu extended.
    Loại yêu cầu lạ thì ném ValueError. Ngày tính theo UTC để bài kiểm ổn định.
    """
    from lib.clock import parse_utc, utc
    if request_type not in DSAR_RULES: raise ValueError("unknown request type")
    received=parse_utc(received_at); days=set(holidays or []); cur=received; n=0
    while n<2:
        cur+=timedelta(days=1)
        if cur.weekday()<5 and cur.date().isoformat() not in days: n+=1
    duration=DSAR_RULES[request_type][0]+(DSAR_RULES[request_type][1] if extended else 0)
    return {"respond_by":utc(cur),"complete_by":utc(received+timedelta(days=duration))}
