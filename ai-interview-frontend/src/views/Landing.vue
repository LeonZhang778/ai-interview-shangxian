<template>
  <div class="landing">

    <!-- ① Hero — 编辑杂志左右分栏 -->
    <section class="hero">
      <div class="hero-left">
        <span class="hero-kicker">INTERVIEW TRAINING</span>
        <h1 class="hero-title">面试，<br>不靠运气。</h1>
        <p class="hero-desc">上传简历，AI 解析你的背景，出针对你的题，给你真实的评分。</p>
        <div class="hero-actions">
          <template v-if="authStore.isLoggedIn">
            <router-link to="/dashboard" class="btn-text">进入工作台 →</router-link>
            <router-link to="/resume/upload" class="btn-text btn-text--secondary">开始新面试</router-link>
          </template>
          <template v-else>
            <button class="btn-text" @click="handleGuest" :disabled="guestLoading">
              {{ guestLoading ? '进入中…' : '免费体验 →' }}
            </button>
            <router-link to="/register" class="btn-text btn-text--secondary">注册账号</router-link>
          </template>
        </div>
        <p class="hero-stat">已服务 <strong>{{ userCount }}</strong> 位用户 · <strong>{{ interviewCount }}</strong> 次模拟面试</p>
      </div>
      <div class="hero-right" aria-hidden="true">
        <img src="/landing/hero-01.jpg" alt="" class="hero-photo" />
        <div class="hero-photo-placeholder" aria-hidden="true"></div>
      </div>
    </section>

    <!-- ② Statement — 一句话大字 -->
    <section class="statement">
      <p class="statement-text">面试不是天赋，<br>是可以练出来的。</p>
    </section>

    <!-- ③ Three Scenes — 三阶段 -->
    <section class="scenes">
      <div class="scene">
        <div class="scene-photo-wrap">
          <img src="/landing/scene-before.jpg" alt="简历与笔" class="scene-photo" />
          <div class="scene-photo-placeholder scene-ph--before" aria-hidden="true"></div>
        </div>
        <div class="scene-body">
          <span class="scene-label">面试前</span>
          <p class="scene-desc">解析简历，明确岗位方向，生成贴近你经历的问题。</p>
        </div>
      </div>
      <div class="scene">
        <div class="scene-photo-wrap">
          <img src="/landing/scene-during.jpg" alt="对话场景" class="scene-photo" />
          <div class="scene-photo-placeholder scene-ph--during" aria-hidden="true"></div>
        </div>
        <div class="scene-body">
          <span class="scene-label">面试中</span>
          <p class="scene-desc">AI 面试官逐题追问，实时评分，训练表达结构和临场反应。</p>
        </div>
      </div>
      <div class="scene">
        <div class="scene-photo-wrap">
          <img src="/landing/scene-after.jpg" alt="阅读报告" class="scene-photo" />
          <div class="scene-photo-placeholder scene-ph--after" aria-hidden="true"></div>
        </div>
        <div class="scene-body">
          <span class="scene-label">面试后</span>
          <p class="scene-desc">结构化评分报告，优劣势清单，结合面经和笔记持续复盘。</p>
        </div>
      </div>
    </section>

    <!-- ④ Product Shot — 评分报告截图 -->
    <section class="product-shot">
      <div class="product-shot-inner">
        <div class="product-frame">
          <img src="/screenshots/shot-report.png" alt="智面 AI 评分报告" class="product-img"
               onerror="this.style.display='none';this.nextElementSibling.style.display='flex'" />
          <div class="product-placeholder" style="display:none">
            <span class="product-placeholder-text">评分报告截图</span>
          </div>
        </div>
        <p class="product-caption">每次面试结束后，你会得到一份结构化评分报告 — 六个维度，逐题点评，给出录用建议。</p>
      </div>
    </section>

    <!-- ⑤ CTA -->
    <section class="cta">
      <h2 class="cta-title">上传简历，开始第一次练习</h2>
      <p class="cta-sub">无需注册，三分钟完成一次完整模拟面试</p>
      <template v-if="authStore.isLoggedIn">
        <router-link to="/resume/upload" class="btn-solid">开始新面试</router-link>
      </template>
      <button v-else class="btn-solid" @click="handleGuest" :disabled="guestLoading">
        {{ guestLoading ? '进入中…' : '开始体验' }}
      </button>
    </section>

    <!-- ⑥ Footer -->
    <footer class="footer">
      <p>{{ siteName }} &copy; 2026</p>
      <p class="footer-links">
        <router-link to="/experiences">面经广场</router-link>
        <router-link to="/learning-notes">学习笔记</router-link>
        <router-link to="/login">登录</router-link>
        <router-link to="/register">注册</router-link>
        <a :href="`mailto:${contactEmail || '1448203623@qq.com'}`">反馈</a>
      </p>
      <p v-if="icpNumber" class="footer-icp">{{ icpNumber }}</p>
    </footer>

  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { guestLogin } from '../api/auth'
