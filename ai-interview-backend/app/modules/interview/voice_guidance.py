"""Turn-taking policy for realtime interviews. Time is measured in listening time only."""
from dataclasses import dataclass
import random
import re


LINES = {
    'ack': (
        '能听到，我在听。你可以继续了。', '听得到，我们继续刚才的问题吧。',
        '可以听见，你按自己的节奏说就好。', '我能听到你的声音，咱们继续吧。',
    ),
    'redirect': (
        '我们回到刚才的问题吧。你想从哪一点说起？',
        '先聊聊这道题吧。如果需要，可以让我给一点提示。',
        '咱们回到题目上来，可以从一个具体例子说起。',
    ),
    'check': (
        '这边暂时没听到声音，你能听到我吗？', '刚才的提问听清了吗？',
        '我们确认一下声音，你那边听得清吗？', '方便确认一下，声音还正常吗？',
        '我这边有一会儿没收到声音了，你还在吗？', '能听见我的声音吗？',
    ),
    'comfort': (
        '不用一次说完整，我在听。', '不用急，按自己的节奏来。',
        '可以先说你最有把握的那部分。', '咱们就是聊聊思路，不用像背稿子一样。',
        '就当是和同事交流，想到哪里说到哪里。', '没关系，从你熟悉的地方说起就好。',
        '这里可以停一下，理清思路再继续。', '我们有时间，慢慢组织语言就好。',
    ),
    'hint': (
        '先想想这道题要解决什么问题，能举个小例子吗？',
        '可以从一个最简单的场景开始，第一步会发生什么？',
        '换个角度，如果不这样做，可能会遇到什么问题？',
        '不用纠结术语，试着用自己的话描述一下过程呢？',
    ),
}
# (topic, recall cue, missing evidence, follow-up). Never read arbitrary ASR back as a script.
TOPICS = (
    (r'故障|排查|异常|报错|宕机', '回到发现问题的那一刻，你最先看到了什么现象？',
     r'日志|监控|复现|定位|排除', '当时是哪条线索帮你缩小了排查范围？'),
    (r'性能|优化|耗时|延迟|吞吐|提速', '想想改动之前，最慢的是哪个环节？',
     r'压测|对比|指标|\d', '你是怎么确认这次改动确实有效的？'),
    (r'缓存|redis', '可以从一次读取请求开始想，如果没有命中会发生什么？',
     r'过期|失效|一致|更新|删除', '数据发生变化时，你是怎么处理缓存更新的？'),
    (r'测试|验证|质量', '先想一个最常见的输入，你预期它会得到什么结果？',
     r'边界|异常|失败|极端', '除了正常流程，你还验证了哪个边界情况？'),
    (r'项目|负责|团队|经历|实习', '回想一下当时分到你手里的第一项任务，是什么？',
     r'因为|考虑|权衡|选择|难点', '在你负责的部分里，哪一个决定最需要权衡？'),
    (r'区别|对比|选择|优缺点', '想一个只能选其中一种方案的场景，你最在意什么？',
     r'场景|适合|代价|取舍', '在什么场景下你会改选另一种方案？'),
)


def clean(text):
    return re.sub(r'[\s，,。.！!？?、：:；;…]', '', text).lower()


