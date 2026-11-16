// k6 冒烟压测：登录 → 开始面试 → SSE 提交回答 → 删除面试（恒定到达率）。
// 场景依赖 scripts/load_seed_users.py 预种子的用户 + 已完成简历（seed_map.json）。
// 口径说明：冒烟级（每轮时长 DURATION 控制），不是主规范 §7.2 的「15 分钟 × 3 轮」全量口径；
// 结果只作链路承载参考，不作 QPS 支撑声明。SSE 首事件耗时以 waiting（TTFB）近似。
//   用法：k6 run -e QPS=10 -e DURATION=60s -e BASE_URL=http://127.0.0.1:8006 \
//           -e SEED_MAP=<绝对路径>/seed_map.json scripts/k6_smoke.js
import http from 'k6/http';
import { check } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8006';
const QPS = parseInt(__ENV.QPS || '5');
const DURATION = __ENV.DURATION || '60s';
const LOGIN_EACH_ITERATION = __ENV.LOGIN_EACH_ITERATION === 'true';
const SEED_MAP = JSON.parse(open(__ENV.SEED_MAP || './seed_map.json'));

const submitDuration = new Trend('submit_duration_ms', true);
const submitWaiting = new Trend('submit_waiting_ms', true);
const loginDuration = new Trend('login_duration_ms', true);
const errors = new Rate('errors');

export const options = {
  setupTimeout: '300s',
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  scenarios: {
    load: {
      executor: 'constant-arrival-rate',
      rate: QPS,
      timeUnit: '1s',
      duration: DURATION,
      preAllocatedVUs: Math.max(QPS * 3, 20),
      maxVUs: Math.max(QPS * 8, 80),
    },
  },
  thresholds: {
    errors: ['rate<0.05'],
  },
};

const JSON_HEADERS = { 'Content-Type': 'application/json' };

// setup() 阶段统一登录并把 token 下发给所有 VU：bcrypt 是同步 CPU 操作，
// 若在测量窗口内登录，VU 启动突发会把事件循环拖垮（实测 20 QPS 档 P95 38s 的主因之一）。
// 登录/密码哈希的 CPU 边界在报告 known_findings 中单独说明。
export function setup() {
  if (LOGIN_EACH_ITERATION) return { auths: [] };

  const n = Math.min(SEED_MAP.length, 120);
  const auths = [];
  for (let i = 0; i < n; i++) {
    const user = SEED_MAP[i];
    const login = http.post(`${BASE}/api/v1/auth/login`,
      JSON.stringify({ email: user.email, password: user.password }), { headers: JSON_HEADERS });
    const token = login.json('data.access_token');
    if (token) {
      auths.push({
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        resumeId: user.resume_id,
      });
    }
  }
  return { auths };
}

export default function (data) {
  const tag = `${__VU}-${__ITER}-${Date.now()}`;
  let auth;
  if (LOGIN_EACH_ITERATION) {
    const user = SEED_MAP[(__VU - 1 + __ITER * 17) % SEED_MAP.length];
    const login = http.post(`${BASE}/api/v1/auth/login`,
      JSON.stringify({ email: user.email, password: user.password }), { headers: JSON_HEADERS });
    loginDuration.add(login.timings.duration);
    const token = login.json('data.access_token');
    if (!check(login, { 'login ok': (r) => r.status === 200 && !!token })) {
      errors.add(1);
      return;
    }
    auth = {
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      resumeId: user.resume_id,
    };
  } else {
    auth = data.auths[__VU % data.auths.length];
  }

  // 1. 开始面试（岗位名带 tag 绕开出题缓存，保证真实打到 mock 模型）
  const startBody = JSON.stringify({
    resume_id: auth.resumeId,
    target_position: `压测岗位-${tag}`,
    difficulty: 'medium',
    total_questions: 5,
  });
  const start = http.post(`${BASE}/api/v1/interviews/start`, startBody, { headers: auth.headers });
  const interviewId = start.json('data.interview_id');
  if (!check(start, { 'start interview ok': (r) => r.status === 200 && !!interviewId })) {
    errors.add(1);
    return;
  }

  // 2. SSE 提交回答（长任务链路主测对象）
  const submitBody = JSON.stringify({ answer: `压测回答-${tag}，内容长度足够走正常评分与容错路径，不触发关键词预判。` });
  const submit = http.post(`${BASE}/api/v1/interviews/${interviewId}/answer/stream`, submitBody, {
    headers: auth.headers,
    tags: { name: 'submit_stream' },
    timeout: '60s',
  });
  const ok = check(submit, {
    'submit stream terminal ok': (r) => r.status === 200 && /data: /.test(r.body || ''),
    'submit has done or error': (r) => /"type"\s*:\s*"(done|error)"/.test(r.body || ''),
  });
  if (!ok) {
    errors.add(1);
  } else {
    errors.add(0);
  }
  submitDuration.add(submit.timings.duration);
  submitWaiting.add(submit.timings.waiting);

  // 3. 删除面试（释放 in_progress 名额，防止并发面试上限 3 场被占满）
  const del = http.del(`${BASE}/api/v1/interviews/${interviewId}`, null, { headers: auth.headers });
  check(del, { 'delete interview ok': (r) => r.status === 200 });
}
