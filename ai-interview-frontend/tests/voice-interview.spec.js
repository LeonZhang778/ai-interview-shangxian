import { test, expect } from '@playwright/test'

test.use({ permissions: ['microphone'], launchOptions: {
  executablePath: process.env.PLAYWRIGHT_CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  args: ['--use-fake-device-for-media-stream']
} })
const button = (page, name) => page.getByRole('button', { name, exact: true })
const initial = { revision: 0, index: 0, prompt: '谈谈你做过的一个项目？', follow_up: false, finished: false }
const ok = (route, data) => route.fulfill({ json: { code: 200, data } })
const say = (page, text, final = true) => page.evaluate(([text, isFinal]) => {
  window.recognition.onresult({ resultIndex: 0, results: [{ isFinal, 0: { transcript: text } }] })
}, [text, final])
const endLine = page => page.evaluate(() => window.line.onend())
async function finishSpeech(page) {
  await endLine(page)
  await page.clock.fastForward(500)
}
async function enter(page, { record = false, interrupt = false } = {}) {
  await page.goto('/interview/42/live')
  await expect(page.getByText('先试试声音')).toBeVisible()
  expect(await page.evaluate(() => !!window.recognition)).toBe(false)
  const option = page.getByRole('checkbox', { name: /允许开口打断/ })
  await expect(option).not.toBeChecked()
  if (interrupt) await option.check()
  if (record) await page.getByRole('checkbox', { name: /在本机录制/ }).check()
  await button(page, '检测麦克风').click()
  await button(page, '接通面试').click()
  await expect(button(page, '静音')).toBeVisible()
}

test.beforeEach(async ({ page }) => {
  await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ contentType: 'text/css', body: '' }))
  await page.route('**/uploads/**', route => route.fulfill({ status: 404 }))
  await page.addInitScript(() => {
    localStorage.setItem('token', 'synthetic-e2e-token')
    localStorage.setItem('userId', '1')
    localStorage.setItem('interview-avatar-assignments', JSON.stringify({ 42: '/interviewers/interviewer-1.webp' }))
    window.lines = []
    window.SpeechRecognition = class {
      start() { window.recognition = this }
      abort() { window.recognition = null }
    }
    speechSynthesis.speak = line => { window.line = line; window.lines.push(line.text); line.onstart?.() }
    speechSynthesis.cancel = () => { window.line = null }
  })
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    const resume = { resume_id: 7, file_name: 'cv.pdf', target_position: '后端开发', status: 'completed', parsed_content: { name: '候选人' } }
    if (path.endsWith('/resumes')) return ok(route, [resume])
    if (path.endsWith('/resumes/7')) return ok(route, resume)
    if (path.endsWith('/auth/me')) return ok(route, { id: 1 })
    if (path.endsWith('/messages')) return ok(route, { mode: 'voice', status: 'in_progress', target_position: '后端开发', voice: initial })
    if (path.endsWith('/report')) return ok(route, { report_status: 'pending' })
    return ok(route, [])
  })
})

for (const mode of ['text', 'voice']) {
  test(`选择 ${mode} 再创建面试，候场不占用面试名额`, async ({ page }) => {
    const starts = []
    await page.route('**/interviews/start', route => {
      starts.push(route.request().postDataJSON().mode)
      return ok(route, { interview_id: 42 })
    })
    if (mode === 'text') await page.route('**/messages', route => ok(route, { mode, items: [], total_questions: 3, status: 'in_progress' }))
    await page.goto('/resume/upload')
    await button(page, '用这份简历开始面试').click()
    await button(page, '开始面试').click()
    await expect(page.getByText('是否进入沉浸式面试体验？')).toBeVisible()
    expect(starts).toHaveLength(0)
    if (mode === 'voice') {
      await button(page, '是，进入候场室').click()
      await expect(button(page, '接通面试')).toBeDisabled()
      await page.getByRole('checkbox', { name: /允许开口打断/ }).check()
      await button(page, '试听面试官').click()
      await button(page, '检测麦克风').click()
      await expect(button(page, '接通面试')).toBeEnabled()
      expect(starts).toHaveLength(0)
      await button(page, '接通面试').click()
      await expect(button(page, '暂停面试')).toBeVisible()
      await expect(page.getByText(/可直接开口打断/)).toBeVisible()
      await expect(page.locator('textarea, .top-sticky')).toHaveCount(0)
    } else {
      await button(page, '否，使用文字面试').click()
      await expect(page.locator('.answer-composer textarea')).toBeVisible()
    }
    expect(starts).toEqual([mode])
  })
}

test('权限拒绝不接通，可安全退出', async ({ page }) => {
  await page.addInitScript(() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(new Error('denied')) })
  await page.goto('/interview/42/live')
  await button(page, '检测麦克风').click()
  await expect(page.getByRole('alert')).toContainText('浏览器权限')
  await expect(button(page, '接通面试')).toBeDisabled()
  await button(page, '返回工作台').click()
  await expect(page).toHaveURL(/dashboard$/)
})

