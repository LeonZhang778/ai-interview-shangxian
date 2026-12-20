"""Deterministic checks for listening time, prompt selection and per-interview limits."""
import pytest

from app.modules.interview.voice_guidance import Cue, Guidance, LINES, intent, safe_probe

pytestmark = pytest.mark.unit


def guide(prompt='缓存是怎么设计的？', draft='', revision=0, history=None, recent=None):
    return Guidance(dict(prompt=prompt, draft=draft, revision=revision, _guidance=history or {}), recent or [])


@pytest.mark.parametrize('phrase, kind', [
    ('Hello， 听得到吗？', 'sound_check'), ('哈喽，听的到吗？', 'sound_check'),
    ('喂，你能听见我说话吗？', 'sound_check'), ('能听到吗', 'sound_check'),
    ('我们用能听到吗这句话测试语音系统。', 'answer'), ('听得到，我负责订单系统。', 'answer'),
    ('Hello 面试官', 'greeting'), ('解释一下', 'question'), ('解释一下这个问题', 'question'),
    ('你为什么不回答我的问题', 'question'), ('我想了解一下岗位职责', 'question'), ('你呢', 'question'),
    ('我在做订单系统呢', 'answer'), ('我不会', 'stuck'), ('这题我不会，换一个吧', 'decline'),
    ('给我一点提示。', 'stuck'), ('能给点提示吗？', 'stuck'), ('我需要一点提示', 'stuck'),
    ('你能给我个提示吗？', 'stuck'), ('可以提示我一下吗', 'stuck'), ('等我一下', 'thinking'),
    ('给我一点时间想一想', 'thinking'), ('让我想一想', 'thinking'),
    ('我一下子想不起来了', 'stuck'), ('这个我暂时想不起来了', 'stuck'), ('我有点紧张', 'nervous'),
    ('嗯……', 'hesitating'), ('我想一下', 'thinking'), ('让我想想', 'thinking'),
    ('我们先排查了日志，然后……', 'unfinished'), ('我负责的具体指标记不清了', 'answer_stuck'),
    ('我不知道当时为什么会出错，所以查了日志。', 'answer'), ('可以', 'answer'),
    ('我不会直接把数据删掉', 'answer'), ('我在项目里写了提示词', 'answer'),
])
def test_intent(phrase, kind):
    assert intent(phrase) == kind


def test_silence_only_counts_while_listening_and_does_not_finish():
    g = guide()
    assert not g.due(500)
    g.listening_since = 100
    assert not g.due(115.9)
    check = g.due(116)
    assert check.kind == 'check'
    g.remember(check, 116)
    assert not g.due(200)
    g.listening_since = 200
    assert not g.due(224.9)
    assert g.due(225).kind == 'pause'
    assert not g.heard('能听见。')
    g.listening_since = 226
    assert not g.due(260)
    assert g.due(261).text != check.text
    assert not g.heard('让我想想')
    g.listening_since = 300
    assert not g.due(334)
    assert g.due(335).kind == 'check'


def test_recall_hints_have_topic_then_change_angle_and_stop():
    g = guide()
    assert not g.heard('给我一个提示')
    g.listening_since = 0
    assert not g.due(1.3)
    first = g.due(1.5)
    assert first.kind == 'hint' and '命中' in first.text
    g.remember(first, 1.5)
    assert g.heard('读取缓存之后的步骤记不清了')
    g.listening_since = 4
    second = g.due(6)
    assert second.kind == 'hint' and first.text != second.text
    g.remember(second, 6)
    assert not g.heard('我不会')
    g.listening_since = 9
    assert not g.due(13)


