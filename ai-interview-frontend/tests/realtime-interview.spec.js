import { test, expect } from '@playwright/test'

test.use({ permissions: ['microphone'], launchOptions: {
  executablePath: process.env.PLAYWRIGHT_CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  args: ['--use-fake-device-for-media-stream']
} })
const button = (page, name) => page.getByRole('button', { name, exact: true })
const prompt = '请你详细介绍一下在上一个项目里承担的具体职责。'
async function setup(page, { seconds = 2, done = true } = {}) {
  const log = { prompt, seconds, controls: [], frames: [], errors: [], starts: [], index: 0, draft: '', connections: 0 }
  page.on('pageerror', e => log.errors.push(e.message))
  await page.route('https://fonts.googleapis.com/**', route => route.fulfill({ contentType: 'text/css', body: '' }))
  await page.route('**/uploads/**', route => route.fulfill({ status: 404 }))
  await page.addInitScript(() => {
    localStorage.setItem('token', 'synthetic-e2e-token')
    localStorage.setItem('userId', '1')
    delete window.webkitSpeechRecognition
    delete window.SpeechRecognition
    delete window.speechSynthesis
  })
  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    const ok = data => route.fulfill({ json: { code: 200, data } })
    const resume = { resume_id: 7, file_name: 'cv.pdf', target_position: '后端开发', status: 'completed', parsed_content: { name: '候选人' } }
    if (path.endsWith('/resumes')) return ok([resume])
    if (path.endsWith('/resumes/7')) return ok(resume)
    if (path.endsWith('/auth/me')) return ok({ id: 1 })
    if (path.endsWith('/voice-capabilities')) return ok({ realtime: true })
    if (path.endsWith('/interviews/start')) {
      log.starts.push(route.request().postDataJSON())
      return ok({ interview_id: 42 })
    }
    if (path.endsWith('/messages')) return ok({ mode: 'voice', realtime: true, total_questions: 2,
      status: 'in_progress', target_position: '后端开发', voice: { index: log.index, prompt } })
    if (path.endsWith('/live/ticket')) return ok({ ticket: 'single-use-ticket' })
    if (path.endsWith('/report')) return ok({ report_status: 'pending' })
    return ok([])
  })
  await page.routeWebSocket('**/api/v1/interviews/42/live', ws => {
    const send = (type, data) => ws.send(JSON.stringify({ type, ...data }))
    log.send = send
    log.play = duration => ws.send(Buffer.alloc(48000 * duration))
    log.drop = () => ws.close()
    ws.onMessage(msg => {
      if (typeof msg !== 'string') return log.frames.push(msg.length)
      log.controls.push(msg)
      if (msg === 'single-use-ticket') {
        log.connections++
        send('session.ready', { state: { index: log.index, prompt: log.prompt, opening: log.opening, draft: log.draft } })
        if (log.seconds) log.play(log.seconds)
        if (done) send('assistant.audio_done')
      } else if (msg === 'interrupt') send('assistant.interrupted')
      else if (msg.startsWith('played:') || msg === 'finish') {
        if (msg.startsWith('played:')) { log.index++; log.draft = '' }
        send('session.advanced', { state: { index: log.index, finished: msg === 'finish' || log.index === 2 } })
      }
    })
  })
  return log
}
async function enter(page, options = {}) {
  if (!options.fromResume) await page.goto('/interview/42/live')
  if (options.headset) await page.getByRole('checkbox', { name: /允许开口打断/ }).check()
  if (options.record) await page.getByRole('checkbox', { name: /在本机录制/ }).check()
  await button(page, '检测扬声器').click()
  await button(page, '检测麦克风').click()
  await button(page, '接通面试').click()
  await expect(button(page, '静音')).toBeEnabled()
}

