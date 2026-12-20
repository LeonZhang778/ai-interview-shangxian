export function getComparableScoreDelta(latestInterview, scoreTrend) {
  const latestScore = latestInterview?.overall_score
  const latestId = latestInterview?.interview_id
  if (latestScore === null || latestScore === undefined || latestId === null || latestId === undefined) return null

  const scores = Array.isArray(scoreTrend) ? scoreTrend : []
  const previous = scores.filter(item => item?.interview_id !== latestId).at(-1)
  if (previous?.score === null || previous?.score === undefined) return null

  const currentValue = Number(latestScore)
  const previousValue = Number(previous.score)
  if (!Number.isFinite(currentValue) || !Number.isFinite(previousValue)) return null
  return currentValue - previousValue
}
