/**
 * 面试状态机统一出口。
 *
 * 此前 01-面试记录 / 03-面试进行页 / 04-面试报告 / 03-复盘 各自推断状态，
 * 同一场面试会出现「已完成」「面试结束！」「评估中/待定」「暂无报告」4 种说法。
 * 这里根据后端唯一事实（status + report_status + overall_score）推导出唯一状态，
 * 各页面只调用本文件，不再自行拼状态文案。
 *
 * 取值：
 *   in_progress —— 问答进行中
 *   evaluating  —— 问答已结束，综合分未齐（有回答仍在评估/评估失败）
 *   generating  —— 报告后台生成中
 *   failed      —— 报告生成失败，可重试
 *   completed   —— 综合分齐备且报告可读
 */

export const INTERVIEW_STATE = {
  IN_PROGRESS: 'in_progress',
  EVALUATING: 'evaluating',
  GENERATING: 'generating',
  FAILED: 'failed',
  COMPLETED: 'completed',
}

/** 把任意一条面试记录（列表项 / 报告 / 消息接口返回）归一到唯一状态。 */
export function resolveInterviewState(interview) {
  if (!interview) return INTERVIEW_STATE.IN_PROGRESS
  if (interview.status !== 'completed') return INTERVIEW_STATE.IN_PROGRESS

  const reportStatus = interview.report_status || 'ready'
  if (reportStatus === 'failed') return INTERVIEW_STATE.FAILED
  if (reportStatus === 'pending') return INTERVIEW_STATE.GENERATING

  // report 已就绪，但综合分还没齐：说明仍有回答在评估或评估失败。
  // 此时报告内容（维度分、优势/不足）可能已有，但分数不完整，不能当「已完成」展示。
  const score = interview.overall_score
  if (score === null || score === undefined || Number.isNaN(Number(score))) {
    return INTERVIEW_STATE.EVALUATING
  }
  return INTERVIEW_STATE.COMPLETED
}

/** 状态展示配置：图标 + 文字 + 颜色三编码（不让颜色成为唯一信息载体）。 */
export const STATE_META = {
  [INTERVIEW_STATE.IN_PROGRESS]: {
    label: '进行中',
    icon: 'clock',
    tone: 'info',
    cta: '继续面试',
    desc: '面试尚未结束，可以接着作答。',
  },
  [INTERVIEW_STATE.EVALUATING]: {
    label: '评估中',
    icon: 'clock',
    tone: 'warning',
    cta: '查看进度',
    desc: '问答已结束，部分回答仍在评估，综合分暂未齐。',
  },
  [INTERVIEW_STATE.GENERATING]: {
    label: '生成报告中',
    icon: 'clock',
    tone: 'warning',
    cta: '查看进度',
    desc: '问答已结束，评估报告正在后台生成。',
  },
  [INTERVIEW_STATE.FAILED]: {
    label: '报告生成失败',
    icon: 'alert-triangle',
    tone: 'danger',
    cta: '重试生成',
    desc: '报告生成时服务抖动，可重新生成。',
  },
  [INTERVIEW_STATE.COMPLETED]: {
    label: '已完成',
    icon: 'check-circle',
    tone: 'success',
    cta: '查看报告',
    desc: '评分与报告均已就绪。',
  },
}

export function stateMeta(interview) {
  return STATE_META[resolveInterviewState(interview)] || STATE_META[INTERVIEW_STATE.IN_PROGRESS]
}

/** 是否已有「可阅读的完整结论」：只有 completed 才允许展示综合分并称「已完成」。 */
export function isReportReadable(interview) {
  return resolveInterviewState(interview) === INTERVIEW_STATE.COMPLETED
}

/** 报告页正文是否可展示（生成中/失败时不要展示半成品）。 */
export function hasReportBody(interview) {
  const state = resolveInterviewState(interview)
  return state === INTERVIEW_STATE.COMPLETED || state === INTERVIEW_STATE.EVALUATING
}
