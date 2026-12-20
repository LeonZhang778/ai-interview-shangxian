import asyncio

from app.modules.notification import email_tasks


def test_account_deleted_email_task_sends_confirmation(monkeypatch):
    calls = []

    async def fake_send(email, user_name):
        calls.append((email, user_name))

    monkeypatch.setattr(email_tasks.client_email_service, "send_account_deleted", fake_send)

    result = email_tasks.send_account_deleted_email_task.run(
        "deleted@example.test", "测试用户"
    )

    assert result == {
        "status": "success",
        "email": "deleted@example.test",
        "type": "account_deleted",
    }
    assert calls == [("deleted@example.test", "测试用户")]


def test_account_deleted_email_template_renders_and_escapes_user_name(monkeypatch):
    from app.infrastructure.email import smtp

    calls = []

    async def fake_send_template_email(**kwargs):
        calls.append(kwargs)
        return {"success": True}

    monkeypatch.setattr(smtp, "send_template_email", fake_send_template_email)
    asyncio.run(smtp.send_account_deleted_email("user@example.test", "<script>alert(1)</script>"))

    assert len(calls) == 1
    assert calls[0]["template_name"] == "account_deleted"
    assert calls[0]["context"]["first_name"] == "&lt;script&gt;alert(1)&lt;/script&gt;"
    html = smtp.EmailTemplateLoader.render_template("account_deleted", calls[0]["context"])
    assert "账号已按请求注销" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_account_deleted_email_task_retries_delivery_failure(monkeypatch):
    calls = []

    async def fail_send(email, user_name):
        raise RuntimeError("smtp unavailable")

    def fake_retry(*, countdown, exc):
        calls.append((countdown, exc))
        raise RuntimeError("retry scheduled")

    monkeypatch.setattr(email_tasks.client_email_service, "send_account_deleted", fail_send)
    monkeypatch.setattr(email_tasks.send_account_deleted_email_task, "retry", fake_retry)

    import pytest
    with pytest.raises(RuntimeError, match="retry scheduled"):
        email_tasks.send_account_deleted_email_task.run("deleted@example.test", "User")

    assert len(calls) == 1
    assert calls[0][0] == 60
    assert str(calls[0][1]) == "smtp unavailable"