test('实时模式不依赖浏览器语音识别，检测失败可重试，外放播放和尾音期间隔离麦克风', async ({ page }) => {
  const log = await setup(page)
  await page.route('**/voice-capabilities', route => route.abort(), { times: 1 })
  await page.goto('/resume/upload')
  for (const name of ['用这份简历开始面试', '开始面试', '是，进入候场室', '重新检查']) await button(page, name).click()
  await enter(page, { fromResume: true })
  expect(log.starts).toMatchObject([{ mode: 'voice', realtime: true }])
  const caption = page.locator('.caption')
  await expect(caption).not.toBeEmpty()
  expect((await caption.textContent()).length).toBeLessThan(prompt.length)
  await expect(caption).toHaveText(prompt)
  expect(log.frames).toHaveLength(0)
  await expect.poll(() => log.frames.length).toBeGreaterThan(2)
  expect(new Set(log.frames)).toEqual(new Set([640]))
  await button(page, '静音').click()
  await expect.poll(() => log.controls).toContain('mute')
  const count = log.frames.length
  await page.waitForTimeout(150)
  expect(log.frames).toHaveLength(count)
  await button(page, '开启麦克风').click()
  await expect.poll(() => log.frames.length).toBeGreaterThan(count)
  expect(log.errors).toEqual([])
})

test('无音频时仍能读题和回答，手机长字幕可滚动，宽屏人像铺满且无题目侧栏', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 780 })
  const log = await setup(page, { seconds: 0 })
  log.prompt = prompt.repeat(12)
  await enter(page)
  const question = page.locator('.caption')
  await expect(question).toHaveText(log.prompt)
  await expect(question).toBeInViewport()
  expect(await question.evaluate(el => el.clientHeight > 0 && el.scrollHeight > el.clientHeight)).toBe(true)
  await expect(page.getByRole('alert')).toContainText('未收到朗读音频')
  await expect(page.getByRole('status')).toHaveText('正在听')
  await expect.poll(() => log.controls).toContain('listening')
  await expect.poll(() => log.frames.length).toBeGreaterThan(0)
  await page.setViewportSize({ width: 1440, height: 650 })
  expect(await page.locator('.portrait').boundingBox()).toEqual({ x: 0, y: 0, width: 1440, height: 650 })
  await expect(page.locator('.question,.actions,.progress,.transcript,.answer')).toHaveCount(0)
  for (const name of ['重复问题', '下一题', '跳过这题']) await expect(button(page, name)).toHaveCount(0)
  await expect(button(page, '结束面试')).toBeInViewport({ ratio: 1 })
  log.send('user.transcript.final', { id: 'hi', draft: '', text: '你好，听得见吗？' })
  await expect(question).toHaveText('你好，听得见吗？')
  log.send('assistant.text.final', { id: 'hi-reply', text: '听得到，请说。' })
  log.play(.4)
  log.send('assistant.audio_done', { id: 'hi-reply' })
  await expect(question).toHaveText('听得到，请说。')
  expect(log.errors).toEqual([])
})

test('分段转写按快照更新，超时恢复操作且只提交已保存的回答', async ({ page }) => {
  const log = await setup(page, { seconds: 0.2 })
  await enter(page)
  await expect.poll(() => log.controls).toContain('listening')
  await expect(button(page, '结束面试')).toBeEnabled()
  log.send('user.transcript.final', { id: 'test', draft: '' })
  log.send('user.transcript.final', { id: 'ok', draft: '我负责订单' })
  await expect(page.locator('.caption')).toHaveText('我负责订单')
  log.send('user.speech_started', { id: 'stuck' })
  await expect(button(page, '结束面试')).toBeDisabled()
  for (const text of ['测', '测试', '测试系统']) {
    log.send('user.transcript.delta', { id: 'stuck', snapshot: true, text })
  }
  await expect(page.locator('.caption')).toHaveText('测试系统')
  const listens = () => log.controls.filter(c => c === 'listening').length
  const before = listens()
  log.send('user.transcript.failed', { id: 'stuck', message: '这段转写超时，未保存。' })
  await expect(page.getByRole('alert')).toContainText('转写超时')
  await expect(page.locator('.caption')).toBeEmpty()
  await expect.poll(listens).toBeGreaterThan(before)
  await button(page, '结束面试').click()
  await button(page, '确认结束并生成报告').click()
  await expect.poll(() => log.controls).toContain('finish')
  expect(log.errors).toEqual([])
})

