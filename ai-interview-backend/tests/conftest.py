"""pytest 标记自动分配（主规范 §8：unit / integration / evaluation / load 四类标签）。

- 既有测试按文件名映射到 unit / integration（MARKER_BY_FILE）。
- evaluation / load 类测试在各自文件内用 pytestmark 显式声明，不在此映射。
"""
from pathlib import Path

import pytest

MARKER_BY_FILE = {
    "test_admin_role_guard.py": "integration",
    "test_ai_config.py": "unit",
    "test_async_notification_and_search.py": "integration",
    "test_async_runner.py": "unit",
    "test_backoffice_media_tasks.py": "integration",
    "test_config_secret_key.py": "unit",
    "test_document_export_service.py": "unit",
    "test_evaluation_service.py": "unit",
    "test_example.py": "unit",
    "test_file_names.py": "unit",
    "test_interview_checkpoint.py": "integration",
    "test_interview_concurrency_limit.py": "integration",
    "test_interview_gap_service.py": "unit",
    "test_interview_graph_flow.py": "integration",
    "test_interview_metrics.py": "unit",
    "test_interview_report_service.py": "integration",
    "test_learning_note_service.py": "unit",
    "test_login_guard.py": "integration",
    "test_media_format_config.py": "unit",
    "test_media_observability.py": "unit",
    "test_media_storage_guard.py": "unit",
    "test_media_task_admin_state_machine.py": "integration",
    "test_media_task_engine_lifecycle.py": "integration",
    "test_media_tasks_validation.py": "unit",
    "test_resume_async_tasks.py": "integration",
}

_ALL_TAGS = {"unit", "integration", "evaluation", "load"}


def pytest_collection_modifyitems(items):
    for item in items:
        path = getattr(item, "path", None)
        fname = path.name if path is not None else Path(str(item.fspath)).name
        mark = MARKER_BY_FILE.get(fname)
        if mark and not any(m.name in _ALL_TAGS for m in item.own_markers):
            item.add_marker(getattr(pytest.mark, mark))
