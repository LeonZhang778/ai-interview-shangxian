import ast

import pytest
"""Architecture smoke tests for canonical backend boundaries."""

from pathlib import Path

from app.api.router_registry import get_all_routes
from app.core.application import create_app
from app.infrastructure.database.base import Base
from app.modules.auth.repository import auth_repository
from app.modules.interview.graph.interview_graph import build_interview_graph
from app.modules.interview.repository import interview_repository
from app.modules.resume.repository import resume_repository
from app.modules.resume.tasks import parse_resume_task
from app.modules.resume.service import resume_service
from app.modules.auth.service import client_auth_service
from app.modules.report.service import interview_report_service
from app.modules.experience.repository import experience_repository


def test_legacy_compatibility_packages_are_removed():
    app_root = Path(__file__).parents[1] / "app"
    for package in ("services", "schedule", "graphs", "db", "route"):
        assert not (app_root / package).exists()


def test_canonical_modules_are_importable():
    assert callable(create_app)
    assert callable(build_interview_graph)
    assert callable(parse_resume_task)
    assert client_auth_service is not None
    assert resume_service is not None
    assert interview_report_service is not None
    assert Base is not None


def test_expected_repository_boundaries_are_available():
    assert callable(auth_repository.get_user_by_email)
    assert callable(resume_repository.get_by_id_for_user)
    assert callable(interview_repository.count_in_progress)
    assert callable(experience_repository.list_published)
    assert callable(experience_repository.list_comments)


def test_route_registry_preserves_client_and_backoffice_groups():
    routes = get_all_routes()
    assert set(routes) == {"client", "backoffice", "common"}
    assert len(routes["client"]) == 21
    assert len(routes["backoffice"]) == 15


def test_application_factory_registers_existing_api_surface():
    app = create_app()
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/interviews" in paths
    assert "/api/v1/backoffice/auth/login" in paths
    assert "/api/v1/config/health" in paths

def test_celery_registry_loads_migrated_task_modules():
    from importlib import import_module

    from app.workers.celery_app import celery_app
    from app.workers.registry import TASK_MODULES

    for module_name in TASK_MODULES:
        import_module(module_name)

    expected = {
        "resume.parse",
        "notification.create",
        "interview.generate_report",
        "interview.retry_evaluation",
        "media.process_media",
        "media.cleanup_expired",
        "media.health_check",
        "generate_image",
        "app.modules.auth.deletion_tasks.retry_remove_file_task",
        "app.schedule.jobs.email_tasks.send_account_deleted_email_task",
    }
    assert expected.issubset(celery_app.tasks)


def test_repositories_do_not_commit_transactions():
    app_root = Path(__file__).parents[1] / "app"
    repository_files = [
        *app_root.rglob("repository.py"),
        *app_root.rglob("*_repository.py"),
    ]
    for path in repository_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr != "commit":
                continue
            owner = node.func.value
            assert not (isinstance(owner, ast.Name) and owner.id == "db"), (
                f"Repository owns a transaction commit: {path}:{node.lineno}"
            )


@pytest.mark.parametrize(
    "route_path",
    [
        "app/api/backoffice/v1/analytics.py",
        "app/api/backoffice/v1/audit_log.py",
        "app/api/backoffice/v1/interviews.py",
        "app/api/backoffice/v1/users.py",
        "app/api/backoffice/v1/announcement.py",
        "app/api/backoffice/v1/feedback.py",
        "app/api/backoffice/v1/setting.py",
        "app/api/backoffice/v1/media_tasks.py",
        "app/api/client/v1/announcement.py",
        "app/api/client/v1/feedback.py",
        "app/api/client/v1/learning_note.py",
        "app/api/client/v1/media/tasks.py",
        "app/api/client/v1/auth.py",
        "app/api/client/v1/interview.py",
        "app/api/client/v1/feedback.py",
        "app/api/client/v1/media/files.py",
        "app/api/client/v1/tracking.py",
        "app/api/backoffice/v1/auth.py",
        "app/api/backoffice/v1/experience.py",
    ],
)
def test_migrated_http_adapters_do_not_own_queries_or_transactions(route_path):
    route_file = Path(__file__).parents[1] / route_path
    tree = ast.parse(route_file.read_text(encoding="utf-8"), filename=str(route_file))
    forbidden = {"execute", "scalar", "scalars", "commit", "delete", "add", "flush"}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value
        assert not (
            isinstance(owner, ast.Name)
            and owner.id in {"db", "session"}
            and node.func.attr in forbidden
        ), f"HTTP adapter owns query/transaction logic: {route_file}:{node.lineno}"
