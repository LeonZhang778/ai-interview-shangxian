<template>
  <div class="legal-page">
    <div class="legal-inner">
      <div class="legal-nav">
        <router-link to="/" class="legal-back">
          <BaseIcon name="chevron-left" :size="15" />返回首页
        </router-link>
      </div>

      <header class="legal-header">
        <p class="legal-kicker">TERMS OF SERVICE</p>
        <h1 class="legal-title">用户协议</h1>
        <p class="legal-meta">生效日期：2026 年 1 月 1 日 · 最近更新：2026 年 12 月 18 日</p>
      </header>

      <div class="legal-body">
        <p class="legal-lead">
          使用智面 AI 前，请花几分钟阅读本协议。它说明了你可以如何使用本服务、哪些行为不被允许，
          以及 AI 评估结果的效力边界。注册或使用即表示你同意本协议。
        </p>

        <section class="legal-section">
          <h2>一、服务内容</h2>
          <p>本平台提供 AI 模拟面试练习服务，包括但不限于：</p>
          <ul>
            <li>简历解析与针对性面试问题生成；</li>
            <li>模拟面试问答与 AI 评估报告；</li>
            <li>学习笔记、错题记录、闪卡复习等复盘工具；</li>
            <li>面经分享与浏览等社区功能。</li>
          </ul>
          <p class="legal-note">
            我们可能根据运营情况调整、新增或下线部分功能，重大变更会提前在站内公告中说明。
          </p>
        </section>

        <section class="legal-section">
          <h2>二、账号规则</h2>
          <ul>
            <li>你应使用真实、有效的邮箱注册，并妥善保管密码。</li>
            <li>账号仅限本人使用，不得转让、出借、出租或出售。</li>
            <li>因你自身保管不善导致的账号被盗、信息泄露，责任由你承担。</li>
            <li>发现账号异常应立即通过下方联系方式告知我们。</li>
            <li>你可随时注销账号，注销后账号数据不可恢复。</li>
          </ul>
        </section>

        <section class="legal-section">
          <h2>三、AI 评估结果的效力边界</h2>
          <p class="legal-callout">
            请特别注意：本平台的评分、评语与建议均由 AI 生成，<strong>仅供参考</strong>。
          </p>
          <ul>
            <li>AI 评估<strong>不构成</strong>任何录用决定、职业资格认定或专业顾问意见。</li>
            <li>AI 可能产生不准确、不完整甚至错误的判断，请结合自身情况独立判断。</li>
            <li>请勿仅凭 AI 结论做出辞职、拒绝offer等重大决定。</li>
            <li>对同一份回答，不同时间的评估结果可能存在差异，这是模型特性所致。</li>
          </ul>
        </section>

        <section class="legal-section">
          <h2>四、用户内容与行为规范</h2>
          <p>你对通过本平台提交的内容（简历、回答、笔记、面经等）负责，并承诺不包含以下内容：</p>
          <ul>
            <li>违反法律法规、危害国家安全或社会公共利益的内容；</li>
            <li>侵犯他人隐私、名誉、知识产权的内容（如未经许可披露他人信息、抄袭他人面经）；</li>
            <li>虚假、欺诈性内容（如伪造工作经历、编造面经误导他人）；</li>
            <li>色情、暴力、赌博、恐怖主义或教唆犯罪的内容；</li>
            <li>广告、垃圾信息、恶意链接；</li>
            <li>含有病毒、木马或其他破坏性代码的内容。</li>
          </ul>
          <p>
            你保证对自己提交的内容拥有合法权利。若内容涉及第三方权益，你应已获得必要授权。
          </p>
        </section>

        <section class="legal-section">
          <h2>五、内容授权</h2>
          <p>
            你提交的简历、面试回答与评估报告仅用于向你提供服务，我们不会公开展示。
          </p>
          <p>
            你主动投稿的社区内容（面经、复盘分享），你保留著作权，同时授予本平台在全球范围内免费、
            非独占的展示、存储与分发许可，用于在本平台内呈现该内容。你可随时删除投稿，删除后该许可终止。
          </p>
        </section>

        <section class="legal-section">
          <h2>六、禁止行为</h2>
          <p>使用本服务时，你不得：</p>
          <ul>
            <li>使用爬虫、脚本等自动化手段批量抓取平台内容或调用接口；</li>
            <li>绕过用量限制、尝试破解或逆向工程本服务；</li>
            <li>对平台发起攻击、扫描漏洞、进行压力测试（如需安全测试请先联系我们授权）；</li>
            <li>利用本服务从事任何违法违规活动；</li>
            <li>冒充他人身份或虚假注册。</li>
          </ul>
          <p class="legal-note">
            违反上述规定的，我们有权视情节采取限制功能、暂停服务或封禁账号等措施。
          </p>
        </section>

        <section class="legal-section">
          <h2>七、知识产权</h2>
          <p>
            本平台的界面设计、源代码、商标、文案及 AI 提示词体系等，其知识产权归本平台所有。
            未经书面许可，不得复制、修改、传播或用于商业用途。
          </p>
          <p>
            「智面 AI」名称与标识为本平台商标，未经许可不得使用。
          </p>
        </section>

        <section class="legal-section">
          <h2>八、服务变更与中断</h2>
          <ul>
            <li>因系统维护、升级或不可抗力导致的服务中断，我们会尽力提前公告。</li>
            <li>我们不承诺服务永久不间断、无错误。第三方 AI 服务故障可能导致评估功能暂时不可用。</li>
            <li>若服务终止，我们会提前 30 天公告，并提供数据导出或删除的窗口期。</li>
          </ul>
        </section>

        <section class="legal-section">
          <h2>九、免责声明</h2>
          <p>
            本服务按「现状」提供。在法律允许的最大范围内，我们不对以下情况承担责任：
          </p>
          <ul>
            <li>因依赖 AI 评估结果而产生的求职、职业决策后果；</li>
            <li>因你自身操作不当、账号保管不善造成的损失；</li>
            <li>因不可抗力、第三方服务故障导致的损失。</li>
          </ul>
        </section>

        <section class="legal-section">
          <h2>十、协议变更</h2>
          <p>
            我们可能适时修订本协议。实质性变更会提前在站内公告中告知，并更新页面上方的「最近更新」日期。
            变更生效后继续使用本服务，即视为你接受修订后的协议。若不同意，请停止使用并注销账号。
          </p>
        </section>

        <section class="legal-section">
          <h2>十一、法律适用与争议解决</h2>
          <p>
            本协议适用中华人民共和国法律。因本协议产生的争议，双方应友好协商解决；
            协商不成的，任一方可向本平台所在地有管辖权的人民法院提起诉讼。
          </p>
        </section>

        <section class="legal-section">
          <h2>十二、联系我们</h2>
          <p>对本协议有疑问，或需行使相关权利，可通过以下方式联系：</p>
          <ul>
            <li>邮箱：<a :href="'mailto:' + contactEmail">{{ contactEmail }}</a></li>
          </ul>
        </section>
      </div>

      <footer class="legal-footer">
        <router-link to="/privacy">隐私政策</router-link>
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

.legal-callout {
  margin: 0 0 14px;
  padding: 14px 18px;
  border-left: 3px solid var(--accent-primary);
  background: var(--bg-surface);
  border-radius: var(--radius-md);
  font-size: 15px;
  color: var(--text-secondary);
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