test('打断、半句保护、重试同一轮、追问及提前结束', async ({ page }) => {
  const turns = []
  await page.route('**/voice-turn', route => {
    turns.push(route.request().postDataJSON())
    if (turns.length === 1) return route.abort()
    if (turns.length === 2) return ok(route, { ...initial, prompt: '你具体负责哪一块？', revision: 1, follow_up: true })
    return ok(route, { finished: true, revision: 2 })
  })
  await page.clock.install()
  await enter(page, { interrupt: true })
  await say(page, initial.prompt)
  expect(await page.evaluate(() => !!window.line)).toBe(true)
  await say(page, '我做', false)
  expect(await page.evaluate(() => !!window.line)).toBe(false)
  await say(page, '我做了一个')
  await page.clock.fastForward(5000)
  expect(turns).toHaveLength(0)
  await say(page, '订单系统')
  await page.clock.fastForward(3800)
  await button(page, '重试保存').click()
  await expect(page.locator('.speaker')).toContainText('追问')
  await endLine(page)
  await expect(page.getByRole('heading', { name: '你具体负责哪一块？' })).toBeVisible()
  expect(turns[0]).toEqual({ revision: 0, action: 'answer', answer: '我做了一个订单系统' })
  expect(turns[1]).toEqual(turns[0])
  await say(page, '支付模块')
  await button(page, '结束面试').click()
  await button(page, '确认结束并生成报告').click()
  await expect(page).toHaveURL(/42\/report$/)
  expect(turns[2]).toEqual({ revision: 1, action: 'finish', answer: '支付模块' })
  expect(await page.evaluate(() => !!window.recognition)).toBe(false)
})

