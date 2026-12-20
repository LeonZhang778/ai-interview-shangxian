// 由 Vite 打包图标并生成带内容指纹的地址，自动适配站点的 base 路径。
export function siteIcon(name) {
  return new URL(`../assets/site-icons/${name}.png`, import.meta.url).href
}
