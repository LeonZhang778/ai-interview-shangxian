/**
 * 统一日期/时间格式化出口。
 *
 * 全站此前有 6 套并存的日期格式（2026/12/17 19:53:34、12/16 21:50、
 * 12-17 20:30:40、仅时分秒、后端直出等），各视图各自复制 formatDate。
 * 这里集中处理，固定 Asia/Shanghai 时区，避免依赖浏览器 locale。
 */

const TZ = 'Asia/Shanghai'

const DATE_TIME_FMT = new Intl.DateTimeFormat('zh-CN', {
  timeZone: TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false
})

const DATE_FMT = new Intl.DateTimeFormat('zh-CN', {
  timeZone: TZ,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit'
})

function toDate(value) {
  if (!value) return null
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

/**
 * 完整日期时间：2026-12-18 17:50
 * 用于列表、详情、元信息。
 */
export function formatDateTime(value, fallback = '') {
  const date = toDate(value)
  if (!date) return fallback
  // Intl 输出形如 "2026/12/18 17:50"，统一成短横线，跨浏览器更稳定
  return DATE_TIME_FMT.format(date).replace(/\//g, '-')
}

/**
 * 仅日期：2026-12-18
 */
export function formatDate(value, fallback = '') {
  const date = toDate(value)
  if (!date) return fallback
  return DATE_FMT.format(date).replace(/\//g, '-')
}

/**
 * 相对时间：刚刚 / 3 分钟前 / 2 小时前 / 5 天前，超过 30 天回落为日期。
 * 用于公告、通知等信息流。
 */
export function formatRelative(value, fallback = '') {
  const date = toDate(value)
  if (!date) return fallback
  const diffMs = Date.now() - date.getTime()
  const minute = 60 * 1000
  const hour = 60 * minute
  const day = 24 * hour

  if (diffMs < 0) return formatDateTime(value, fallback)
  if (diffMs < minute) return '刚刚'
  if (diffMs < hour) return `${Math.floor(diffMs / minute)} 分钟前`
  if (diffMs < day) return `${Math.floor(diffMs / hour)} 小时前`
  if (diffMs < 30 * day) return `${Math.floor(diffMs / day)} 天前`
  return formatDate(value, fallback)
}