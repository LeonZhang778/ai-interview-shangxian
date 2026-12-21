"""Account deletion and private data cleanup for members and inactive guests."""

import logging
from pathlib import Path
from typing import Iterable
from uuid import uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.infrastructure.database.session import transaction
from app.models.account_deletion_outbox import AccountDeletionOutbox
from app.models.experience import (
    Experience,
    ExperienceComment,
    ExperienceTag,
    CollectionGroup,
    UserCollection,
    UserLike,
)
from app.models.feedback import Feedback
from app.models.flashcard import Flashcard
from app.models.image_task import ImageTask
from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.learning_note import LearningNote
from app.models.media_tool import MediaEvent, MediaFile, MediaTask
from app.models.note_interaction import PublicNoteComment, PublicNoteCollection, PublicNoteLike
from app.models.notification import Notification
from app.models.notebook import Notebook
from app.models.page_view import PageView
from app.models.practice_attempt import PracticeAttempt
from app.models.resume import Resume
from app.models.token import Token
from app.models.user import User
from app.models.weakness_stat import WeaknessContribution, WeaknessStat
from app.modules.resume.service import BACKEND_ROOT, _resolve_resume_file_path
from app.modules.auth.deletion_tasks import dispatch_file_cleanup_retry
from app.modules.notification.email_tasks import dispatch_deletion_email
from app.shared.exceptions.http import NotFoundError

logger = logging.getLogger(__name__)


def _as_ids(values: Iterable[int]) -> list[int]:
    return [value for value in values if value is not None]


def _remove_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("account deletion could not remove file: %s", path, exc_info=True)
        dispatch_file_cleanup_retry(path)


def _safe_upload_path(url: str | None) -> Path | None:
    if not url or not url.startswith("/uploads/"):
        return None
    try:
        root = (BACKEND_ROOT / "uploads").resolve()
        path = (BACKEND_ROOT / url.lstrip("/")).resolve()
        return path if path == root or root in path.parents else None
    except OSError:
        return None


def _safe_media_path(storage_key: str | None) -> Path | None:
    if not storage_key:
        return None
    candidate = Path(storage_key)
    if not candidate.is_absolute():
        candidate = BACKEND_ROOT / candidate
    try:
        resolved = candidate.resolve()
        allowed_roots = [
            (BACKEND_ROOT / "uploads").resolve(),
            (BACKEND_ROOT / settings.MEDIA_UPLOAD_DIR).resolve() if not Path(settings.MEDIA_UPLOAD_DIR).is_absolute() else Path(settings.MEDIA_UPLOAD_DIR).resolve(),
        ]
        if any(resolved == root or root in resolved.parents for root in allowed_roots):
            return resolved
    except OSError:
        return None
    return None


