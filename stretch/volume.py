def volume_check(baseline: int, observed: int, minimum: float = 0.75) -> dict:
    """Nhận số hàng nền, số quan sát cùng cửa sổ và ngưỡng tối thiểu.
    Trả {"volume_ratio": float hoặc None, "action": "WARN" hoặc "PASS"}.
    Mẫu số 0 cho tỷ lệ None. Báo lỗi với số hàng âm hoặc ngưỡng ngoài đoạn từ 0 đến 1.
    260/1.000 = 0,26, thấp hơn 0,75 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if baseline < 0 or observed < 0 or not 0 <= minimum <= 1: raise ValueError("invalid volume inputs")
    ratio = observed / baseline if baseline else None
    return {"volume_ratio": ratio, "action": "WARN" if ratio is not None and ratio < minimum else "PASS"}


def freshness_check(checked_at: str, latest_published_at: str, max_minutes: float = 15) -> dict:
    """Nhận thời điểm kiểm và mốc công bố mới nhất dạng ISO-8601 có múi giờ (chấp nhận hậu tố Z).
    Trả {"age_minutes": float, "action": "WARN" hoặc "PASS"}.
    WARN khi tuổi dữ liệu lớn hơn ngưỡng; đúng bằng ngưỡng vẫn PASS.
    Báo lỗi khi thiếu múi giờ, khi mốc công bố nằm sau thời điểm kiểm, hoặc ngưỡng không dương hay không hữu hạn.
    Kiểm 08:20, mốc mới nhất 08:01 cho 19 phút, lớn hơn 15 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if not math.isfinite(max_minutes) or max_minutes <= 0: raise ValueError("invalid freshness threshold")
    def parse(v):
        if not isinstance(v, str) or not (v.endswith("Z") or "+" in v[10:] or "-" in v[10:]): raise ValueError("timezone required")
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    checked, latest = parse(checked_at), parse(latest_published_at)
    age = (checked-latest).total_seconds()/60
    if age < 0: raise ValueError("publication is in the future")
    return {"age_minutes": round(age, 1), "action": "WARN" if age > max_minutes else "PASS"}


def baseline_band(history: list, observed, sensitivity: float = 3, direction: str = "drop") -> dict:
    """Nhận lịch sử cùng khung giờ, giá trị quan sát, hệ số nhạy và hướng theo dõi.
    Kỳ vọng là trung bình lịch sử, độ lệch chuẩn mẫu (n−1), dải là kỳ vọng ± sensitivity·std.
    Trả {"expected", "lower", "upper", "z_score", "action"} với các số làm tròn 2 chữ số.
    direction nhận "drop", "spike" hoặc "both"; WARN khi quan sát ra ngoài dải về phía theo dõi.
    Độ lệch chuẩn 0 cho z_score None và vẫn WARN nếu quan sát khác kỳ vọng theo hướng theo dõi.
    Báo lỗi khi lịch sử dưới 2 điểm, có giá trị âm, không phải số hoặc không hữu hạn (NaN, vô cực),
    sensitivity ≤ 0 hoặc không hữu hạn, direction lạ.
    Lịch sử 940, 984, 1.020 cho dải 861,13–1.101,53; hôm nay 260 nên z ≈ −18,0 và WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    vals = history + [observed]
    if len(history)<2 or any(not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 for x in vals) or not math.isfinite(sensitivity) or sensitivity<=0 or direction not in {"drop","spike","both"}: raise ValueError("invalid baseline inputs")
    mean=sum(history)/len(history); std=(sum((x-mean)**2 for x in history)/(len(history)-1))**.5
    lo,hi=mean-sensitivity*std,mean+sensitivity*std
    z=(observed-mean)/std if std else None
    out=(observed<lo if direction=="drop" else observed>hi if direction=="spike" else observed<lo or observed>hi)
    return {"expected":round(mean,2),"lower":round(lo,2),"upper":round(hi,2),"z_score":round(z,2) if z is not None else None,"action":"WARN" if out else "PASS"}


def distribution_check(history: list, observed: dict, value: str = "paid", sensitivity: float = 3) -> dict:
    """Nhận lịch sử số hàng theo trạng thái của từng lô (kết quả GROUP BY status) và lô quan sát.
    Tính tỷ trọng của trạng thái value trong mỗi lô rồi so bằng baseline_band(direction="both").
    Trả {"share", "expected", "lower", "upper", "z_score", "action"}.
    Báo lỗi khi một lô có tổng 0, khi số hàng âm hoặc không phải số.
    Ba lô trước có paid 22 %, 23 %, 21 %; lô thứ tư còn 4 % nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    def share(row):
        if any(not isinstance(v,(int,float)) or v<0 for v in row.values()) or sum(row.values())<=0: raise ValueError("invalid distribution")
        return row.get(value,0)/sum(row.values())
    b=[share(r) for r in history]; o=share(observed); x=baseline_band(b,o,sensitivity,"both")
    return {"share":round(o,2),"expected":round(x["expected"],2),"lower":round(x["lower"],2),"upper":round(x["upper"],2),"z_score":x["z_score"],"action":x["action"]}


def slo_check(good: int, total: int, target: float = 0.99) -> dict:
    """Nhận số lượt tốt, tổng số lượt và mục tiêu SLO trong khoảng (0, 1).
    Trả {"sli": float hoặc None, "budget_remaining": float hoặc None, "action": "PASS" hoặc "WARN"}.
    budget_remaining = 1 − bad/((1 − target)·total), có thể âm. Tổng 0 cho None và PASS.
    So tại đúng biên bằng Fraction. Báo lỗi khi good > total, khi số âm, khi target ngoài (0, 1).
    199/200 = 0,995 ≥ 0,99 nên PASS với budget_remaining 0,5.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if type(good) is not int or type(total) is not int or good<0 or total<0 or good>total or not 0<target<1: raise ValueError("invalid SLO inputs")
    if total==0: return {"sli":None,"budget_remaining":None,"action":"PASS"}
    sli=Fraction(good,total); goal=Fraction(str(target)); budget=1-Fraction(total-good,1)/((1-goal)*total)
    return {"sli":float(sli),"budget_remaining":round(float(budget),3),"action":"PASS" if sli>=goal else "WARN"}
from datetime import datetime
from fractions import Fraction
import math