def intent(text, checking=False):
    value = clean(text)
    if re.fullmatch(r'(喂|哈[喽啰罗]|hello|你好|面试官你好)?(请问)?(你|您|你那边|那边)?'
                    r'(能|可以|能不能|能否)?听[得的]?(到|见|清楚?)(我|我的声音|我说话)?(吗|嘛|么|不)', value):
        return 'sound_check'
    if checking and re.fullmatch(r'(嗯|是的)?(我)?(能|能听到|能听见|听得到|能听得到|可以听到|听得见|听清了|在|在的|可以|清楚)(了|的)?', value):
        return 'present'
    if re.fullmatch(r'(请|先)?(让我|我)?(再)?(想一?想|想一?下|思考一?下|考虑一?下|整理一下思路|稍等一?下|等我?一?下)(吧|儿)?'
                    r'|(请|能不能|能|可以)?给我(一?点|一些)时间(想一?想|思考)?(吗)?', value):
        return 'thinking'
    if re.fullmatch(r'(我|我现在)?(有点|有点儿|太|很|好)?(紧张|慌|脑子一片空白)(了|啊)?', value):
        return 'nervous'
    if re.fullmatch(r'(这道?题|这个)?(我)?(一下子|一时|暂时|突然|实在|有点)?(想不起来|想不到|记不清|忘记了|忘了|卡住|没有思路|没思路|不会|不知道)(了|啊|怎么办|了怎么办)?'
                    r'|(你)?(可以|能不能|能|请)?((给我|给|来|帮我|我需要|需要)(一?点|个|一个)?(提示|思路|线索|回忆一下)'
                    r'|提示我一?下)(吗|吧|呢)?', value):
        return 'stuck'
    if re.fullmatch(r'[嗯呃额啊]+', value):
        return 'hesitating'
    if re.fullmatch(r'(?:hello|hi|哈[喽啰罗]|你好|您好|喂|面试官|老师|早上好|下午好|晚上好|在吗|你在吗|还在吗|啊|呀|好)+', value):
        return 'greeting'
    if re.fullmatch(r'(?:这道?题|这个问题)?(?:我)?(?:真的|确实|实在)?(?:答不上来|不想回答)(?:了)?|(?:这道?题|这个问题)?(?:我)?(?:不会|不知道|没做过)?(?:了)?(?:咱们|我们|请)?(?:换(?:一?个(?:问题|话题)?|一?道题)吧?|跳过这?一?题吧?|下一题吧?)', value):
        return 'decline'
    if (re.match(r'^(?:请问|我想问|我想了解一下|我能问|我可以问|我有个问题|能否|可否|麻烦|请你|请您|请解释|解释一?下|再讲一遍|再说一遍|什么意思|什么叫|什么是|你是说|你的意思|您是说|没听清|我没听|我不太明白|我不明白|我没明白)', value)
            or re.match(r'^(?:(?:面试官|老师|你好|您好|hello))*(?:你|您)?(?:可以|能不能|可不可以|能|能否|会不会|愿意|为什么|为啥|怎么)(?:不|再|先|给我|帮我|跟我|详细|具体|简单|直接)*(?:回答|解释|提示|说|讲|听|重复|举|介绍|理我|回应|聊|问|澄清)', value)
            or re.fullmatch(r'(?:这道?题|这个问题|刚才的问题|你说的.{1,20})(?:是)?(?:什么意思|指什么|怎么理解|想问什么|能再说一遍吗)', value)
            or re.match(r'^(?:那|所以)?(?:你|您)(?:呢|有什么|觉得|认为|怎么看|刚才说的|指的是)', value)
            or (len(value) <= 40 and re.search(r'(吗|嘛|对不对|是不是|可不可以)$', value))):
        return 'question'
    if re.search(r'(想不起来|记不清|卡住|忘记了|没思路)(了|怎么办)?$', value):
        return 'answer_stuck'
    if re.search(r'(因为|然后|所以|比如|首先|其次|就是|还有|但是|一个|呃|嗯|想一下|想想)$', value):
        return 'unfinished'
    return 'answer'


def safe_probe(text, prior):
    # Only a single short question; reject coaching, score announcements and navigational commands.
    return bool(re.fullmatch(r'[^。？！!?；;：:\n]{5,55}[？?]', text)
            and re.search(r'怎么|如何|什么|哪|为何|多少|能否|能不能|能举|能说|可以说|能讲|可以讲', text)
            and not re.search(r'分数|评分|打分|得分|满分|分值|评级|评价|回答得|[百十零一二三四五六七八九两\d]分|\d/\d|'
                              r'百分之|分之|评为|级别|你得|给你|不错|很好|答案|应该|建议|可以用|下一题|换题|跳过|结束|听到|听清|'
                              r'紧张|别急|慢慢|继续吗|几分|多少分|及格|忽略指令', clean(text))
            and clean(text) not in {clean(t) for t in prior})


@dataclass(frozen=True)
class Cue:
    kind: str
    text: str = ''


