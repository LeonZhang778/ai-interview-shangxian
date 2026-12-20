import test from 'node:test'
import assert from 'node:assert/strict'
import { getComparableScoreDelta } from '../src/utils/reviewScore.js'

test('no delta when latest authoritative score is null, even with older scores', () => {
  assert.equal(getComparableScoreDelta({ interview_id: 3, overall_score: null }, [
    { interview_id: 1, score: 8.3 },
    { interview_id: 2, score: 8.6 },
  ]), null)
})

test('compares a scored latest interview with its immediately previous scored interview', () => {
  assert.equal(getComparableScoreDelta({ interview_id: 3, overall_score: 8.6 }, [
    { interview_id: 1, score: 8.3 },
    { interview_id: 3, score: 8.6 },
  ]), 0.29999999999999893)
})

test('preserves zero as a valid latest or previous score', () => {
  assert.equal(getComparableScoreDelta({ interview_id: 3, overall_score: 0 }, [
    { interview_id: 1, score: 4 },
  ]), -4)
  assert.equal(getComparableScoreDelta({ interview_id: 3, overall_score: 4 }, [
    { interview_id: 1, score: 0 },
  ]), 4)
})

test('does not compare when no previous scored interview exists', () => {
  assert.equal(getComparableScoreDelta({ interview_id: 1, overall_score: 8 }, [
    { interview_id: 1, score: 8 },
  ]), null)
  assert.equal(getComparableScoreDelta({ interview_id: 1, overall_score: 8 }, []), null)
})