import { getSiteInfo } from '../api/config'

const router = useRouter()
const authStore = useAuthStore()
const guestLoading = ref(false)
const userCount = ref('100+')
const interviewCount = ref('500+')
const siteName = ref('智面 AI')
const contactEmail = ref('')
const icpNumber = ref('')
const hasScreenshot = ref(true)

onMounted(async () => {
  try {
    const info = await getSiteInfo()
    if (info.site_name) siteName.value = info.site_name
    if (info.icp_number) icpNumber.value = info.icp_number
    if (info.contact_email) contactEmail.value = info.contact_email
    if (info.seo_title) document.title = info.seo_title
  } catch { /* use defaults */ }
})

async function handleGuest() {
  guestLoading.value = true
  try {
    if (authStore.isLoggedIn && authStore.isGuest) {
      router.push('/dashboard')
      return
    }
    const data = await guestLogin()
    authStore.setAuth(data)
    router.push('/dashboard')
  } catch {
    router.push('/login')
  } finally {
    guestLoading.value = false
  }
}
</script>

<style scoped>
/* ============================================================
   Landing — 编辑风格改版
   配色 token 在 style.css :root 定义，这里只用 --land-* 局部变量
   ============================================================ */
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;700&display=swap');

.landing {
  --serif: 'Noto Serif SC', 'Songti SC', 'SimSun', serif;
  --land-bg: #0D0F14;
  --land-surface: #131620;
  --land-card: #1A1D2A;
  --land-text: #E8E4DC;
  --land-muted: #9A9690;
  --land-accent: #C8902A;
  --land-border: #252836;

  background: var(--land-bg);
  color: var(--land-text);
  min-height: 100vh;
  overflow-x: hidden;
}

:root[data-theme="light"] .landing {
  --land-bg: #F5F3EE;
  --land-surface: #EFEDE8;
  --land-card: #FFFFFF;
  --land-text: #1A1714;
  --land-muted: #6B6560;
  --land-accent: #A66F10;
  --land-border: #DDD9D2;
}

/* ① HERO --------------------------------------------------- */
.hero {
  display: grid;
  grid-template-columns: 45fr 55fr;
  min-height: calc(100vh - 56px);
}

.hero-left {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 80px clamp(28px, 5vw, 80px);
  animation: hero-in 0.7s ease both;
}

@keyframes hero-in {
  from { opacity: 0; transform: translateY(20px); }
  to   { opacity: 1; transform: translateY(0); }
}

@media (prefers-reduced-motion: reduce) {
  .hero-left { animation: none; }
}

.hero-kicker {
  display: block;
  margin-bottom: 24px;
  font-size: 11px;
  font-weight: 400;
  letter-spacing: 0.18em;
  color: var(--land-muted);
  font-family: Inter, sans-serif;
}

.hero-title {
  margin: 0 0 24px;
  font-family: var(--serif);
  font-size: clamp(44px, 5.5vw, 72px);
  font-weight: 700;
  line-height: 1.12;
  letter-spacing: -0.02em;
  color: var(--land-text);
}

.hero-desc {
  margin: 0 0 36px;
  max-width: 400px;
  font-size: 16px;
  line-height: 1.75;
  color: var(--land-muted);
}

.hero-actions {
  display: flex;
  align-items: center;
  gap: 28px;
  margin-bottom: 40px;
  flex-wrap: wrap;
}

/* 文字型按钮 */
.btn-text {
  background: none;
  border: none;
  border-bottom: 1px solid var(--land-text);
  padding: 0 0 3px;
  font-size: 15px;
  font-weight: 500;
  color: var(--land-text);
  cursor: pointer;
  text-decoration: none;
  transition: opacity 0.15s;
  border-radius: 0;
}
.btn-text:hover:not(:disabled) { opacity: 0.6; }
.btn-text:disabled { opacity: 0.4; cursor: not-allowed; }
.btn-text--secondary {
  color: var(--land-muted);
  border-bottom-color: var(--land-muted);
}

.hero-stat {
  font-size: 13px;
  color: var(--land-muted);
}
.hero-stat strong { color: var(--land-text); font-weight: 600; }

/* Hero 右侧照片 */
.hero-right {
  position: relative;
  overflow: hidden;
}

.hero-photo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  z-index: 1;
}

