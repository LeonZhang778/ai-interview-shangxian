<template>
  <div class="legal-page">
    <div class="legal-inner">
      <div class="legal-nav">
        <router-link to="/" class="legal-back">
          <BaseIcon name="chevron-left" :size="15" />返回首页
        </router-link>
      </div>

      <header class="legal-header">
        <p class="legal-kicker">PRIVACY POLICY</p>
        <h1 class="legal-title">隐私政策</h1>
        <p class="legal-meta">生效日期：2026 年 1 月 1 日 · 最近更新：2026 年 12 月 19 日</p>
      </header>

      <div class="legal-body">
        <p class="legal-lead">
          智面 AI（以下简称「本平台」）是一款 AI 模拟面试练习工具。我们清楚简历、面试回答属于高度隐私的内容，
          因此本政策尽量用直白的话说明：我们收集什么、为什么收集、存在哪里、你可以怎么删除。
        </p>

        <section class="legal-section">
          <h2>一、我们收集哪些信息</h2>

          <h3>1. 你主动提供的信息</h3>
          <ul>
            <li><strong>账号信息</strong>：邮箱地址、密码（以不可逆哈希形式存储，我们无法看到明文）、昵称。</li>
            <li><strong>简历文件</strong>：你上传的 PDF / Word 简历，用于解析你的经历并生成针对性问题。</li>
            <li><strong>面试内容</strong>：你在模拟面试中的文字或语音回答，以及由此生成的分析与评估报告。</li>
            <li><strong>学习内容</strong>：你创建的学习笔记、错题记录、收藏。</li>
            <li><strong>社区内容</strong>：你主动投稿的面经、复盘分享。</li>
          </ul>

          <h3>2. 使用过程中自动产生的信息</h3>
          <ul>
            <li>登录状态、访问页面类型、操作时间等技术日志，用于排查故障与保障安全。</li>
            <li>访问统计只记录页面模板，不记录网址参数或分享令牌。IP 地址与访问会话标识以加密密钥生成的摘要保存，用于去重。配置本地地址库时，可根据公网 IP 在本地估算国家和省级地区，不向外部定位服务发送 IP。</li>
            <li>浏览器类型、屏幕尺寸等设备信息，用于适配页面显示。</li>
          </ul>

          <p class="legal-note">
            我们<strong>不会</strong>收集你的通讯录、GPS 等精确位置、身份证号、银行卡等与面试练习无关的信息。
          </p>
        </section>

        <section class="legal-section">
          <h2>二、我们为什么需要这些信息</h2>
          <ul>
            <li><strong>核心功能</strong>：简历内容与面试回答是生成问题、评分与反馈的必要输入，没有这些信息就无法提供模拟面试服务。</li>
            <li><strong>账号安全</strong>：邮箱用于登录、找回密码与安全通知。</li>
            <li><strong>服务改进</strong>：聚合并去除身份标识后，统计功能使用情况以优化产品。</li>
          </ul>
          <p class="legal-note">
            我们<strong>不会</strong>将你的简历、面试回答、评估报告出售、出租给任何第三方，也不会用于投放广告。
          </p>
        </section>

        <section class="legal-section">
          <h2>三、AI 处理说明</h2>
          <p>
            本平台使用第三方大语言模型服务来分析你的简历与面试回答。提交给模型的内容仅包含完成分析所必需的部分，
            并在传输过程中加密。根据我们的配置，模型提供方不会将这些数据用于训练其模型。
          </p>
          <p>
            AI 生成的评估结果<strong>仅供参考</strong>，不构成任何录用决定或专业建议。请勿完全依赖 AI 结论做重大职业决策。
          </p>
        </section>

        <section class="legal-section">
          <h2>四、信息如何存储与保护</h2>
          <ul>
            <li>数据存储在位于中国境内的服务器。</li>
            <li>密码使用不可逆哈希算法存储，即使数据库泄露也无法还原明文密码。</li>
            <li>全站使用 HTTPS 加密传输。</li>
            <li>内部访问遵循最小权限原则，操作留有审计日志。</li>
          </ul>
          <p class="legal-note">
            需要说明的是：任何系统都无法保证绝对安全。若不幸发生数据泄露事件，我们会在确认后 72 小时内通过站内公告与邮件通知受影响用户。
          </p>
        </section>

        <section class="legal-section">
          <h2>五、信息保留期限</h2>
          <ul>
            <li><strong>账号信息</strong>：自账号创建起保留，直到你注销账号。</li>
            <li><strong>注销确认邮件</strong>：注销后，我们仅为发送确认邮件临时保留收件邮箱，发送成功后即从待发送记录中删除。若发送失败，我们会在注销后 24 小时内重试，超时后不再发送，并在下一次清理时删除记录。服务中断时，清理将在恢复后执行。</li>
            <li><strong>简历与面试记录</strong>：保留至你主动删除，或注销账号时一并删除。</li>
            <li><strong>技术日志</strong>：保留 90 天后自动清理。</li>
          </ul>
        </section>

        <section class="legal-section">
          <h2>六、你的权利</h2>
          <p>对你在本平台的数据，你始终拥有以下权利：</p>
          <ul>
            <li><strong>查看</strong>：在「个人资料」「我的面经」「学习笔记」等页面查看你提交的内容。</li>
            <li><strong>更正</strong>：随时修改昵称、头像等信息。</li>
            <li><strong>删除</strong>：可逐条删除面试记录、简历、笔记；也可注销账号清除账号及关联数据。注销确认邮件的收件邮箱按第五节处理。</li>
            <li><strong>撤回同意</strong>：可随时停止使用相关功能，或注销账号。</li>
            <li><strong>导出</strong>：如需导出你的数据副本，可通过下方联系方式申请，我们会在 15 个工作日内提供。</li>
          </ul>
        </section>

        <section class="legal-section">
          <h2>七、Cookie 与本地存储</h2>
          <p>
            我们使用浏览器本地存储（localStorage）保存你的登录凭证与主题偏好（深色/浅色）。
            另保存随机访问会话标识，24 小时后再次访问时更新，用于本站访问统计，不用于跨站跟踪。清除浏览器数据会导致需要重新登录。
          </p>
        </section>

        <section class="legal-section">
          <h2>八、未成年人保护</h2>
          <p>
            本平台面向求职与职业发展场景。若你未满 14 周岁，请在监护人陪同下使用，并由监护人代为同意本政策。
          </p>
        </section>

        <section class="legal-section">
          <h2>九、政策更新</h2>
          <p>
            本政策若发生实质性变更，我们会在站内公告中提前告知，并更新页面顶部的「最近更新」日期。
            继续使用本平台即表示你接受更新后的政策。
          </p>
        </section>

        <section class="legal-section">
          <h2>十、联系我们</h2>
          <p>
            对本政策有任何疑问，或需要行使上述权利，可通过以下方式联系：
          </p>
          <ul>
            <li>邮箱：<a :href="'mailto:' + contactEmail">{{ contactEmail }}</a></li>
          </ul>
          <p class="legal-note">我们会在收到请求后 15 个工作日内答复。</p>
        </section>
      </div>

      <footer class="legal-footer">
        <router-link to="/terms">用户协议</router-link>
        <span aria-hidden="true">·</span>
        <router-link to="/">返回首页</router-link>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import BaseIcon from '../components/BaseIcon.vue'
