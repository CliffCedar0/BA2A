from __future__ import annotations

from batteryclaw.audit_qlora.cli import run_mocked_e2e


def test_five_parent_mocked_e2e_preserves_failure_routing() -> None:
    result = run_mocked_e2e(parent_count=5, inject_unresolved_prediction=True)

    assert result["parents"] == 5
    assert result["status_rows"] == 90
    assert result["failed_rows"] == 1
    failed = [row for row in result["rows"] if row["status"] == "failed"]
    assert failed[0]["scores"]["schema_validity"] == 0.0
    assert failed[0]["scores"]["row_failed"] is True
    assert result["manifests"]["schemas"]
