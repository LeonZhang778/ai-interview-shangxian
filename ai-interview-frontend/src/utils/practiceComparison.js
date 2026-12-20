const dimensions = ['准确性', '完整性', '表达']
const validScore = value => Number.isFinite(value) && value >= 0 && value <= 10

function graded(attempt) {
  const result = attempt.evaluation
  return attempt.status === 'completed' && result?.version === 'practice-v1' &&
    result.max_score === 10 && validScore(result.score) &&
    Array.isArray(result.dimensions) && result.dimensions.length === dimensions.length &&
    dimensions.every(name => result.dimensions.some(d => d?.name === name && validScore(d.score)))
}

// The API pages by attempt id. Wall-clock times can coincide or reflect delayed grading.
export function earlierAttempts(current, history) {
  if (!graded(current)) return []
  return history.filter(row => row.source_message_id === current.source_message_id &&
    row.attempt_id < current.attempt_id && graded(row))
    .sort((a, b) => b.attempt_id - a.attempt_id)
}

function change(before, after) {
  const delta = (Math.round(after * 10) - Math.round(before * 10)) / 10
  return { delta, label: delta === 0 ? '持平' : `${delta > 0 ? '提高' : '下降'} ${Math.abs(delta)} 分` }
}

// Only called for a baseline returned by earlierAttempts, never for interview scores.
export function compareGrades(previous, current) {
  const rows = dimensions.map(name => {
    const before = previous.dimensions.find(d => d.name === name)
    const after = current.dimensions.find(d => d.name === name)
    return { name, before, after, ...change(before.score, after.score) }
  })
  const minimum = Math.min(...rows.map(row => row.before.score))
  const focus = rows.filter(row => row.before.score === minimum)
    .sort((a, b) => a.after.score - b.after.score)[0]
  return { ...change(previous.score, current.score), rows, focus }
}
