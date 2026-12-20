import { test, expect } from '@playwright/test'

const BASE = process.env.E2E_BASE_URL || 'http://127.0.0.1:8000'

const initialMessages = () => [{
  id: 10, role: 'interviewer', content: '请说明你会如何设计幂等接口。',
  question_index: 0, score: null, feedback: null, evaluation: {}, created_at: '2026-12-16T08:00:00Z'
}]

function messagesPayload(items, currentQuestionIndex = 0) {
  return {
    code: 200, message: 'Success', data: {
      items, total_questions: 2, status: 'in_progress', report_status: 'ready',
      current_question_index: currentQuestionIndex, gap_analysis_status: 'not_requested', gap_analysis: null
    }
  }
}

test.describe('面试答案提交状态恢复', () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem('token', 'synthetic-e2e-token')
      localStorage.setItem('userId', 'synthetic-user-1')
      localStorage.setItem('userEmail', 'synthetic@example.test')
      localStorage.setItem('userName', 'E2E 测试用户')
    })
    // App-level announcement/profile widgets also call APIs on mount; keep this browser test fully isolated.
    await page.route('**/api/v1/**', route => route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ code: 200, message: 'Success', data: [] })
    }))
  })

  test('SSE 断开后退出重进仍恢复服务端已接收的原答案，并更新原记录', async ({ page }) => {
    const items = initialMessages()
    let submitCount = 0
    let messageId = 20
    let currentQuestionIndex = 0

    await page.route('**/api/v1/interviews/42/messages', route =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(messagesPayload(items, currentQuestionIndex)) })
    )
    await page.route('**/api/v1/interviews/42/answer/stream', async route => {
      submitCount += 1
      // Keep the server confirmation pending briefly so the sending state is observable.
      await new Promise(resolve => setTimeout(resolve, 400))
      items.push({
        id: messageId, role: 'candidate', content: '先保存，再进行评估。',
        question_index: 0, score: null, feedback: null,
        evaluation: { status: 'pending', stage: 'initial_evaluation' }, created_at: '2026-12-16T08:01:00Z'
      })
      // 模拟答案已提交并确认，但 AI 长时间运行后 SSE 观察连接中断。
      await route.fulfill({
        status: 200,
        contentType: 'text/event-stream',
        headers: { 'Cache-Control': 'no-cache' },
        body: `data: ${JSON.stringify({ type: 'accepted', message_id: messageId, question_index: 0, evaluation: { status: 'pending', stage: 'initial_evaluation' } })}\n\n`
      })
    })

    await page.goto(`${BASE}/interview/42`, { waitUntil: 'commit' })
    const composer = page.locator('.answer-composer textarea')
    await expect(composer).toBeVisible()
    await composer.fill('先保存，再进行评估。')
    await page.getByRole('button', { name: '发送回答' }).click()
    await expect(page.getByText('正在提交，等待服务器确认')).toBeVisible()
    await expect(page.getByText('正在提交答案，等待服务器确认')).toBeVisible()

    const originalAnswer = page.locator('.message.candidate').filter({ hasText: '先保存，再进行评估。' })
    await expect(originalAnswer).toHaveCount(1)
    await expect(page.getByText('回答已保存，AI 评估中')).toBeVisible()
    await expect(composer).toBeDisabled()
    expect(submitCount).toBe(1)

    // 通过 SPA 路由离开当前会话并重新进入，确保组件销毁/重建后从服务端恢复。
    await page.evaluate(() => {
      history.pushState({}, '', '/login')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.getByRole('heading', { name: '欢迎回来' })).toBeVisible()
    await page.evaluate(() => {
      history.pushState({}, '', '/interview/42')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.locator('.message.candidate').filter({ hasText: '先保存，再进行评估。' })).toHaveCount(1)
    await expect(page.getByText('回答已保存，AI 评估中')).toBeVisible()
    await expect(page.locator('.answer-composer textarea')).toBeDisabled()

    // 同一答案还必须覆盖真实浏览器刷新：后端状态仍是唯一恢复来源。
    await page.reload({ waitUntil: 'domcontentloaded' })
    await expect(page.locator('.message.candidate').filter({ hasText: '先保存，再进行评估。' })).toHaveCount(1)
    await expect(page.getByText('回答已保存，AI 评估中')).toBeVisible()
    await expect(page.locator('.answer-composer textarea')).toBeDisabled()
    expect(submitCount).toBe(1)

    // 人为放行评估：由相同服务端消息 ID 更新评分，按轮询读回。
    items.find(item => item.id === messageId).score = 8.5
    items.find(item => item.id === messageId).feedback = '覆盖了接口幂等与事务约束。'
    items.find(item => item.id === messageId).evaluation = { status: 'completed', score: 8.5 }
    currentQuestionIndex = 1
    items.push({
      id: 21, role: 'interviewer', content: '下一题：如何排查数据库连接池耗尽？',
      question_index: 1, score: null, feedback: null, evaluation: {}, created_at: '2026-12-16T08:02:00Z'
    })
    // The route reads current array state on every poll; the next question index advances with the same response.
    const score = page.locator('.feedback-message .bubble-score-value')
    await expect(score).toHaveText('8.5 / 10', { timeout: 7000 })
    await expect(score).toBeVisible()
    await expect(page.locator('.message.interviewer .bubble-content').getByText('下一题：如何排查数据库连接池耗尽？', { exact: true })).toBeVisible()
    await expect(page.locator('.message.candidate').filter({ hasText: '先保存，再进行评估。' })).toHaveCount(1)
    expect(submitCount).toBe(1)
  })

  test('服务端未确认时保留原文并标为未确认，刷新后可安全重试', async ({ page }) => {
    const items = initialMessages()
    let submitCount = 0
    await page.route('**/api/v1/interviews/42/messages', route =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(messagesPayload(items)) })
    )
    await page.route('**/api/v1/interviews/42/answer/stream', async route => {
      submitCount += 1
      if (submitCount === 1) {
        // 不写入消息，模拟网络/服务异常发生在服务端确认之前。
        await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ message: '暂时不可用' }) })
        return
      }
      items.push({
        id: 30, role: 'candidate', content: '保留在本地的原文。', question_index: 0,
        score: null, feedback: null, evaluation: { status: 'pending', stage: 'initial_evaluation' },
        created_at: '2026-12-16T08:03:00Z'
      })
      await route.fulfill({
        status: 200, contentType: 'text/event-stream',
        body: `data: ${JSON.stringify({ type: 'accepted', message_id: 30, question_index: 0, evaluation: { status: 'pending', stage: 'initial_evaluation' } })}\n\n`
      })
    })

    await page.goto(`${BASE}/interview/42`, { waitUntil: 'commit' })
    const composer = page.locator('.answer-composer textarea')
    await composer.fill('保留在本地的原文。')
    await page.getByRole('button', { name: '发送回答' }).click()
    await expect(page.getByText('提交未确认，原文已保留；安全重试不会重复保存')).toBeVisible()
    await expect(composer).toHaveValue('保留在本地的原文。')

    await page.reload({ waitUntil: 'commit' })
    await expect(page.getByText('提交未确认，原文已保留；安全重试不会重复保存')).toBeVisible()
    await expect(composer).toHaveValue('保留在本地的原文。')
    await page.getByRole('button', { name: '安全重试提交' }).click()
    await expect(page.getByText('回答已保存，AI 评估中')).toBeVisible()
    await expect(page.locator('.message.candidate').filter({ hasText: '保留在本地的原文。' })).toHaveCount(1)
    expect(submitCount).toBe(2)
  })
})
