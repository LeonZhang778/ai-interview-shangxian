"""Celery task module registry.

Keep task discovery in one place so worker and beat processes load the same
business task modules. Task names themselves remain stable across the module
migration for queued jobs and external callers.
"""

TASK_MODULES: tuple[str, ...] = (
    "app.modules.notification.email_tasks",
    "app.modules.auth.deletion_tasks",
    "app.modules.media.image_tasks",
    "app.modules.media.tasks",
    "app.modules.media.cleanup",
    "app.modules.resume.tasks",
    "app.modules.resume.cleanup_tasks",
    "app.modules.tracking.retention",
    "app.modules.notification.tasks",
    "app.modules.interview.tasks.report",
    "app.modules.interview.tasks.evaluation_retry",
    "app.modules.interview.tasks.practice",
)
