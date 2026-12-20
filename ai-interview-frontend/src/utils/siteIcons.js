// 站点图标（扁平彩色小插画）由后端 `/uploads/icons/<name>.png` 提供，
// 生成脚本见 ai-interview-backend/scripts/generate_site_icons.py。
//
// 这里在运行期拼接 URL，而不是在模板里写静态 `src="/uploads/icons/x.png"`：
// 静态 src 会被 Vite 当作模块在构建期解析，构建机没有本地图片副本时会直接失败；
// 运行期 URL 在开发环境走后端代理，在生产环境走 Nginx `/uploads/` 反代。
const ICON_BASE = '/uploads/icons'

export function siteIcon(name) {
  return `${ICON_BASE}/${name}.png`
}
