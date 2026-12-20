import { test, expect } from '@playwright/test'

const BASE = process.env.E2E_BASE_URL || 'http://127.0.0.1:8000'

test.describe('简历上传页面界面', () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      localStorage.setItem('token', 'synthetic-e2e-token')
      localStorage.setItem('refreshToken', 'synthetic-refresh-token')
      localStorage.setItem('userId', '1')
      localStorage.setItem('userEmail', 'e2e@example.test')
      localStorage.setItem('userName', 'E2E 用户')
    })

    await page.route('**/api/v1/auth/me', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 200,
        message: 'Success',
        data: { id: 1, email: 'e2e@example.test', first_name: 'E2E', last_name: '用户', avatar: null }
      })
    }))
    await page.route('**/api/v1/notifications/unread-count', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ code: 200, message: 'Success', data: { count: 0 } })
    }))
    await page.route('**/api/v1/announcements**', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ code: 200, message: 'Success', data: { items: [] } })
    }))
    await page.route('**/api/v1/resumes', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ code: 200, message: 'Success', data: [] })
    }))
    await page.goto(`${BASE}/resume/upload`)
  })

  test('桌面端分栏展示上传区和完整宽度的岗位表单', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1000 })
    await expect(page.getByRole('heading', { name: /让每一次练习.*更接近目标/ })).toBeVisible()
    await expect(page.getByRole('heading', { name: '上传简历' })).toBeVisible()
    await expect(page.getByRole('heading', { name: '设定面试方向' })).toBeVisible()

    const layout = page.locator('.resume-form-layout')
    const upload = page.locator('.resume-upload-section')
    const position = page.locator('.position-section')
    await expect(layout).toHaveCSS('display', 'grid')
    expect((await position.boundingBox()).x).toBeGreaterThan((await upload.boundingBox()).x)

    const card = await page.locator('.resume-card').boundingBox()
    const input = await page.getByLabel('目标岗位').boundingBox()
    const textarea = await page.getByLabel('岗位描述 可选').boundingBox()
    expect(input.width).toBeGreaterThan(400)
    expect(input.x).toBeGreaterThan(card.x)
    expect(input.x + input.width).toBeLessThanOrEqual(card.x + card.width + 1)
    expect(textarea.width).toBeGreaterThan(400)
    expect(textarea.width).toBeGreaterThan(input.width * 0.9)
  })

  test('手机端上下排列且没有横向溢出', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(page.getByRole('heading', { name: '上传简历' })).toBeVisible()
    await expect(page.getByRole('heading', { name: '设定面试方向' })).toBeVisible()

    const upload = await page.locator('.resume-upload-section').boundingBox()
    const position = await page.locator('.position-section').boundingBox()
    expect(position.y).toBeGreaterThanOrEqual(upload.y + upload.height)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
    await expect(page.locator('.bug-report-wrapper')).toBeHidden()
    expect((await page.getByLabel('目标岗位').boundingBox()).width).toBeGreaterThan(300)
    expect((await page.getByLabel('岗位描述 可选').boundingBox()).width).toBeGreaterThan(300)
  })

  test('展示已选文件，允许移除和重新选择', async ({ page }) => {
    const fileInput = page.locator('#resume-file-input')
    await fileInput.setInputFiles({
      name: 'frontend-resume.pdf',
      mimeType: 'application/pdf',
      buffer: Buffer.from('%PDF-1.4 sample')
    })

    await expect(page.getByText('frontend-resume.pdf')).toBeVisible()
    await expect(page.getByRole('button', { name: '移除简历' })).toBeEnabled()
    await page.getByRole('button', { name: '移除简历' }).click()
    await expect(page.getByText('frontend-resume.pdf')).toHaveCount(0)
    await expect(page.getByText('单个文件最大 30 MB')).toBeVisible()
  })

  test('拖放 PDF 后可直接开始下一步', async ({ page }) => {
    await page.locator('.upload-area').evaluate((element) => {
      const transfer = new DataTransfer()
      transfer.items.add(new File(['%PDF-1.4 sample'], 'dropped-resume.pdf', { type: 'application/pdf' }))
      element.dispatchEvent(new DragEvent('drop', {
        bubbles: true,
        cancelable: true,
        dataTransfer: transfer
      }))
    })
    await expect(page.getByText('dropped-resume.pdf')).toBeVisible()
    await expect(page.getByRole('button', { name: /上传并开始面试|用这份简历开始面试/ })).toBeEnabled()
  })

  test('拒绝不支持的文件并提示填写必填岗位', async ({ page }) => {
    await page.locator('#resume-file-input').setInputFiles({
      name: 'resume.exe',
      mimeType: 'application/octet-stream',
      buffer: Buffer.from('not a resume')
    })
    await expect(page.locator('#resume-upload-error')).toContainText('文件格式不支持')
    await expect(page.getByRole('button', { name: /上传并开始面试|用这份简历开始面试/ })).toBeEnabled()

    await page.locator('#resume-file-input').setInputFiles({
      name: 'resume.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('candidate experience')
    })
    await page.getByRole('button', { name: /上传并开始面试|用这份简历开始面试/ }).click()
    await expect(page.locator('#resume-upload-error')).toContainText('请先填写目标岗位')
    await expect(page.getByLabel('目标岗位')).toBeFocused()
  })

  test('展示用户自己的历史简历，并可使用已解析完成的简历', async ({ page }) => {
    await page.route('**/api/v1/resumes', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 200,
        message: 'Success',
        data: [{
          resume_id: 7,
          file_name: 'candidate-resume.pdf',
          target_position: 'Python 后端开发',
          status: 'completed',
          created_at: '2026-12-16T12:00:00Z'
        }]
      })
    }))
    await page.route('**/api/v1/resumes/7', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 200,
        message: 'Success',
        data: {
          resume_id: 7,
          status: 'completed',
          file_name: 'candidate-resume.pdf',
          target_position: 'Python 后端开发',
          parsed_content: { name: '候选人', skills: ['Python'] },
          analysis: { summary: '简历和岗位匹配良好' }
        }
      })
    }))
    await page.reload()

    await expect(page.getByRole('heading', { name: '我的简历' })).toBeVisible()
    await expect(page.getByText('candidate-resume.pdf')).toBeVisible()
    await page.getByRole('button', { name: '用这份简历开始面试' }).click()
    await expect(page.getByRole('heading', { name: '简历解析完成' })).toBeVisible()
    await expect(page.getByText('候选人')).toBeVisible()
  })

  test('历史失败简历可以重新解析并显示成功结果', async ({ page }) => {
    await page.route('**/api/v1/resumes', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 200,
        message: 'Success',
        data: [{
          resume_id: 8,
          file_name: 'failed-resume.pdf',
          target_position: '后端开发',
          status: 'failed',
          created_at: '2026-12-16T12:00:00Z'
        }]
      })
    }))
    await page.route('**/api/v1/resumes/8/retry', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ code: 200, message: 'Success', data: { resume_id: 8, status: 'parsing' } })
    }))
    await page.route('**/api/v1/resumes/8', route => route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        code: 200,
        message: 'Success',
        data: {
          resume_id: 8,
          status: 'completed',
          file_name: 'failed-resume.pdf',
          target_position: '后端开发',
          parsed_content: { name: '候选人' },
          analysis: { summary: '解析完成' }
        }
      })
    }))
    await page.reload()

    await expect(page.getByText('解析失败', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: '重新解析' }).click()
    await expect(page.getByRole('heading', { name: '简历解析完成' })).toBeVisible({ timeout: 10_000 })
    await expect(page.getByText('候选人')).toBeVisible()
  })
})
