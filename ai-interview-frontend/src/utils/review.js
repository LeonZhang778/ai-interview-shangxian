import { hasScore } from './score.js'

// Interview list is newest first. Preserve that order for sources and tied counts.
export function reviewStats(reports) {
  const topics = new Map()
  let total = 0
  let scored = 0
  for (const row of reports) {
    if (hasScore(row.overall_score)) {
      total += Number(row.overall_score)
      scored++
    }
    for (const keyword of new Set(row.weaknesses || [])) {
      if (!topics.has(keyword)) topics.set(keyword, { keyword, sources: [] })
      topics.get(keyword).sources.push(row)
    }
  }
  const recent = [...topics.values()]
  return {
    scored,
    average: scored ? (Math.round((total / scored + Number.EPSILON * 10) * 10) / 10).toFixed(1) : '—',
    recent,
    frequent: [...recent].sort((a, b) => b.sources.length - a.sources.length),
  }
}

// The first topic already appears in the priority panel. Show other interviews
// first within each frequency tier, then fill any empty slots with remaining topics.
export function previewTopics(frequent) {
  if (frequent.length < 2) return frequent
  const seen = new Set([frequent[0].sources[0].interview_id])
  const result = []
  let start = 1
  while (start < frequent.length && result.length < 3) {
    const deferred = []
    const frequency = frequent[start].sources.length
    while (start < frequent.length && frequent[start].sources.length === frequency) {
      const topic = frequent[start++]
      const id = topic.sources[0].interview_id
      if (seen.has(id)) deferred.push(topic)
      else {
        seen.add(id)
        result.push(topic)
      }
    }
    result.push(...deferred.slice(0, 3))
  }
  return result.slice(0, 3)
}
