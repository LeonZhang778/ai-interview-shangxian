"""Private realtime transcript. Candidate answers always come from the saved message."""
from __future__ import annotations

from datetime import datetime, timezone


_CUES = {'probe', 'hint', 'check', 'comfort', 'ack', 'redirect'}
_MAX_EVENTS = 200


def record_turn(voice, index, kind, text=None):
    # The draft is append-only. Keep offsets, not another copy of the scored text.
    log = voice.setdefault('reviews', {}).setdefault(str(index), {'events': []})
    events = log['events']
    if len(events) >= _MAX_EVENTS:
        log['incomplete'] = True
        return
    event = {'kind': kind, 'offset': len(voice.get('draft', '')),
             'at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
    if text:
        # Bound model/interaction logs without dropping an entire question's review.
        event['text'] = text if len(text) <= 256 else text[:255] + '…'
    events.append(event)


def _read_turns(voice, index, answer):
    """Fall back to the original answer on partial/legacy data rather than guess boundaries."""
    reviews = voice.get('reviews')
    log = reviews.get(str(index)) if isinstance(reviews, dict) else None
    if not isinstance(log, dict) or log.get('incomplete'):
        return []
    events = log.get('events')
    if not isinstance(events, list) or not events or len(events) > _MAX_EVENTS:
        return []
    turns = []
    cursor = 0
    for event in events:
        if not isinstance(event, dict):
            return []
        kind, offset = event.get('kind'), event.get('offset')
        if type(offset) is not int or not cursor <= offset <= len(answer):
            return []
        if kind == 'answer':
            start = cursor + (1 if cursor else 0)
            if offset <= start or (cursor and answer[cursor] != '\n'):
                return []
            text = answer[start:offset]
            cursor = offset
        else:
            text = event.get('text')
            if (not isinstance(kind, str) or kind not in _CUES | {'interaction'}
                    or cursor != offset or not isinstance(text, str) or not text.strip()):
                return []
        turns.append({'kind': kind, 'text': text, 'at': event.get('at'), 'offset': offset})
    if cursor != len(answer) and not (cursor == 0 and answer == '跳过'):
        return []
    return turns


def scoring_context(voice, index, answer):
    """Only approved task-related cues enter evaluation, never private small talk."""
    turns = _read_turns(voice, index, answer)
    return [
        {'类型': '追问' if t['kind'] == 'probe' else '提示', '内容': t['text'],
         '此前已答行数': answer.count('\n', 0, t['offset']) + 1 if t['offset'] else 0}
        for t in turns if t['kind'] in ('probe', 'hint')
    ]


def _probe_review(probe, answer, evaluation):
    boundary = probe['offset']
    answered = len(answer) > boundary and answer != '跳过'
    quotes, actions = [], []
    dimensions = evaluation.get('dimension_scores') if isinstance(evaluation, dict) else None
    for dim in dimensions if isinstance(dimensions, list) else []:
        if not isinstance(dim, dict):
            continue
        evidence_list = dim.get('evidence')
        for evidence in evidence_list if isinstance(evidence_list, list) else []:
            if not isinstance(evidence, dict) or evidence.get('verified') is not True:
                continue
            start, end, quote = evidence.get('start'), evidence.get('end'), evidence.get('quote')
            if (type(start) is int and type(end) is int and boundary < start < end <= len(answer)
                    and answer[start:end] == quote and quote not in quotes):
                quotes.append(quote)
        suggestions = dim.get('improvement_actions')
        for action in suggestions if isinstance(suggestions, list) else []:
            if isinstance(action, str) and action.strip() and action not in actions:
                actions.append(action)
    return {'question': probe['text'], 'answered': answered, 'quotes': quotes[:3], 'actions': actions[:2]}


def attach_voice_reviews(report, voice):
    """Enrich only the owner's detached, source-validated report, never the shared JSON."""
    summary = {'probes': 0, 'answered': 0, 'hints': 0, 'questions': 0}
    items = report.get('question_scores')
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or item.get('source_status') != 'validated':
            continue
        turns = _read_turns(voice, item['question_index'], item['answer'])
        if not turns:
            continue
        summary['questions'] += 1
        summary['hints'] += sum(t['kind'] == 'hint' for t in turns)
        review = {'turns': turns}
        probes = [t for t in turns if t['kind'] == 'probe']
        if probes:
            # Evidence offsets are absolute. End each supplement at the next probe.
            ends = [p['offset'] for p in probes[1:]] + [len(item['answer'])]
            review['probes'] = [_probe_review(p, item['answer'][:end], item.get('evaluation'))
                                for p, end in zip(probes, ends)]
            review['probe'] = review['probes'][0]  # Legacy single-probe clients.
            summary['probes'] += len(probes)
            summary['answered'] += sum(p['answered'] for p in review['probes'])
        for turn in turns:
            turn.pop('offset')
        item['voice_review'] = review
    if summary['questions']:
        report['voice_summary'] = summary
