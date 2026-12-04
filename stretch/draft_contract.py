import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    # Keep only a small, field-filtered sample; never send free-text notes or identifiers.
    events=read_jsonl(DATA/"integration"/"order_events.jsonl")[:50]
    sample=[]
    for e in events:
        row=e.get("after",{})
        sample.append({k:row.get(k) for k in ("status","amount_vnd","currency") if k in row})
    orders=load_contract(CONTRACTS/"orders.odcs.yaml"); customers=load_contract(CONTRACTS/"customers.odcs.yaml")
    prompt="Create an ODCS 3.2 DataContract YAML draft for orders from this filtered sample. Return YAML only.\n"+canonical(sample)
    answer=draft([{"role":"user","content":prompt}],out)
    try:
        text=answer.strip()
        if text.startswith("```"):
            text=text.split("\n",1)[1].rsplit("```",1)[0]
        document=yaml.safe_load(text)
        issues=review(document,orders,customers)
        write_text(out/"draft_contract.yaml",text.rstrip()+"\n")
    except (yaml.YAMLError,AttributeError,TypeError,KeyError,IndexError):
        issues=["INVALID_DRAFT"]; write_text(out/"draft_contract.yaml",answer.rstrip()+"\n")
    write_json(out/"draft_review.json",{"issues":issues})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
