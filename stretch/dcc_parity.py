import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.harness import ci_matrix
from lib.io import read_jsonl, read_yaml, write_json
from lib.paths import CONTRACTS, FIXTURES, RESULTS, ROOT, SCHEMAS


def run(out):
    """Nhận thư mục đích cho JUnit và JSON parity.
    Trả danh sách kết quả DCC và core theo ca, đồng thời ghi out/dcc_parity.json dạng
    {"cases": [{"case", "core", "breaking_exit", "ci_exit", ...}], "explanation": "..."}.
    Báo lỗi rõ nếu thiếu CLI. Ghi kết quả CLI kể cả khi phát hiện breaking.
    Ghi 3 ca đối chiếu cho 1 minor và 2 major.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s38–s44.
    """
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    cases=[("minor_rename","minor_rename","BLOCK"),("major_unapproved","major","BLOCK"),("major_approved","major","PASS")]
    cli=shutil.which("datacontract")
    if not cli:
        uv=shutil.which("uv")
        if not uv: raise NotImplementedError("S2 cần uv hoặc datacontract-cli cài theo docs/STRETCH.md mục S2")
        prefix=[uv,"tool","run","--python","3.12","--from","datacontract-cli[duckdb]==1.2.12","datacontract"]
    else: prefix=[cli]
    core=ci_matrix(out/"core")
    rows=[]
    base=CONTRACTS/"orders.odcs.yaml"
    for name,candidate,decision in cases:
        proposed=FIXTURES/"cp3"/f"{candidate}.odcs.yaml"
        breaking=subprocess.run(prefix+["breaking",str(base),str(proposed)],text=True,capture_output=True)
        # DCC validates the candidate on the lab server; retain each raw JUnit stream.
        ci=subprocess.run(prefix+["ci","--server","lab","--output-format","junit",str(proposed)],text=True,capture_output=True)
        (out/f"{name}.junit.xml").write_text(ci.stdout or ci.stderr,encoding="utf-8")
        rows.append({"case":name,"core":core[name].decision,"breaking_exit":breaking.returncode,"ci_exit":ci.returncode,"breaking_output":breaking.stdout[-2000:],"ci_output":ci.stdout[-2000:]})
    write_json(out/"dcc_parity.json",{"cases":rows,"explanation":"DCC breaking checks structural/schema compatibility; the core gate additionally requires trusted approval, migration, version bump, and fixture evidence."})
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy so chéo datacontract-cli")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch")
    run(parser.parse_args().out)
