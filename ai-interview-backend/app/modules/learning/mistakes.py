"""Private, read-only mistake index over current reports and explicit mistake notes."""
from collections import Counter
from hashlib import sha256
from math import isfinite

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from app.models.interview import Interview
from app.models.interview_message import InterviewMessage
from app.models.learning_note import LearningNote
from app.modules.interview.review_data import attach_candidate_sources, parse_ready_report
from app.shared.exceptions.http import NotFoundError


LOW_SCORE = 6


def _eligible(item, original):
    score = item.get('score')
    evaluation = item.get('evaluation')
    if isinstance(evaluation, dict):
        if evaluation.get('status') in ('pending', 'failed', 'unscored', 'error'):
            return False
        if evaluation.get('max_score', 10) != 10:
            return False
    return (
        item['source_status'] == 'validated' and item['source_message_id'] is not None
        and original.get('answer', item['answer']) == item['answer']
        and original.get('source_message_id', item['source_message_id']) == item['source_message_id']
        and item.get('status') not in ('pending', 'failed', 'unscored', 'error')
        and item.get('max_score', 10) == 10
        and type(score) in (int, float) and 0 <= score < LOW_SCORE
    )


def _dimensions(evaluation):
    def entries(value):
        return value if isinstance(value, list) else []

    if not isinstance(evaluation, dict):
        return
    for raw in entries(evaluation.get('dimension_scores')):
        if not isinstance(raw, dict):
            continue
        fields = {k: raw[k] for k in ('name', 'key') if isinstance(raw.get(k), str) and raw[k].strip()}
        if not fields:
            continue
        for k in ('score', 'max_score'):
            value = raw.get(k)
            if type(value) is int or (type(value) is float and isfinite(value)):
                fields[k] = value
        for field, key in [('evidence', 'quote'), ('missing_evidence', 'description')]:
            fields[field] = [{key: e[key]} for e in entries(raw.get(field))
                             if isinstance(e, dict) and isinstance(e.get(key), str) and e[key].strip()]
        fields['improvement_actions'] = [s for s in entries(raw.get('improvement_actions'))
                                         if isinstance(s, str) and s.strip()]
        yield fields


def automatic_items(interview, detail_id=None):
    _, report = parse_ready_report(interview.report_status, interview.report)
    if not report or not isinstance(report.get('question_scores'), list):
        return
    rubric = interview.scoring_rubric or {}
    scale = rubric.get('scale', {}) if isinstance(rubric, dict) else None
    if not isinstance(scale, dict) or scale.get('max_score', 10) != 10:
        return
    scores = report['question_scores']
    linked = attach_candidate_sources({'question_scores': scores}, interview_id=interview.id,
                                      questions=interview.questions_data, messages=interview.messages)
    items = linked['question_scores']
    counts = Counter(item['question_index'] for item in items if isinstance(item, dict))
    for item, original in zip(items, scores):
        if not isinstance(item, dict):
            continue
        index = item['question_index']
        if counts[index] != 1 or not _eligible(item, original):
            continue
        message_id = item['source_message_id']
        result = dict(source='auto', id=message_id, interview_id=interview.id,
                      position=interview.target_position or '未知岗位', question_index=index,
                      title=item['question'], score=item['score'], date=interview.created_at.isoformat())
        if detail_id is not None:
            if message_id != detail_id:
                continue
            feedback = item.get('feedback')
            result.update(answer=item['answer'], feedback=feedback if isinstance(feedback, str) else '',
                          dimensions=list(_dimensions(item.get('evaluation'))),
                          report_version=sha256(interview.report.encode()).hexdigest())
        yield result


def _sessions(user_id):
    return select(Interview).where(
        Interview.user_id == user_id, Interview.status == 'completed',
        Interview.report_status == 'ready', Interview.report.is_not(None),
    ).options(
        load_only(Interview.id, Interview.target_position, Interview.created_at, Interview.report,
                  Interview.questions_data, Interview.report_status, Interview.scoring_rubric),
        selectinload(Interview.messages.and_(InterviewMessage.role == 'candidate')).load_only(
            InterviewMessage.id, InterviewMessage.interview_id, InterviewMessage.role,
            InterviewMessage.content, InterviewMessage.question_index),
    )


async def mistake_detail(db: AsyncSession, user_id: int, message_id: int):
    session_id = select(InterviewMessage.interview_id).where(
        InterviewMessage.id == message_id, InterviewMessage.role == 'candidate').scalar_subquery()
    interview = await db.scalar(_sessions(user_id).where(Interview.id == session_id))
    if interview:
        result = next(automatic_items(interview, message_id), None)
        if result:
            return result
    raise NotFoundError(message='错题不存在或来源已失效')


async def list_mistakes(db: AsyncSession, user_id: int, *, source, keyword, position, sort, page, size):
    # Bound answer/report memory to a batch. Only summary fields survive for sorting.
    rows = []
    sessions = await db.stream_scalars(_sessions(user_id).execution_options(yield_per=40))
    async for interview in sessions:
        rows.extend(automatic_items(interview))
    notes = await db.execute(select(LearningNote.id, LearningNote.title, LearningNote.tags,
                                    LearningNote.created_at, LearningNote.updated_at, Interview.target_position)
                             .outerjoin(Interview, and_(LearningNote.interview_id == Interview.id,
                                                        Interview.user_id == user_id))
                             .where(LearningNote.user_id == user_id, LearningNote.note_type == 'mistake'))
    for note in notes:
        rows.append(dict(source='manual', id=note.id, title=note.title, tags=note.tags,
                         date=(note.updated_at or note.created_at).isoformat(),
                         position=note.target_position, score=None))
    positions = sorted({row['position'] for row in rows if row['position']})
    term = keyword.strip().casefold()
    matches = [row for row in rows if (not position or row['position'] == position)
               and term in row['title'].casefold()]
    counts = Counter(row['source'] for row in matches)
    items = [row for row in matches if source == 'all' or row['source'] == source]
    items.sort(key=lambda r: (r['date'], r.get('interview_id', r['id']), -r.get('question_index', 0)), reverse=True)
    if sort == 'score':
        items.sort(key=lambda r: r['score'] if r['score'] is not None else 11)
    return dict(items=items[(page - 1) * size:page * size], total=len(items), positions=positions,
                counts=dict(all=len(matches), auto=counts['auto'], manual=counts['manual']))
