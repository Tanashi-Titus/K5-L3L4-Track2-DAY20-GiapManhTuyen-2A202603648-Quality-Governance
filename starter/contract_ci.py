from typing import Literal

from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid, logical_type,
                           migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    """Nhận hợp đồng ODCS base và candidate đã đọc.
    Trả danh sách Change có trường, dạng thay đổi và mức tương thích.
    Đổi tên được biểu diễn bằng hai thay đổi. Xét cả enum, khóa chính và mô tả.
    Đổi status thành order_status từ 1.4.0 lên 1.5.0 tạo 2 thay đổi phá tương thích.
    kind thuộc REMOVE, ADD, TYPE, REQUIRED, ENUM, DESCRIPTION, CLASSIFICATION, PRIMARY_KEY.
    classification là BREAKING hoặc COMPATIBLE theo docs/CONTRACT_RULES.md.
    Phần cột mất và cột thêm đã cấp sẵn. Cần bổ sung cột chung và khóa chính.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    old, new = contract_columns(base), contract_columns(proposed)
    changes = []
    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", old[field]))
    for field in sorted(new.keys() - old.keys()):
        classification = "BREAKING" if new[field].get("required") else "COMPATIBLE"
        changes.append(Change(field, "ADD", classification, after=new[field]))

    for field in sorted(old.keys() & new.keys()):
        before, after = old[field], new[field]

        before_type, after_type = logical_type(before), logical_type(after)
        if before_type != after_type:
            classification = ("COMPATIBLE" if (before_type, after_type) == ("int", "bigint")
                              else "BREAKING")
            changes.append(Change(field, "TYPE", classification, before_type, after_type))

        before_required = bool(before.get("required", False))
        after_required = bool(after.get("required", False))
        if before_required != after_required:
            classification = "BREAKING" if after_required else "COMPATIBLE"
            changes.append(Change(field, "REQUIRED", classification,
                                  before_required, after_required))

        before_enum, after_enum = enum(before), enum(after)
        if before_enum != after_enum:
            old_values = set(before_enum) if before_enum is not None else None
            new_values = set(after_enum) if after_enum is not None else None
            # Removing allowed values is breaking; adding values or removing a
            # restriction is compatible for existing readers.
            classification = ("BREAKING" if new_values is not None and
                              (old_values is None or not old_values <= new_values)
                              else "COMPATIBLE")
            changes.append(Change(field, "ENUM", classification,
                                  before_enum, after_enum))

        for property_name, kind in (("description", "DESCRIPTION"),
                                    ("classification", "CLASSIFICATION")):
            if before.get(property_name) != after.get(property_name):
                changes.append(Change(field, kind, "COMPATIBLE",
                                      before.get(property_name), after.get(property_name)))

    before_key = contract_primary_key(base)
    after_key = contract_primary_key(proposed)
    if before_key != after_key:
        changes.append(Change("primaryKey", "PRIMARY_KEY", "BREAKING",
                              before_key, after_key))

    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    """Nhận danh sách Change từ phép so hợp đồng.
    Trả major, minor hoặc patch tối thiểu theo thay đổi nghiêm trọng nhất.
    Danh sách rỗng có mức tối thiểu patch.
    Thêm 1 cột optional và sửa 1 mô tả yêu cầu minor, ví dụ 1.4.0 lên 1.5.0.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    if any(change.classification == "BREAKING" for change in changes):
        return "major"
    if any(change.kind != "DESCRIPTION" for change in changes):
        return "minor"
    return "patch"


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    """Nhận base, candidate, migration tùy chọn, registry phê duyệt tin cậy, ownership và các hàng fixture.
    Trả CiResult(decision, reason, fixture_check, changes). decision là PASS hoặc BLOCK.
    reason theo bảng "Thứ tự quyết định" trong docs/CONTRACT_RULES.md. Hai reason khi PASS là
    COMPATIBLE_CHANGE (không tăng major) và MIGRATION_VERIFIED (tăng major).
    fixture_check là SKIPPED khi chưa chạy fixture, PASS hoặc FAIL khi đã chạy.
    version(contract) trả bộ số (major, minor, patch). migration_matches và fixture_valid
    được cấp sẵn trong lib/contracts.py.
    Kiểm hình dạng và phiên bản trước khi kiểm phê duyệt, migration và fixture. Fixture rỗng không xác nhận migration.
    Đổi cột ở 1.5.0 bị BLOCK. Candidate 2.0.0 cần đủ phê duyệt khớp digest và fixture đạt.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")
    changes = classify_changes(base, proposed)
    base_version = version(base)
    proposed_version = version(proposed)
    required = required_bump(changes)
    major_bump = proposed_version[0] > base_version[0]

    if any(change.classification == "BREAKING" for change in changes) and not major_bump:
        return CiResult("BLOCK", "BREAKING_REQUIRES_MAJOR", changes=changes)

    if proposed_version <= base_version:
        return CiResult("BLOCK", "VERSION_BUMP_TOO_SMALL", changes=changes)
    if not major_bump:
        if required == "major":
            return CiResult("BLOCK", "BREAKING_REQUIRES_MAJOR", changes=changes)
        if required == "minor" and proposed_version[1] <= base_version[1]:
            return CiResult("BLOCK", "VERSION_BUMP_TOO_SMALL", changes=changes)

    if major_bump:
        approved = {
            approval.consumer_id for approval in trusted_approvals
            if approval.to_version == proposed.document["version"]
            and approval.candidate_sha256 == proposed.sha256
        }
        if not ownership.required_consumers <= approved:
            return CiResult("BLOCK", "MISSING_CONSUMER_APPROVAL", changes=changes)
        if not migration_matches(base, proposed, migration):
            return CiResult("BLOCK", "MIGRATION_MISMATCH", changes=changes)

    fixture_check = "PASS" if fixture_valid(
        proposed, rows, migration if major_bump else None
    ) else "FAIL"
    if fixture_check == "FAIL":
        return CiResult("BLOCK", "FIXTURE_FAILED", fixture_check, changes)
    return CiResult(
        "PASS",
        "MIGRATION_VERIFIED" if major_bump else "COMPATIBLE_CHANGE",
        fixture_check,
        changes,
    )
