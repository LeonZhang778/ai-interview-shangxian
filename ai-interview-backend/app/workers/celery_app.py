import logging
from celery import Celery
from celery.schedules import crontab
from app.core.config import settings
from app.workers.registry import TASK_MODULES

# 配置 Celery
celery_app = Celery(
    "tasks",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=list(TASK_MODULES),
)

# 配置 Celery Beat（定时任务）
celery_app.conf.beat_schedule = {
    'purge-technical-logs': {
        'task': 'tracking.purge_technical_logs',
        'schedule': crontab(hour=4, minute=0),
        'options': {'queue': 'celery'},
    },
    'sweep-resume-files': {
        'task': 'resume.sweep_files',
        'schedule': 60.0,
        'options': {'queue': 'celery', 'expires': 60},
    },
    'sweep-deletion-emails': {
        'task': 'notification.sweep_deletion_emails',
        'schedule': 60.0,
        'options': {'queue': 'celery', 'expires': 60},
    },
    'media-health-check': {
        'task': 'media.health_check',
        'schedule': 300.0,  # 每 5 分钟检查一次
        'options': {'queue': 'media_tasks'},
    },
    'media-cleanup-expired': {
        'task': 'media.cleanup_expired',
        # 每天 03:40（beat 时区为 UTC，见下方 timezone 配置），避开 03:30 的数据库备份
        'schedule': crontab(hour=3, minute=40),
        'options': {'queue': 'media_tasks'},
    },
}

celery_app.conf.timezone = 'UTC'
celery_app.conf.task_queues = {
    'scheduled_tasks': {
        'exchange': 'scheduled_tasks',
        'routing_key': 'scheduled_tasks',
    },
    'media_tasks': {
        'exchange': 'media_tasks',
        'routing_key': 'media_tasks',
    },
    'celery': {  # 默认队列
        'exchange': 'celery',
        'routing_key': 'celery',
    }
}

# 媒体任务路由：实际任务名为 media.process_media、media.health_check，统一投递到 media_tasks 队列
celery_app.conf.task_routes = {
    "media.*": {"queue": "media_tasks"},
    "resume.*": {"queue": "celery"},
    "notification.*": {"queue": "celery"},
    # 报告生成是纯 LLM 长任务，跟通知/简历解析共用默认队列，worker 已在消费
    "interview.*": {"queue": "celery"},
}

# Optional: Configure other Celery settings
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_track_started=True,
    worker_concurrency=settings.MEDIA_WORKER_CONCURRENCY,
    task_time_limit=30 * 60,  # 30 minutes time limit
    task_soft_time_limit=15 * 60,  # 15 minutes soft time limit
)
