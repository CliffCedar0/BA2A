from __future__ import annotations

from pathlib import Path

import pytest

from batteryclaw.audit_qlora.service import LifecycleLock, ServiceError


def test_lifecycle_lock_blocks_second_owner_before_model_load(tmp_path: Path) -> None:
    load_events: list[str] = []
    lock_path = tmp_path / "audit-qlora.lock"

    with LifecycleLock(lock_path, owner="first"):
        with pytest.raises(ServiceError, match="already held"):
            with LifecycleLock(lock_path, owner="second"):
                load_events.append("loaded")

    assert load_events == []


def test_lifecycle_lock_is_reacquired_after_clean_exit(tmp_path: Path) -> None:
    lock_path = tmp_path / "audit-qlora.lock"

    with LifecycleLock(lock_path, owner="first"):
        assert lock_path.exists()

    with LifecycleLock(lock_path, owner="second"):
        assert lock_path.exists()


def test_lifecycle_lock_rejects_multi_worker_configuration(tmp_path: Path) -> None:
    with pytest.raises(ServiceError, match="one worker"):
        LifecycleLock.validate_worker_config(workers=2, reload=False)
    with pytest.raises(ServiceError, match="reload"):
        LifecycleLock.validate_worker_config(workers=1, reload=True)