def test_comfort_does_not_interrupt_speech_or_repeat_on_resume_or_next_question():
    g = guide(recent=list(LINES['comfort'][:-1]))
    assert g.heard('第一步检查请求，然后')
    g.listening_since = 1
    assert not g.due(10)
    g.reset()
    assert not g.due(20)
    g.listening_since = 21
    cue = g.due(31)
    assert cue == Cue('comfort', LINES['comfort'][-1])
    g.remember(cue, 31)
    same = guide(history=g.history)
    assert not same.heard('我有点紧张')
    same.listening_since = 0
    assert not same.due(12)
    new = guide(history=g.history, revision=1)
    assert not new.heard('我有点紧张')
    new.listening_since = 0
    assert new.due(2).text != cue.text


@pytest.mark.parametrize('text', [
    '答案是用缓存，你会吗？', '缓存这题给你八分，继续吗？', '缓存方案8/10，有补充吗？', '给缓存方案打 90 分，如何？',
    '缓存怎么做？如何验证？', '缓存应该加锁对吗？', '缓存还不错，下一题？', '缓存怎么做', '缓存是怎么设计的?',
])
def test_reject_unsafe_proposals(text):
    assert not safe_probe(text, ['缓存是怎么设计的？'])


def test_followup_window_relevance_and_evidence():
    draft = '我们采用缓存来提升查询速度'
    g = guide(draft=draft)
    assert g.heard(draft)
    g.proposal = '你们是怎样测试支付接口的？'
    g.listening_since = 0
    assert not g.due(3.9)
    assert '缓存更新' in g.due(4).text
    g.proposal = '如何验证缓存的查询速度？'
    assert g.due(5) == Cue('probe', g.proposal)
    assert not g.due(6)
    g.heard('我们在更新时删除缓存')
    g.state['draft'] += '我们在更新时删除缓存'
    g.listening_since = 10
    assert not g.due(14)


@pytest.mark.parametrize('proposal', [
    '回到本题。', '这和项目经历无关，你可以说说具体做过的项目相关内容。',
    '咱们现在是聊项目经历哦，你可以说说相关的内容。', '跑题了，我给你打八分。',
])
def test_redirect_uses_only_scripted_text_and_does_not_consume_probe(proposal):
    g = guide(prompt='介绍一下你的项目经历', draft='我今天吃了个苹果。')
    for n in range(3):
        assert g.heard(g.state['draft'])
        g.listening_since = 0
        g.proposal = proposal
        assert not g.due(1.9)
        cue = g.due(4)
        if n == 2:
            assert not cue
            break
        assert cue.kind == 'redirect' and cue.text in LINES['redirect'] and cue.text not in g.used
        g.remember(cue, 4)
    assert not g.counts.get('probe')


def test_probe_limits_are_per_question_and_interview():
    history = {}
    for revision in range(4):
        draft = '我们改进了支付回调处理流程'
        g = guide(draft=draft, history=history, revision=revision)
        g.heard(draft)
        g.proposal = f'支付回调出现异常{revision}次，怎么处理？'
        g.listening_since = 0
        cue = g.due(4)
        if revision == 3:
            assert not cue
            break
        assert cue.kind == 'probe'
        g.remember(cue, 4)
        assert not g.recent
        history = g.history
        g.heard(draft)
        g.listening_since = 6
        assert not g.due(10)


@pytest.mark.parametrize('text', ['使用缓存减少重复读取', '后面的步骤想不起来了', '我紧张', '嗯', '然后', '给个提示', '听得到吗？'])
def test_cancel_does_not_revive_a_stale_cue(text):
    g = guide(draft='使用缓存减少重复读取')
    g.heard(text)
    g.proposal = '缓存如何更新？'
    g.cancel_pending()
    assert not g.proposal
    g.listening_since = 0
    for seconds in (2, 4, 10):
        assert not g.due(seconds)
    assert g.due(25).kind == 'check'
    g.remember(g.due(25), 25)
    g.cancel_pending()
    assert not g.heard('嗯，我能听到。') and g.mode == 'present'


def test_exhausted_recent_lines_rotate_instead_of_repeating_last_session():
    lines = LINES['comfort']
    g = guide(recent=[*lines, lines[0]])
    assert g.choose('comfort') == Cue('comfort', lines[1])