async def stage_account_data_deletion(db: AsyncSession, user_ids: list[int]) -> list[Path]:
    """Remove dependent rows without committing. Only unlink files after commit."""
    resume_result = await db.execute(
        select(Resume).where(Resume.user_id.in_(user_ids))
    )
    resumes = list(resume_result.scalars().all())
    resume_ids = _as_ids(r.id for r in resumes)
    resume_paths: list[Path] = []
    for resume in resumes:
        if resume.file_url:
            try:
                resume_paths.append(Path(_resolve_resume_file_path(resume.file_url)))
            except Exception:
                logger.warning("invalid resume path during account deletion: %s", resume.file_url)

    interview_result = await db.execute(
        select(Interview.id).where(Interview.user_id.in_(user_ids))
    )
    interview_ids = _as_ids(row[0] for row in interview_result.all())

    experience_result = await db.execute(
        select(Experience.id).where(Experience.author_id.in_(user_ids))
    )
    experience_ids = _as_ids(row[0] for row in experience_result.all())

    note_result = await db.execute(
        select(LearningNote.id).where(LearningNote.user_id.in_(user_ids))
    )
    note_ids = _as_ids(row[0] for row in note_result.all())

    notebook_result = await db.execute(
        select(Notebook.id).where(Notebook.user_id.in_(user_ids))
    )
    notebook_ids = _as_ids(row[0] for row in notebook_result.all())

    media_result = await db.execute(
        select(MediaFile.storage_key).where(MediaFile.user_id.in_(user_ids))
    )
    media_paths = [path for (storage_key,) in media_result.all() if (path := _safe_media_path(storage_key))]
    image_result = await db.execute(
        select(ImageTask.image_url).where(ImageTask.user_id.in_(user_ids))
    )
    image_paths = [path for (image_url,) in image_result.all() if (path := _safe_upload_path(image_url))]

    # Keep aggregates on other users' public content consistent when their
    # interactions by this user are removed.
    like_counts = await db.execute(
        select(UserLike.experience_id, func.count())
        .where(UserLike.user_id.in_(user_ids))
        .group_by(UserLike.experience_id)
    )
    for experience_id, count in like_counts.all():
        await db.execute(
            update(Experience)
            .where(Experience.id == experience_id)
            .values(like_count=func.greatest(Experience.like_count - count, 0))
        )
    collection_counts = await db.execute(
        select(UserCollection.experience_id, func.count())
        .where(UserCollection.user_id.in_(user_ids))
        .group_by(UserCollection.experience_id)
    )
    for experience_id, count in collection_counts.all():
        await db.execute(
            update(Experience)
            .where(Experience.id == experience_id)
            .values(collect_count=func.greatest(Experience.collect_count - count, 0))
        )

    note_like_counts = await db.execute(
        select(PublicNoteLike.note_id, func.count())
        .where(PublicNoteLike.user_id.in_(user_ids))
        .group_by(PublicNoteLike.note_id)
    )
    for note_id, count in note_like_counts.all():
        await db.execute(
            update(LearningNote)
            .where(LearningNote.id == note_id)
            .values(like_count=func.greatest(LearningNote.like_count - count, 0))
        )
    note_collection_counts = await db.execute(
        select(PublicNoteCollection.note_id, func.count())
        .where(PublicNoteCollection.user_id.in_(user_ids))
        .group_by(PublicNoteCollection.note_id)
    )
    for note_id, count in note_collection_counts.all():
        await db.execute(
            update(LearningNote)
            .where(LearningNote.id == note_id)
            .values(collect_count=func.greatest(LearningNote.collect_count - count, 0))
        )
    note_comment_counts = await db.execute(
        select(PublicNoteComment.note_id, func.count())
        .where(PublicNoteComment.user_id.in_(user_ids))
        .group_by(PublicNoteComment.note_id)
    )
    for note_id, count in note_comment_counts.all():
        await db.execute(
            update(LearningNote)
            .where(LearningNote.id == note_id)
            .values(comment_count=func.greatest(LearningNote.comment_count - count, 0))
        )

    # Preserve replies written by other users when removing this user's comments.
    await db.execute(
        update(ExperienceComment)
        .where(ExperienceComment.parent_id.in_(
            select(ExperienceComment.id).where(ExperienceComment.user_id.in_(user_ids))
        ))
        .values(parent_id=None)
    )
    await db.execute(
        update(PublicNoteComment)
        .where(PublicNoteComment.parent_id.in_(
            select(PublicNoteComment.id).where(PublicNoteComment.user_id.in_(user_ids))
        ))
        .values(parent_id=None)
    )

    # Keep references owned by other users valid when this user's private source
    # records are removed.
    if experience_ids:
        await db.execute(
            update(Interview)
            .where(Interview.experience_id.in_(experience_ids))
            .values(experience_id=None)
        )
    if resume_ids:
        await db.execute(
            update(Interview)
            .where(Interview.resume_id.in_(resume_ids))
            .values(resume_id=None)
        )

    # Delete all records that reference the user's private interviews.
    if interview_ids:
        await db.execute(delete(PracticeAttempt).where(PracticeAttempt.interview_id.in_(interview_ids)))
        await db.execute(delete(WeaknessContribution).where(WeaknessContribution.interview_id.in_(interview_ids)))
        await db.execute(delete(InterviewMessage).where(InterviewMessage.interview_id.in_(interview_ids)))
        await db.execute(
            update(LearningNote)
            .where(LearningNote.interview_id.in_(interview_ids))
            .values(interview_id=None)
        )

    # Delete interaction rows created by the user, including interactions on
    # other users public notes and community submissions.
    await db.execute(delete(PublicNoteLike).where(PublicNoteLike.user_id.in_(user_ids)))
    await db.execute(delete(PublicNoteCollection).where(PublicNoteCollection.user_id.in_(user_ids)))
    await db.execute(delete(PublicNoteComment).where(PublicNoteComment.user_id.in_(user_ids)))
    await db.execute(delete(UserLike).where(UserLike.user_id.in_(user_ids)))
    await db.execute(delete(UserCollection).where(UserCollection.user_id.in_(user_ids)))
    await db.execute(delete(ExperienceComment).where(ExperienceComment.user_id.in_(user_ids)))

    # Delete notes and their public interaction rows before deleting notebooks.
    if note_ids:
        await db.execute(delete(PublicNoteComment).where(PublicNoteComment.note_id.in_(note_ids)))
        await db.execute(delete(PublicNoteLike).where(PublicNoteLike.note_id.in_(note_ids)))
        await db.execute(delete(PublicNoteCollection).where(PublicNoteCollection.note_id.in_(note_ids)))
        await db.execute(delete(Flashcard).where(Flashcard.note_id.in_(note_ids)))
    if notebook_ids:
        await db.execute(update(LearningNote).where(LearningNote.notebook_id.in_(notebook_ids)).values(notebook_id=None))
    await db.execute(delete(LearningNote).where(LearningNote.user_id.in_(user_ids)))
    await db.execute(delete(Notebook).where(Notebook.user_id.in_(user_ids)))

    # Delete the user's community submissions and every interaction attached to
    # those submissions. Interviews that used them were unlinked above.
    if experience_ids:
        await db.execute(delete(ExperienceComment).where(ExperienceComment.experience_id.in_(experience_ids)))
        await db.execute(delete(UserLike).where(UserLike.experience_id.in_(experience_ids)))
        await db.execute(delete(UserCollection).where(UserCollection.experience_id.in_(experience_ids)))
        await db.execute(delete(ExperienceTag).where(ExperienceTag.experience_id.in_(experience_ids)))
    await db.execute(delete(Experience).where(Experience.author_id.in_(user_ids)))

    # Delete the user's remaining private/application records explicitly. This
    # keeps account deletion correct even where older migrations lack CASCADE.
    await db.execute(delete(Resume).where(Resume.user_id.in_(user_ids)))
    await db.execute(delete(Interview).where(Interview.user_id.in_(user_ids)))
    await db.execute(delete(WeaknessStat).where(WeaknessStat.user_id.in_(user_ids)))
    await db.execute(delete(Flashcard).where(Flashcard.user_id.in_(user_ids)))
    await db.execute(delete(ImageTask).where(ImageTask.user_id.in_(user_ids)))
    await db.execute(delete(MediaEvent).where(MediaEvent.user_id.in_(user_ids)))
    await db.execute(delete(MediaTask).where(MediaTask.user_id.in_(user_ids)))
    await db.execute(update(MediaTask).where(MediaTask.output_file_id.in_(
        select(MediaFile.id).where(MediaFile.user_id.in_(user_ids))
    )).values(output_file_id=None))
    await db.execute(delete(MediaFile).where(MediaFile.user_id.in_(user_ids)))
    await db.execute(delete(Feedback).where(Feedback.user_id.in_(user_ids)))
    await db.execute(delete(Notification).where(Notification.user_id.in_(user_ids)))
    await db.execute(delete(PageView).where(PageView.user_id.in_(user_ids)))
    await db.execute(delete(Token).where(Token.user_id.in_(user_ids)))
    await db.execute(delete(CollectionGroup).where(CollectionGroup.user_id.in_(user_ids)))

    return resume_paths + media_paths + image_paths


def remove_account_files(paths: Iterable[Path], avatars: Iterable[str | None]) -> None:
    for path in paths:
        _remove_file(path)
    for avatar in avatars:
        if avatar_path := _safe_upload_path(avatar):
            _remove_file(avatar_path)


async def delete_user_account(db: AsyncSession, user: User) -> dict:
    """Delete a user's account and all user owned data in one DB transaction.

    Interviews are private user data and are deleted with the account. References
    from other users' interviews to this user's resume or experience are nulled
    first so community content and historical practice sessions remain valid.
    """
    # RETURNING ties the event to an actual deletion, including concurrent requests.
    event_id = None
    async with transaction(db):
        paths = await stage_account_data_deletion(db, [user.id])
        deleted = (await db.execute(
            delete(User).where(User.id == user.id).returning(User.email, User.is_guest)
        )).one_or_none()
        if deleted is None:
            raise NotFoundError("账号不存在或已注销")
        email, is_guest = deleted
        if email and not is_guest:
            event_id = uuid4()
            db.add(AccountDeletionOutbox(id=event_id, email=email))

    remove_account_files(paths, [user.avatar])
    if event_id:
        await dispatch_deletion_email(event_id)
    return {"message": "账号已注销，账号及关联数据已删除"}
