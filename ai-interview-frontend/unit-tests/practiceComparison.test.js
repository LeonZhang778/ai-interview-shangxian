import { test } from 'node:test'
import assert from 'node:assert/strict'
import { earlierAttempts, compareGrades } from '../src/utils/practiceComparison.js'

function attempt(id, score = 5) {
  return {
    attempt_id: id, source_message_id: 11, status: 'completed',
    evaluation: {
      version: 'practice-v1', max_score: 10, score,
      dimensions: ['准确性', '完整性', '表达'].map(name => ({ name, score })),
    },
  }
}

test('只取本题较早练习，按记录顺序倒排，输入顺序保持不变', () => {
  const current = attempt(5)
  const history = [attempt(1), attempt(7), current, { ...attempt(4), source_message_id: 12 }, attempt(2)]
  assert.deepEqual(earlierAttempts(current, history).map(row => row.attempt_id), [2, 1])
  assert.equal(history[0].attempt_id, 1)
  assert.deepEqual(earlierAttempts(history[0], history), [])
})

test('两侧均须评价完成，排除无结果、排队、失败和仅保存', () => {
  for (const status of ['accepted', 'pending', 'running', 'failed']) {
    assert.deepEqual(earlierAttempts(attempt(2), [{ ...attempt(1), status }]), [])
    assert.deepEqual(earlierAttempts({ ...attempt(2), status }, [attempt(1)]), [])
  }
  assert.deepEqual(earlierAttempts(attempt(2), [{ ...attempt(1), evaluation: null }]), [])
})

test('拒绝不同量表、未知满分、异常分或缺失维度，允许零分', () => {
  const bad = [{ version: 'practice-v2' }, { version: undefined }, { max_score: 100 },
    ...[null, NaN, 11, -1, '0'].map(score => ({ score })), { dimensions: [] },
    { dimensions: Array(3).fill({ name: '准确性', score: 7 }) }]
  for (const change of bad) {
    const row = attempt(1)
    Object.assign(row.evaluation, change)
    assert.deepEqual(earlierAttempts(attempt(2), [row]), [])
  }
  const row = attempt(1)
  row.evaluation.dimensions[0].score = null
  assert.deepEqual(earlierAttempts(attempt(3, 0), [row, attempt(2, 0)]), [attempt(2, 0)])
})

test('总分使用十分位，正负、持平和端点准确', () => {
  for (const [a, b, delta, label] of [[6.9, 7, 0.1, '提高 0.1 分'], [8.3, 8.1, -0.2, '下降 0.2 分'],
    [0, 0, 0, '持平'], [0, 10, 10, '提高 10 分']]) {
    const diff = compareGrades(attempt(1, a).evaluation, attempt(2, b).evaluation)
    assert.equal(diff.delta, delta)
    assert.equal(diff.label, label)
  }
})

test('按名称对齐乱序维度，默认展开上次低分项，保留对应的证据', () => {
  const before = attempt(1).evaluation, after = attempt(2).evaluation
  Object.assign(before.dimensions[1], { score: 4, quote: '旧引文' })
  Object.assign(after.dimensions[1], { score: 6, quote: '新引文' })
  after.dimensions[2].score = 3
  after.dimensions.reverse()
  const diff = compareGrades(before, after)
  assert.deepEqual(diff.rows.map(row => row.delta), [0, 2, -2])
  assert.equal(diff.focus.name, '完整性')
  assert.equal(diff.focus.before.quote, '旧引文')
  assert.equal(diff.focus.after.quote, '新引文')
})