test('手动打断、只读实时转写、换题重连、结束确认后查看报告', async ({ page }) => {
  const log = await setup(page, { done: false })
  await enter(page)
  await button(page, '打断面试官').click()
  await expect.poll(() => log.controls).toContain('interrupt')
  await expect(page.getByText('正在听', { exact: true })).toBeVisible()
  log.send('user.speech_started')
  log.send('user.transcript.delta', { id: 'u1', text: '负责订单' })
  await expect(page.locator('.caption')).toContainText('负责订单')
  await expect(button(page, '结束面试')).toBeDisabled()
  await expect(page.locator('textarea')).toHaveCount(0)
  log.send('user.transcript.final', { id: 'u1', draft: '负责订单模块' })
  log.prompt = '你如何处理支付异常？'
  log.seconds = .3
  handoff(log, 'transition')
  await expect.poll(() => log.connections).toBe(2)
  await expect(page.locator('.caption')).toHaveText(log.prompt)
  await button(page, '结束面试').click()
  await button(page, '继续面试').click()
  await button(page, '结束面试').click()
  await button(page, '确认结束并生成报告').click()
  await expect(page).toHaveURL(/42\/report$/)
  expect(log.connections).toBe(2)
  expect(log.errors).toEqual([])
})

test('耳机可直接打断，断线恢复已保存回答，本机分段录音，手机无横向溢出', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 780 })
  const log = await setup(page, { seconds: 5 })
  await enter(page, { headset: true, record: true })
  await expect.poll(() => log.frames.length).toBeGreaterThan(10)
  await expect(button(page, '打断面试官')).toBeVisible()
  log.send('user.speech_started', { id: 'a' })
  await expect(button(page, '打断面试官')).toHaveCount(0)
  log.draft = '已经转写的部分'
  log.send('user.transcript.final', { id: 'a', draft: log.draft })
  await expect(page.locator('.caption')).toContainText(log.draft)
  await log.drop()
  await expect(page.getByText('面试已暂停')).toBeVisible()
  await expect(page.getByRole('link', { name: /下载我的录音/ })).toBeVisible()
  await button(page, '重新接通').click()
  await expect(button(page, '暂停面试')).toBeEnabled()
  await expect(page.locator('.caption')).not.toContainText(log.draft)
  await button(page, '结束面试').click()
  await expect(button(page, '确认结束并生成报告')).toBeEnabled()
  await button(page, '继续面试').click()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await button(page, '暂停面试').click()
  await expect(page.getByText('面试已暂停')).toBeVisible()
  expect(log.errors).toEqual([])
})

test('首轮只有音频，后续回复按播放进度显示独立字幕，不被迟到的结束事件覆盖', async ({ page }) => {
  const log = await setup(page, { seconds: 0.5 })
  await enter(page)
  const caption = page.locator('.caption')
  await expect(caption).toHaveText(prompt)
  const text = '可以具体说说你负责的订单模块吗？'
  log.send('assistant.text.delta', { id: 'follow', text: text.slice(0, 6) })
  log.send('assistant.done', { id: 'initial' })
  await expect(caption).toBeEmpty()
  log.play(2)
  log.send('assistant.text.delta', { id: 'follow', text: text.slice(6) })
  log.send('assistant.audio_done', { id: 'follow' })
  await expect(caption).not.toBeEmpty()
  const partial = await caption.textContent()
  expect(text.startsWith(partial)).toBe(true)
  expect(partial.length).toBeLessThan(text.length)
  await expect(caption).toHaveText(text)
  expect(log.errors).toEqual([])
})