test('超长回答可恢复，不陷入重复提交；切到后台停止识别', async ({ page }) => {
  const turns = []
  await page.route('**/voice-turn', route => {
    turns.push(route.request().postDataJSON())
    return route.fulfill({ status: 400, json: { message: '本题累计回答过长', data: { reason: 'voice_limit' } } })
  })
  await page.clock.install()
  await enter(page)
  await finishSpeech(page)
  await say(page, '答'.repeat(5001))
  await page.clock.fastForward(3800)
  await expect(page.getByRole('alert')).toContainText('5000')
  expect(turns).toHaveLength(0)
  await button(page, '继续面试').click()
  await finishSpeech(page)
  await say(page, '用租约保证互斥')
  await page.clock.fastForward(3800)
  await expect(page.getByRole('alert')).toContainText('本题累计回答过长')
  expect(turns).toEqual([{ revision: 0, action: 'answer', answer: '用租约保证互斥' }])
  await button(page, '继续面试').click()
  await page.evaluate(() => {
    Object.defineProperty(document, 'hidden', { value: true, configurable: true })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await expect(page.getByRole('alert')).toContainText('已切到后台')
  expect(await page.evaluate(() => !!window.recognition)).toBe(false)
})

test('静音、鼓励不重复、确认静默再自动暂停，识别异常可恢复', async ({ page }) => {
  await page.clock.install()
  await enter(page)
  await button(page, '静音').click()
  await finishSpeech(page)
  await page.clock.fastForward(40000)
  expect(await page.evaluate(() => window.lines.length)).toBe(1)
  await button(page, '开启麦克风').click()
  await say(page, '让我想想')
  await page.clock.fastForward(9000)
  const reassurance = await page.evaluate(() => window.line.text)
  expect(reassurance).not.toEqual(initial.prompt)
  await finishSpeech(page)
  await page.clock.fastForward(16000)
  expect(await page.evaluate(() => window.line.text)).toContain('？')
  await finishSpeech(page)
  await say(page, '听得', false)
  await say(page, '听得到')
  await finishSpeech(page)
  await expect(page.locator('h1')).toHaveText(initial.prompt)
  await page.clock.fastForward(16000)
  await finishSpeech(page)
  await page.clock.fastForward(19000)
  await expect(page.getByText('面试已暂停', { exact: true })).toBeVisible()
  await button(page, '继续面试').click()
  await finishSpeech(page)
  await say(page, '再说一遍')
  await finishSpeech(page)
  await expect(page.locator('h1')).toHaveText(initial.prompt)
  await page.evaluate(() => window.recognition.onerror({ error: 'network' }))
  await expect(page.getByRole('alert')).toContainText('网络中断')
  await button(page, '继续面试').click()
  await expect(button(page, '静音')).toBeVisible()
  expect(await page.evaluate(text => window.lines.filter(line => line === text).length, reassurance)).toBe(1)
})

test('手机端接通、语音补充和跳过，录音只供本地下载', async ({ page }) => {
  const turns = []
  await page.route('**/voice-turn', route => {
    turns.push(route.request().postDataJSON())
    return ok(route, { ...initial, revision: turns.length, index: 1, prompt: '请介绍第二个项目。', finished: turns.length === 3 })
  })
  await page.setViewportSize({ width: 390, height: 844 })
  await enter(page, { record: true })
  await expect(page.getByText('本机录音中')).not.toBeVisible()
  await endLine(page)
  await expect(page.getByText('本机录音中')).toBeVisible()
  await expect(button(page, '结束面试')).toBeInViewport({ ratio: 1 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await say(page, '我负责了订单系统')
  await expect.poll(() => page.evaluate(() => window.line?.text)).toBe('请介绍第二个项目。')
  await endLine(page)
  await expect(page.getByText('本机录音中')).toBeVisible()
  await expect(page.locator('h1')).toHaveText('请介绍第二个项目。')
  await say(page, '我想补充')
  await endLine(page)
  await expect(page.locator('h1')).toContainText('补充')
  await expect(page.getByText('本机录音中')).toBeVisible()
  await say(page, '还负责支付系统')
  await expect.poll(() => turns.length).toBe(2)
  await expect.poll(() => page.evaluate(() => window.lines.length)).toBe(4)
  await expect.poll(() => page.evaluate(() => window.line?.text)).toBe('请介绍第二个项目。')
  await endLine(page)
  await expect(page.getByText('本机录音中')).toBeVisible()
  await expect(page.locator('h1')).toHaveText('请介绍第二个项目。')
  await say(page, '跳过这题')
  await expect(page.getByText('下载我的录音')).toHaveAttribute('href', /^blob:/)
  expect(turns.map(t => t.action)).toEqual(['answer', 'supplement', 'skip'])
  await button(page, '查看面试报告').click()
  await expect(page).toHaveURL(/42\/report$/)
})

test('外放模式隔离读题、尾音和过期识别回调，暂停期间不重启', async ({ page }) => {
  const turns = []
  await page.route('**/voice-turn', route => {
    turns.push(route.request().postDataJSON())
    return ok(route, { ...initial, revision: 1 })
  })
  await page.clock.install()
  await enter(page)
  const listening = () => page.evaluate(() => !!window.recognition)
  expect(await listening()).toBe(false)
  await button(page, '静音').click()
  await button(page, '开启麦克风').click()
  expect(await listening()).toBe(false)
  await endLine(page)
  await page.clock.fastForward(200)
  expect(await listening()).toBe(false)
  await page.clock.fastForward(300)
  expect(await listening()).toBe(true)
  await page.evaluate(() => {
    window.lateResult = window.recognition.onresult
    window.lateEnd = window.recognition.onend
  })
  await button(page, '重复问题').click()
  expect(await listening()).toBe(false)
  await page.evaluate(() => {
    window.lateResult({ resultIndex: 0, results: [{ isFinal: true, 0: { transcript: '谈谈你做过的衣个项目' } }] })
    window.lateEnd()
  })
  await page.clock.fastForward(5000)
  expect(await listening()).toBe(false)
  await endLine(page)
  await button(page, '暂停面试').click()
  await page.clock.fastForward(5000)
  expect(await listening()).toBe(false)
  expect(turns).toHaveLength(0)
  await button(page, '继续面试').click()
  await finishSpeech(page)
  await say(page, '只记录我自己的回答')
  await page.clock.fastForward(3800)
  await expect.poll(() => turns).toEqual([{ revision: 0, action: 'answer', answer: '只记录我自己的回答' }])
})

test('字幕按朗读边界推进，缺失事件时渐显，长问题只展示末三行且可展开', async ({ page }) => {
  const prompt = '请介绍项目背景，然后讲讲你负责了哪些模块以及如何解决其中的难点。'.repeat(9)
  await page.route('**/messages', route => ok(route, { mode: 'voice', voice: { ...initial, prompt } }))
  await page.clock.install()
  await enter(page)
  const title = page.locator('h1')
  await expect(title).not.toHaveText(prompt)
  await page.evaluate(() => window.line.onboundary({ name: 'word', charIndex: 16, charLength: 2 }))
  await expect(title).toHaveText(prompt.slice(0, 18))
  await page.clock.runFor(350)
  await expect(title).toHaveText(prompt.slice(0, 18))
  await page.clock.runFor(350)
  const length = (await title.textContent()).length
  expect(length).toBeGreaterThan(18)
  expect(length).toBeLessThan(prompt.length)
  await page.evaluate(() => window.line.onboundary({ name: 'word', charIndex: 241, charLength: 1 }))
  await button(page, '展开已读内容').click()
  expect(await title.evaluate(el => el.scrollTop)).toBe(0)
  await expect(title).toHaveText(prompt.slice(0, 242))
  await button(page, '收起').click()
  await finishSpeech(page)
  await expect(title).toHaveText(prompt)
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 810 })
    await expect.poll(() => title.evaluate(el => {
      const css = getComputedStyle(el)
      return parseFloat(css.fontSize) <= 20 && el.clientHeight <= 3 * parseFloat(css.lineHeight) + 1 &&
        el.scrollTop > 0 && el.scrollHeight - el.scrollTop - el.clientHeight <= 1
    })).toBe(true)
    await button(page, '展开全文').click()
    await expect(button(page, '收起')).toHaveAttribute('aria-expanded', 'true')
    expect(await title.evaluate(el => el.scrollTop)).toBe(0)
    await button(page, '收起').click()
    await expect(button(page, '结束面试')).toBeInViewport({ ratio: 1 })
  }
})
