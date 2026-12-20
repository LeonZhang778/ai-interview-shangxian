/**
 * 分数展示统一规则。
 *
 * 此前分数有三种写法（「8.6 分」「★ 7.4/10」「8.5」），且没有档位词，
 * 颜色成为唯一强弱线索。这里统一为「数值 + /10 + 档位词 + 语义色」。
 */

/** 有效的分数：0 是合法分数，不能被当作「无分数」。 */
export function hasScore(score) {
  if (score === null || score === undefined || score === '') return false
  return Number.isFinite(Number(score))
}

/** 档位词：与颜色共同表达强弱，色弱用户也能读懂。 */
export function scoreTier(score) {
  if (!hasScore(score)) return { label: '未评分', tone: 'pending' }
  const value = Number(score)
  if (value >= 8.5) return { label: '优秀', tone: 'success' }
  if (value >= 7) return { label: '良好', tone: 'success' }
  if (value >= 6) return { label: '待提升', tone: 'warning' }
  return { label: '需重点加强', tone: 'danger' }
}

/** 展示用分数：固定一位小数，缺分返回「—」。 */
export function formatScore(score) {
  return hasScore(score) ? Number(score).toFixed(1) : '—'
}

/** 「7.4 / 10 · 良好」形式的完整分数文本。 */
export function scoreText(score) {
  if (!hasScore(score)) return '未评分'
  return `${formatScore(score)} / 10 · ${scoreTier(score).label}`
}