test('追问播完再开始计时，扬声器防回声，静音与转写中不计时，长时间无回应可重新接通', async ({ page }) => {
  const log = await setup(page, { seconds: .5 })
  await enter(page)
  const listens = () => log.controls.filter(c => c === 'listening').length
  const caption = page.locator('.caption')
  await expect(caption).toHaveText(prompt)
  expect(listens()).toBe(0)
  await expect.poll(listens).toBe(1)
  log.send('user.speech_started', { id: 'u1' })
  log.send('user.transcript.delta', { id: 'u1', text: '订单' })
  await expect(page.locator('.caption')).toContainText('订单')
  expect(listens()).toBe(1)
  log.draft = '我负责订单服务'
  log.send('user.transcript.final', { id: 'u1', draft: log.draft })
  await expect.poll(listens).toBe(2)
  const text = '订单服务如何处理重复请求？'
  log.send('assistant.cue', { kind: 'probe', text })
  await expect(caption).toBeEmpty()
  await expect(page.locator('.question')).toHaveCount(0)
  await expect(page.getByRole('status')).toContainText('收音已关闭')
  const before = log.frames.length
  log.play(1.2)
  log.send('assistant.audio_done', { id: 'probe' })
  await expect(caption).not.toBeEmpty()
  expect((await caption.textContent()).length).toBeLessThan(text.length)
  await expect(caption).toHaveText(text)
  expect(log.frames.length).toBe(before)
  expect(listens()).toBe(2)
  await expect.poll(listens).toBe(3)
  await button(page, '静音').click()
  await expect(page.getByRole('status')).toContainText('静音')
  expect(listens()).toBe(3)
  await button(page, '开启麦克风').click()
  await expect.poll(listens).toBe(4)
  log.send('session.paused', { message: '一段时间没有听到回应，已为你保留进度。' })
  await expect(page.getByRole('alert')).toContainText('保留进度')
  await button(page, '重新接通').click()
  await expect.poll(() => log.connections).toBe(2)
  await expect(button(page, '静音')).toBeEnabled()
  await expect(page.locator('.caption')).toHaveText(prompt)
  expect(log.controls).not.toContain('finish')
  expect(log.errors).toEqual([])
})

test('耳机可提前收音，但读题和提示期间不请求沉默计时', async ({ page }) => {
  const log = await setup(page, { seconds: 2 })
  await enter(page, { headset: true })
  await expect.poll(() => log.frames.length).toBeGreaterThan(3)
  expect(log.controls).not.toContain('listening')
  await expect.poll(() => log.controls).toContain('listening')
  log.send('assistant.cue', { kind: 'hint', text: '先想想你的第一步操作？' })
  log.play(3)
  await expect(button(page, '打断面试官')).toBeVisible()
  log.send('user.speech_started', { id: 'b' })
  await expect(button(page, '打断面试官')).toHaveCount(0)
  expect(log.controls.filter(c => c === 'listening')).toHaveLength(1)
  log.send('user.transcript.final', { id: 'b', draft: '想起来了' })
  await expect.poll(() => log.controls.filter(c => c === 'listening').length).toBe(2)
  expect(log.errors).toEqual([])
})

