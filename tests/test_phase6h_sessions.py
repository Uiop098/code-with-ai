"""Phase 6H tests: SessionManager atomic writes, restart recovery, and delete confirmation."""

import pytest
from session_manager import SessionManager


def test_session_lifecycle_and_delete_confirmation(tmp_path):
    sm = SessionManager(sessions_dir=str(tmp_path))
    s = sm.create(str(tmp_path), active_model="nvidia-nemotron", provider="nvidia")
    s.conversation.append({"role": "user", "content": "hello"})
    sm.save(s)

    sm2 = SessionManager(sessions_dir=str(tmp_path))
    latest = sm2.latest()
    assert latest is not None and latest.session_id == s.session_id
    assert latest.conversation[0]["content"] == "hello"

    with pytest.raises(PermissionError):
        sm2.delete(s.session_id, confirmed=False)
    assert sm2.delete(s.session_id, confirmed=True) is True
    assert sm2.latest() is None
