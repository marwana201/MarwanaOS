"""Boundary tests for raised text limits (Phase: text-input protection).

Verifies the Pydantic schemas accept generous-but-bounded content and
reject one character over — desktop limits mirror these values.
"""

import pytest
from pydantic import ValidationError

from schemas.chat import MessageSend, MessageEdit
from schemas.workspace import WorkspaceCreate, ProjectCreate
from schemas.auth import RegisterRequest


def test_chat_message_at_limit_ok():
    m = MessageSend(content="x" * 50000)
    assert len(m.content) == 50000


def test_chat_message_over_limit_rejected():
    with pytest.raises(ValidationError):
        MessageSend(content="x" * 50001)


def test_chat_edit_same_limit():
    with pytest.raises(ValidationError):
        MessageEdit(content="x" * 50001)
    assert MessageEdit(content="x" * 50000).content


def test_workspace_description_at_limit_ok():
    w = WorkspaceCreate(name="ws", description="d" * 10000)
    assert len(w.description) == 10000


def test_workspace_description_over_rejected():
    with pytest.raises(ValidationError):
        WorkspaceCreate(name="ws", description="d" * 10001)


def test_project_description_limit():
    p = ProjectCreate(name="p", description="d" * 10000)
    assert len(p.description) == 10000
    with pytest.raises(ValidationError):
        ProjectCreate(name="p", description="d" * 10001)


def test_auth_field_limits_unchanged():
    # Auth fields keep their tighter, security-relevant limits.
    with pytest.raises(ValidationError):
        RegisterRequest(email="user@example.com", password="p" * 129, username="u" * 65,
                   display_name="d", age=30)
    ok = RegisterRequest(email="user@example.com", password="p" * 128,
                    username="u" * 64, display_name="d", age=30)
    assert ok.username == "u" * 64