import { getSiteInfo } from '../api/config'

const contactEmail = ref('1448203623@qq.com')

onMounted(async () => {
  try {
    const res = await getSiteInfo()
    const info = res?.data?.data || res?.data || {}
    if (info.contact_email) contactEmail.value = info.contact_email
  } catch (e) {
    /* 后端不可用时保留默认邮箱 */
  }
})
</script>

<style scoped>
.legal-page {
  min-height: 100vh;
  background: var(--bg);
  color: var(--text-primary);
  padding: 48px 20px 80px;
}

.legal-inner {
  max-width: var(--container-reading);
  margin: 0 auto;
}

.legal-nav { margin-bottom: 32px; }

.legal-back {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--text-muted);
  text-decoration: none;
  font-size: 13px;
  transition: color .18s;
}
.legal-back:hover { color: var(--accent-primary); }

.legal-kicker {
  margin: 0 0 10px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: .14em;
  color: var(--accent-primary);
}

.legal-title {
  margin: 0 0 12px;
  font-family: var(--serif);
  font-size: clamp(28px, 4vw, 40px);
  font-weight: 600;
  line-height: 1.25;
  letter-spacing: -.01em;
}

.legal-meta {
  margin: 0 0 40px;
  padding-bottom: 24px;
  border-bottom: 1px solid var(--border-default);
  font-size: 13px;
  color: var(--text-muted);
}

.legal-body { font-size: 15px; line-height: 1.85; }

.legal-lead {
  margin: 0 0 32px;
  padding: 16px 20px;
  border-left: 3px solid var(--accent-primary);
  background: var(--bg-surface);
  border-radius: var(--radius-md);
  color: var(--text-secondary);
}

.legal-section { margin-bottom: 36px; }

.legal-section h2 {
  margin: 0 0 14px;
  font-size: 19px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--text-primary);
}

.legal-section h3 {
  margin: 20px 0 10px;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-secondary);
}

.legal-section p { margin: 0 0 12px; color: var(--text-secondary); }

.legal-section ul {
  margin: 0 0 14px;
  padding-left: 22px;
}
.legal-section li {
  margin-bottom: 8px;
  color: var(--text-secondary);
}
.legal-section li::marker { color: var(--text-muted); }

.legal-section strong { color: var(--text-primary); font-weight: 700; }

.legal-section a {
  color: var(--accent-primary);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.legal-note {
  margin: 12px 0 0;
  padding: 12px 16px;
  background: var(--bg-surface);
  border-radius: var(--radius-md);
  font-size: 14px;
  color: var(--text-muted);
}

.legal-footer {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 48px;
  padding-top: 24px;
  border-top: 1px solid var(--border-default);
  font-size: 13px;
  color: var(--text-muted);
}
.legal-footer a { color: var(--text-muted); text-decoration: none; }
.legal-footer a:hover { color: var(--accent-primary); }

.legal-back:focus-visible,
.legal-section a:focus-visible,
.legal-footer a:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
  border-radius: 3px;
}

@media (max-width: 640px) {
  .legal-page { padding: 32px 16px 56px; }
  .legal-body { font-size: 14px; }
  .legal-lead { padding: 14px 16px; }
}
</style>