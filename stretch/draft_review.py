from lib.contracts import contract_columns, contract_primary_key, enum
from lib.types import Contract


def review(document: dict, orders: Contract, customers: Contract) -> list[str]:
    """Nhận document ODCS dự thảo (dict đọc từ YAML) và hai đối tượng Contract chuẩn
    (lib.contracts.load_contract), không phải dict.
    Trả danh sách mã sai lệch, mỗi mã tối đa một lần: PHONE_CLASSIFICATION (nhãn phone khác
    customers), AMOUNT_REQUIRED (required của amount_vnd khác orders), STATUS_ENUM (miền status
    khác orders), PRIMARY_KEY (khóa chính khác orders). Bản nháp không đọc được thành hợp đồng
    được ghi nhận ở run() bằng mã INVALID_DRAFT.
    So cả thuộc tính thiếu và miền enum thiếu giá trị.
    Bản nháp mock có 4 sai lệch, trong đó enum status thiếu 1 giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    from lib.contracts import contract_columns, contract_primary_key, enum
    issues=[]
    try:
        draft_cols={p["name"]:p for p in document["schema"][0]["properties"]}
    except (KeyError,TypeError,IndexError): return ["INVALID_DRAFT"]
    customer_cols=contract_columns(customers); order_cols=contract_columns(orders)
    phone=draft_cols.get("phone",{})
    if phone.get("classification")!=customer_cols.get("phone",{}).get("classification"): issues.append("PHONE_CLASSIFICATION")
    if draft_cols.get("amount_vnd",{}).get("required")!=order_cols.get("amount_vnd",{}).get("required"): issues.append("AMOUNT_REQUIRED")
    status=draft_cols.get("status",{}); expected=order_cols.get("status",{})
    if enum(status)!=enum(expected): issues.append("STATUS_ENUM")
    key=tuple(sorted(k for k,v in draft_cols.items() if v.get("primaryKey")))
    if key!=contract_primary_key(orders): issues.append("PRIMARY_KEY")
    return issues