test('报告生成后呈现追问证据、私密对话及未补答状态，旧题保留原答', async ({ page }) => {
  const log = await setup(page)
  let polls = 0
  const question_scores = [{
    question: prompt, answer: '我负责部署\n采用灰度发布\n错误率升高就回滚', score: 8, source_status: 'validated',
    voice_review: { turns: [
      { kind: 'answer', text: '我负责部署' }, { kind: 'probe', text: '你怎么降低部署风险？' },
      { kind: 'interaction', text: '让我想想' }, { kind: 'hint', text: '想想出问题怎么办？' },
      { kind: 'answer', text: '采用灰度发布' }, { kind: 'probe', text: '什么情况下回滚？' },
      { kind: 'answer', text: '错误率升高就回滚' }
    ], probes: [
      { question: '你怎么降低部署风险？', answered: true, quotes: ['采用灰度发布'], actions: ['说明回滚阈值'] },
      { question: '什么情况下回滚？', answered: true, quotes: ['错误率升高就回滚'], actions: ['说明回滚阈值'] }
    ] }
  }, {
    question: '如何定位故障？', answer: '查看日志', score: 6, source_status: 'validated',
    voice_review: { turns: [{ kind: 'answer', text: '查看日志' }, { kind: 'probe', text: '有哪些线索？' }],
      probe: { question: '有哪些线索？', answered: false, quotes: [], actions: [] } }
  }, { question: '其他项目？', answer: '缓存项目', score: 7, source_status: 'validated' }]
  await page.route('**/api/v1/interviews/42/report', route => route.fulfill({ json: { code: 200, data: ++polls === 1
    ? { report_status: 'pending' }
    : { report_status: 'ready', target_position: '研发', overall_score: 7, report: {
      question_scores, voice_summary: { questions: 2, probes: 3, answered: 2, hints: 1 }
    } } } }))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/interview/42/report')
  await expect(page.getByText('报告生成中', { exact: false }).first()).toBeVisible()
  const summary = page.getByRole('region', { name: '语音互动概览' })
  await expect(summary).toContainText('已补答 2 次', { timeout: 8000 })
  await expect(summary).toContainText('追问 3 次')
  await expect(page.locator('.probe blockquote')).toHaveText(['采用灰度发布', '错误率升高就回滚'])
  await expect(page.getByText('追问后未记录到补答。')).toBeVisible()
  await expect(page.getByText(/说明回滚阈值/)).toBeVisible()
  await expect(page.getByText('让我想想')).not.toBeVisible()
  await page.getByText('查看语音对话').first().click()
  await expect(page.getByText('让我想想')).toBeVisible()
  await expect(page.locator('.voice-review li').filter({ hasText: '我的补答' })).toContainText(['采用灰度发布', '错误率升高就回滚'])
  await page.getByText('查看我的原答').click()
  await expect(page.getByText('缓存项目')).toBeVisible()
  expect(await page.locator('.voice-review').first().evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  expect(log.errors).toEqual([])
})

function handoff(log, id) {
  log.send('assistant.text.final', { id, text: log.index ? '今天的面试就到这里。' : '我们聊下一个问题。' })
  log.play(.8)
  log.send('assistant.audio_done', { id })
  log.send('assistant.handoff', { id, token: id, action: log.index ? 'finish' : 'next' })
}

test('自然转题等本地播完，静音不推进，末题自动进入报告', async ({ page }) => {
  const log = await setup(page, { seconds: .3 })
  log.opening = '你好，很高兴认识你。' + prompt
  await enter(page)
  await expect(page.locator('.caption')).toHaveText(log.opening)
  if (process.env.VOICE_PREVIEW) {
    const desktop = page.viewportSize()
    await page.screenshot({ path: process.env.VOICE_PREVIEW })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({ path: process.env.VOICE_PREVIEW.replace(/\.png$/, '-mobile.png') })
    await page.setViewportSize(desktop)
  }
  log.send('user.transcript.final', { id: 'answer', draft: '负责订单' })
  log.opening = '怎么处理订单超时？'
  handoff(log, 'one')
  await expect(page.locator('.caption')).toHaveText('我们聊下一个问题。')
  expect(log.controls).not.toContain('played:one')
  await button(page, '静音').click()
  await page.waitForTimeout(550)
  expect(log.connections).toBe(1)
  log.send('user.transcript.final', { id: 'answer', duplicate: true, draft: '负责订单' })
  await expect(page.locator('.caption')).toHaveText('我们聊下一个问题。')
  await button(page, '开启麦克风').click()
  await expect.poll(() => log.connections).toBe(2)
  await expect(page.locator('.caption')).toHaveText(log.opening)
  log.send('user.transcript.final', { id: 'answer2', draft: '用延迟队列' })
  handoff(log, 'two')
  await expect(page).toHaveURL(/42\/report$/)
  expect(log.controls.filter(c => c.startsWith('played:'))).toEqual(['played:one', 'played:two'])
  expect(log.controls.some(c => ['next', 'finish', 'skip'].includes(c))).toBe(false)
  expect(log.errors).toEqual([])
})

test('打断已缓存的承接语会取消切题，迟到的转写不覆盖新回复', async ({ page }) => {
  const log = await setup(page, { seconds: .3 })
  await enter(page)
  await expect.poll(() => log.controls).toContain('listening')
  log.send('user.speech_started', { id: 'a' })
  handoff(log, 'cancel')
  log.send('user.transcript.final', { id: 'a', draft: '我负责支付' })
  await expect(page.locator('.caption')).not.toBeEmpty()
  await button(page, '打断面试官').click()
  await expect.poll(() => log.controls).toContain('playback.stopped')
  await expect.poll(() => log.controls.filter(c => c === 'listening').length).toBe(2)
  expect(log.controls).not.toContain('played:cancel')
  expect(log.connections).toBe(1)
})


test('结束语播完即使静音也只挂断一次，释放麦克风并进入报告', async ({ page }) => {
  const log = await setup(page, { seconds: .3 })
  log.index = 1
  await page.addInitScript(() => {
    const media = navigator.mediaDevices
    const open = media.getUserMedia.bind(media)
    media.getUserMedia = async options => {
      const stream = await open(options)
      window.callTrack = stream.getAudioTracks()[0]
      return stream
    }
  })
  await enter(page)
  await expect.poll(() => log.controls).toContain('listening')
  log.send('user.transcript.final', { id: 'a', draft: '完成支付回调' })
  await button(page, '静音').click()
  handoff(log, 'goodbye')
  await expect(page.locator('.caption')).toHaveText('今天的面试就到这里。')
  expect(await page.evaluate(() => window.callTrack.readyState)).toBe('live')
  expect(log.controls).not.toContain('played:goodbye')
  await expect(page).toHaveURL(/42\/report$/)
  expect(await page.evaluate(() => window.callTrack.readyState)).toBe('ended')
  expect(log.controls.filter(c => c.startsWith('played:'))).toEqual(['played:goodbye'])
  expect(log.controls).not.toContain('finish')
  expect(log.errors).toEqual([])
})

test('打断结束语后仍可回答，再次告别缺少音频结束事件也能挂断并保留录音', async ({ page }) => {
  const log = await setup(page, { seconds: .3 })
  log.index = 1
  await enter(page, { record: true })
  await expect.poll(() => log.frames.length).toBeGreaterThan(8)
  log.send('user.transcript.final', { id: 'a', draft: '我负责订单' })
  handoff(log, 'cancel-end')
  await expect(page.locator('.caption')).not.toBeEmpty()
  await button(page, '打断面试官').click()
  await expect.poll(() => log.controls).toContain('playback.stopped')
  await expect.poll(() => log.controls.filter(c => c === 'listening').length).toBe(2)
  log.send('user.transcript.final', { id: 'b', draft: '我负责订单和支付' })
  log.send('assistant.text.final', { id: 'last', text: '本次面试到此结束，再见！' })
  log.play(.4)
  log.send('assistant.handoff', { id: 'last', token: 'end', action: 'finish' })
  await expect(page.getByText('面试已结束', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: /下载我的录音/ })).toBeVisible()
  expect(log.controls.filter(c => c.startsWith('played:'))).toEqual(['played:end'])
  await button(page, '查看面试报告').click()
  await expect(page).toHaveURL(/42\/report$/)
  expect(log.errors).toEqual([])
})