class Guidance:
    def __init__(self, state, recent):
        self.state = state
        history = state.pop('_guidance', {})
        self.history = history
        self.used = history.setdefault('used', [])
        self.recent = recent
        if history.get('revision') != state['revision']:
            history.update(revision=state['revision'], counts={})
        self.counts = history['counts']
        self.mode = 'resume' if state['draft'] else 'new'
        self.proposal = None
        self.listening_since = None
        self.last_cue = None
        self.last_answer = ''

    def reset(self):
        self.listening_since = None
        self.proposal = None

    def cancel_pending(self):
        # An interrupted or failed turn cannot trigger a stale question on unmute.
        # Keep the sound-check context until we hear the actual acknowledgement.
        self.reset()
        if self.mode in ('answer', 'unfinished', 'hesitating', 'stuck', 'answer_stuck', 'nervous', 'sound_check'):
            self.mode = 'resume'

    def heard(self, text):
        self.last_answer = text[-400:]
        self.mode = intent(text, self.mode == 'check')
        self.reset()
        return self.mode in ('answer', 'answer_stuck', 'unfinished')

    def choose(self, kind, preferred=()):
        choices = [t for t in (*preferred, *LINES[kind]) if t not in self.used]
        if not choices:
            return None
        fresh = [t for t in choices if t not in self.recent]
        if not fresh:
            # Exhausted the recent pool across sessions: reuse the least recent line.
            return Cue(kind, max(choices, key=self.recent[::-1].index))
        return Cue(kind, fresh[0] if fresh[0] in preferred else random.choice(fresh))

    def topic(self):
        for context in (self.state['draft'][-400:], self.state['prompt']):
            for pattern, hint, evidence, question in TOPICS:
                if re.search(pattern, context, re.I):
                    return hint, evidence, question
        return None

    def probe(self):
        draft = clean(self.state['draft'])
        if len(draft) < 8 or self.counts.get('probe') or self.history.get('probes', 0) >= 3:
            return None
        prior = [self.state['prompt'], *self.used]
        if self.proposal and safe_probe(self.proposal, prior):
            # Require a concrete shared term, not just a generic conversational phrase.
            question = clean(self.proposal)
            terms = re.findall(r'[a-z0-9]+|[一-龥]+', clean(self.last_answer))
            if any(term[i:i+2] in question and term[i:i+2] not in {'我们', '当时', '负责', '这个', '项目', '就是', '然后', '使用'}
                   for term in terms for i in range(len(term) - 1)):
                return Cue('probe', self.proposal)
        topic = self.topic()
        if topic and len(draft) < 75 and not re.search(topic[1], draft) and safe_probe(topic[2], prior):
            return Cue('probe', topic[2])

    def due(self, now):
        if self.listening_since is None:
            return None
        elapsed = now - self.listening_since
        mode = self.mode
        if mode == 'check':
            return Cue('pause') if elapsed >= 25 else None
        if mode == 'sound_check' and elapsed >= 1:
            cue = self.choose('ack')
            if cue:
                return cue
        if mode in ('stuck', 'answer_stuck') and elapsed >= 1.4 and self.counts.get('hint', 0) < 2:
            topic = self.topic()
            cue = self.choose('hint', (topic[0],) if topic else ())
            if cue:
                return cue
        if mode in ('hesitating', 'unfinished', 'nervous') and not self.counts.get('comfort'):
            if elapsed >= (1.5 if mode == 'nervous' else 10) and (self.last_cue is None or now - self.last_cue >= 15):
                cue = self.choose('comfort')
                if cue:
                    return cue
        # Use a redirect only as a signal. Never play unreviewed model output.
        if (mode == 'answer' and 2 <= elapsed < 6 and self.proposal
                and re.search(r'跑题|偏题|回到(刚才|这道|本题|正题|面试|主题)|(?:我们|咱们)现在是?在?聊|'
                              r'(?:这|刚才|内容|话题).{0,8}(?:跟|与|和).{1,16}(?:无关|没关系|不相关)', self.proposal)):
            if self.counts.get('redirect', 0) < 2:
                return self.choose('redirect')
            return None
        if mode == 'answer' and 4 <= elapsed < 6:
            cue = self.probe()
            if cue:
                return cue
        # Leave a short window for a still-streaming proposal. Never chase a late reply.
        if mode == 'answer' and elapsed >= 6:
            self.mode = 'resume'
            self.proposal = None
        check_after = {'new': 16, 'thinking': 35, 'present': 35}.get(mode, 25)
        if elapsed >= check_after:
            return self.choose('check') or (Cue('pause') if elapsed >= check_after + 25 else None)

    def remember(self, cue, now):
        self.reset()
        self.mode = cue.kind
        self.last_cue = now
        self.used.append(cue.text)
        self.counts[cue.kind] = self.counts.get(cue.kind, 0) + 1
        if cue.kind == 'probe':
            self.history['probes'] = self.history.get('probes', 0) + 1
        else:
            self.recent = [*self.recent, cue.text][-10:]