.hero-photo-placeholder {
  position: absolute;
  inset: 0;
  background: linear-gradient(160deg, #1E2535 0%, #0D0F14 55%, #231B10 100%);
  z-index: 0;
}

/* ② STATEMENT ---------------------------------------------- */
.statement {
  padding: 120px clamp(28px, 8vw, 140px);
  border-top: 1px solid var(--land-border);
}

.statement-text {
  margin: 0;
  font-family: var(--serif);
  font-size: clamp(32px, 5vw, 68px);
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.025em;
  color: var(--land-text);
  max-width: 14em;
}

/* ③ SCENES -------------------------------------------------- */
.scenes {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  border-top: 1px solid var(--land-border);
}

.scene {
  border-right: 1px solid var(--land-border);
}
.scene:last-child { border-right: none; }

.scene-photo-wrap {
  position: relative;
  height: 320px;
  overflow: hidden;
  background: var(--land-surface);
}

.scene-photo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  z-index: 1;
  transition: transform 0.5s ease;
}
.scene:hover .scene-photo { transform: scale(1.03); }

.scene-photo-placeholder {
  position: absolute;
  inset: 0;
  z-index: 0;
}

.scene-ph--before {
  background: linear-gradient(170deg, #1C1810 0%, #2A2218 50%, #342C1E 100%);
}
.scene-ph--during {
  background: linear-gradient(170deg, #101420 0%, #161C2C 50%, #1E2438 100%);
}
.scene-ph--after {
  background: linear-gradient(170deg, #101810 0%, #161E14 50%, #1C261A 100%);
}

.scene-body {
  padding: 24px 28px 36px;
}

.scene-label {
  display: block;
  margin-bottom: 10px;
  font-size: 11px;
  letter-spacing: 0.14em;
  color: var(--land-accent);
  font-weight: 600;
  font-family: Inter, sans-serif;
}

.scene-desc {
  margin: 0;
  font-size: 14px;
  line-height: 1.75;
  color: var(--land-muted);
}

/* ④ PRODUCT SHOT ------------------------------------------- */
.product-shot {
  padding: 100px clamp(20px, 5vw, 60px);
  background: var(--land-surface);
  border-top: 1px solid var(--land-border);
}

.product-shot-inner {
  max-width: 900px;
  margin: 0 auto;
}

.product-frame {
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--land-border);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
}

.product-img {
  display: block;
  width: 100%;
  height: auto;
}

.product-placeholder {
  height: 480px;
  background: var(--land-card);
  display: flex;
  align-items: center;
  justify-content: center;
}

.product-placeholder-text {
  font-size: 14px;
  color: var(--land-muted);
}

.product-caption {
  margin: 24px 0 0;
  text-align: center;
  font-size: 14px;
  line-height: 1.75;
  color: var(--land-muted);
  max-width: 56em;
  margin-inline: auto;
}

/* ⑤ CTA ---------------------------------------------------- */
.cta {
  padding: 120px clamp(28px, 8vw, 140px);
  border-top: 1px solid var(--land-border);
}

.cta-title {
  margin: 0 0 14px;
  font-family: var(--serif);
  font-size: clamp(28px, 3.5vw, 48px);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.2;
  color: var(--land-text);
  max-width: 16em;
}

.cta-sub {
  margin: 0 0 40px;
  font-size: 15px;
  color: var(--land-muted);
}

/* 实心主按钮 */
.btn-solid {
  display: inline-block;
  padding: 14px 32px;
  background: var(--land-accent);
  color: #fff;
  border: none;
  border-radius: 4px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: opacity 0.15s;
}
.btn-solid:hover:not(:disabled) { opacity: 0.85; }
.btn-solid:disabled { opacity: 0.5; cursor: not-allowed; }

/* ⑥ FOOTER ------------------------------------------------- */
.footer {
  padding: 36px clamp(28px, 5vw, 80px);
  border-top: 1px solid var(--land-border);
  font-size: 13px;
  color: var(--land-muted);
}

.footer-links {
  margin-top: 10px;
  display: flex;
  gap: 20px;
  flex-wrap: wrap;
}

.footer-links a {
  color: var(--land-muted);
  text-decoration: none;
  transition: color 0.15s;
}
.footer-links a:hover { color: var(--land-text); }

.footer-icp {
  margin-top: 10px;
  font-size: 11px;
}

/* ============================================================
   RESPONSIVE
   ============================================================ */
@media (max-width: 900px) {
  .scenes {
    grid-template-columns: 1fr;
  }
  .scene { border-right: none; border-bottom: 1px solid var(--land-border); }
  .scene:last-child { border-bottom: none; }
}

@media (max-width: 768px) {
  .hero {
    grid-template-columns: 1fr;
    min-height: auto;
  }
  .hero-right {
    height: 56vw;
    min-height: 220px;
    order: -1;
  }
  .hero-photo, .hero-photo-placeholder { position: absolute; }
  .hero-left { padding: 40px 20px 56px; }
  .statement { padding: 72px 20px; }
  .cta { padding: 72px 20px; }
  .product-shot { padding: 60px 20px; }
  .footer { padding: 32px 20px; }
}

@media (max-width: 480px) {
  .hero-title { font-size: 36px; }
  .statement-text { font-size: 28px; }
  .cta-title { font-size: 26px; }
}
</style>
