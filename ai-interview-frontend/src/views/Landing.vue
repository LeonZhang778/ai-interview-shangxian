<template>
  <div class="landing">
    <section class="hero wrap" aria-labelledby="intro">
      <div class="copy">
        <p class="eyebrow"><BaseIcon name="sparkles" :size="18" /> AI 模拟面试</p>
        <h1 id="intro">面试前，<br />先把<span>回答练好<svg viewBox="0 0 300 19" preserveAspectRatio="none" aria-hidden="true"><path d="M3 15Q124 -2 297 9Q190 4 3 18Z" fill="currentColor" /></svg></span></h1>
        <p class="lead">带上简历和目标岗位，来一场针对你的模拟面试。逐题看反馈，把没答好的问题再练一遍。</p>
        <div class="actions">
          <router-link v-if="authStore.isLoggedIn" class="action primary" to="/resume/upload">开始新面试 <BaseIcon name="arrow-right" :size="18" /></router-link>
          <button v-else class="action primary" type="button" :disabled="guestLoading" @click="handleGuest">{{ guestLoading ? '进入中…' : '免费体验' }} <BaseIcon name="arrow-right" :size="18" /></button>
          <button type="button" class="action secondary" @click="showDemo">看看怎么练 <BaseIcon name="arrow-down" :size="17" /></button>
        </div>
        <router-link v-if="authStore.isLoggedIn" class="sub-link" to="/dashboard">回到我的工作台 →</router-link>
        <p v-else class="sub-link">免注册体验 · <router-link to="/register">创建账号保存练习记录</router-link></p>
      </div>
      <div class="preview">
        <div class="scene">
          <img :key="role.image" :src="`/interviewers/interviewer-${role.image}.webp`" alt="" fetchpriority="high" />
          <span class="badge"><i></i> 面试示例</span>
          <div class="question" aria-live="polite" aria-atomic="true">
            <div class="speaker"><span class="wave" aria-hidden="true"><i v-for="(h,i) in [6,13,19,10,16,8,4]" :key="i" :style="{height:h+'px', animationDelay:`-${i*.21}s`}"></i></span> AI 面试官</div>
            <p :key="role.name">{{ role.question }}</p>
          </div>
        </div>
        <div class="roles" role="group" aria-label="切换示例岗位">
          <button v-for="item in roles" :key="item.name" type="button" :aria-pressed="role === item" @click="selectRole(item)">{{ item.name }}</button>
        </div>
      </div>
    </section>

    <section ref="demo" class="demo" tabindex="-1" aria-labelledby="demo-heading">
      <div class="wrap walkthrough">
        <div>
          <p class="eyebrow">练习演示</p>
          <h2 id="demo-heading">同一道题，<br />第二次怎么答？</h2>
          <div class="steps" role="group" aria-label="切换练习步骤">
            <button v-for="(step,i) in steps" :key="step.name" type="button" :aria-pressed="stage === i" @click="stage=i">
              <span>0{{ i+1 }}</span><b>{{ step.name }}</b><small>{{ step.hint }}</small>
            </button>
          </div>
        </div>
        <article class="example">
          <header><img :src="`/interviewers/interviewer-${role.image}.webp`" alt="" width="44" height="44" /><b>{{ role.name }} · 示例</b><button type="button" @click="nextRole">换个岗位 ↻</button></header>
          <h3>{{ role.question }}</h3>
          <div :key="role.name+stage" class="answer" aria-live="polite">
            <p><b>{{ stage === 2 ? '第一次回答' : '回答示例' }}</b>{{ role.answer }}</p>
            <p class="highlight"><b><BaseIcon :name="steps[stage].icon" :size="16" />{{ steps[stage].title }}</b>{{ role.details[stage] }}</p>
          </div>
          <button class="advance" type="button" @click="stage=(stage+1)%steps.length">{{ steps[stage].next }} <BaseIcon name="arrow-right" :size="16" /></button>
        </article>
      </div>
    </section>

    <section class="wrap toolkit" aria-labelledby="tool-heading">
      <div><p class="eyebrow">备战工具</p><h2 id="tool-heading">从你最想补的地方开始</h2></div>
      <nav aria-label="探索备战工具">
        <router-link v-for="tool in tools" :key="tool.path" :to="tool.path">
          <BaseIcon :name="tool.icon" :size="21" /><b>{{ tool.name }}</b><span>{{ tool.hint }}</span><BaseIcon name="arrow-right" :size="17" />
        </router-link>
      </nav>
    </section>
    <footer class="footer">
      <div class="footer-brand">
        <img src="/site-logo.png" alt="" width="28" height="28" loading="lazy" decoding="async" />
        <span>{{ siteName }}</span>
      </div>
      <nav class="footer-links" aria-label="页脚导航">
        <router-link to="/experiences">面经广场</router-link>
        <router-link to="/learning-notes">学习笔记</router-link>
        <router-link v-if="!authStore.isLoggedIn" to="/login">登录</router-link>
        <router-link v-if="!authStore.isLoggedIn" to="/register">注册</router-link>
        <router-link to="/privacy">隐私政策</router-link>
        <router-link to="/terms">用户协议</router-link>
        <a :href="'mailto:' + (contactEmail || '1448203623@qq.com')">
          <BaseIcon name="mail" :size="13" class="footer-icon" />反馈
        </a>
      </nav>
      <p class="footer-meta">{{ siteName }} &copy; 2026<span v-if="icpNumber"> · {{ icpNumber }}</span></p>
    </footer>
  </div>
</template>

<script setup>
import { ref, shallowRef, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { guestLogin } from '../api/auth'
import { getSiteInfo } from '../api/config'
import BaseIcon from '../components/BaseIcon.vue'

const router = useRouter()
const authStore = useAuthStore()
const guestLoading = ref(false)
const siteName = ref('智面 AI')
const contactEmail = ref('')
const icpNumber = ref('')
const demo = ref(null)
const stage = ref(0)
const roles = [
  {
    name: '前端开发', image: 5,
    question: '你在简历里提到首屏优化，怎么证明这次优化真的有效？',
    answer: '我压缩了图片，也做了懒加载，页面感觉快了很多。',
    details: [
      '简历里写了「负责商城首屏性能优化」。面试官想听你怎么衡量效果。',
      '讲清了优化手段，还缺少衡量标准。试着补上关键指标、测试条件和优化前后的差异。',
      '我把首屏大图改成 WebP，优先加载，其他图片延迟加载。在同一机型和网络下各测了十次，首屏最大内容绘制时间的中位数从 3.2 秒降到 2.1 秒。',
    ],
  },
  {
    name: '后端开发', image: 2,
    question: '大促时一个热门商品的缓存突然失效，你会怎么保护数据库？',
    answer: '我会给缓存加锁，查完数据库再把数据写回去。',
    details: [
      '简历里写了「设计商品缓存」。面试官想了解你如何处理同一时刻的大量请求。',
      '说出了加锁的方向。补充拿不到锁时的处理方式，以及重建缓存失败时的保护措施。',
      '我会对商品 ID 加互斥锁，持锁请求再次确认缓存为空后才查库。其他请求短暂退避，超时就限流。锁设置过期时间，释放时校验持有者。',
    ],
  },
  {
    name: '产品经理', image: 1,
    question: '你负责的注册流程改版后，转化率下降了，第一步会看什么？',
    answer: '我会联系用户做访谈，看看他们觉得哪里不好用。',
    details: [
      '简历里写了「负责新用户注册改版」。面试官想知道你如何定位转化下降的原因。',
      '访谈能解释用户动机。先确认数据口径，再找出流失最明显的步骤和人群，访谈会更有针对性。',
      '我先核对改版前后的埋点和统计口径，再按渠道和设备拆分注册漏斗。如果流失集中在验证码页，就查短信送达率，联系该环节退出的用户验证原因。',
    ],
  },
]
const role = shallowRef(roles[0])
const steps = [
  { name: '岗位提问', hint: '从简历经历切入', icon: 'target', title: '这道题在考什么', next: '看看逐题反馈' },
  { name: '逐题反馈', hint: '找到回答里缺的细节', icon: 'sparkles', title: 'AI 反馈示例', next: '对比两次回答' },
  { name: '错题重答', hint: '对照原回答再练一次', icon: 'check-circle', title: '第二次回答', next: '回看出题思路' },
]
const tools = [
  { name: '面经广场', hint: '读一读别人的面试经历', icon: 'message-square', path: '/experiences' },
  { name: '复盘总览', hint: '从历次面试找出薄弱点', icon: 'chart', path: '/analysis' },
  { name: '我的错题', hint: '回到原题，重新作答', icon: 'target', path: '/mistakes' },
  { name: '学习笔记', hint: '把解题思路整理成笔记', icon: 'notebook', path: '/learning-notes' },
  { name: '闪卡复习', hint: '利用碎片时间巩固记忆', icon: 'book-open', path: '/flashcards' },
]
function selectRole(item) {
  role.value = item
  stage.value = 0
}
function nextRole() {
  role.value = roles[(roles.indexOf(role.value) + 1) % roles.length]
}
function showDemo() {
  demo.value.focus({ preventScroll: true })
  demo.value.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
}

onMounted(async () => {
  try {
    const info = await getSiteInfo()
    if (info.site_name) siteName.value = info.site_name
    if (info.icp_number) icpNumber.value = info.icp_number
    if (info.contact_email) contactEmail.value = info.contact_email
    if (info.seo_title) document.title = info.seo_title
  } catch { /* 使用默认值 */ }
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
.landing { --rust:var(--accent-primary); color:var(--text-primary); background:var(--bg-card); overflow:clip; }
.landing :is(p,h1,h2,h3) { margin:0; }
.landing a { text-decoration:none; color:inherit; }
.landing button { border:0; background:none; font:inherit; cursor:pointer; color:inherit; padding:0; }
.wrap,.footer { width:min(1140px,89%); margin:auto; }
.hero,.walkthrough,.toolkit { display:grid; grid-template-columns: 1fr 1.05fr; align-items:center; gap:7%; padding-block:clamp(64px,7vw,106px); }
.hero { position:relative; isolation:isolate; }
.hero::before { content:''; position:absolute; inset:0 -28% 0 30%; background:radial-gradient(ellipse at center, var(--accent-tint),transparent 70%); z-index:-1; }
.eyebrow,.actions,.action,.badge,.speaker,.wave,.footer,.footer-brand,.footer-links,.footer-links a,.advance,.example header,.highlight b { display:flex; align-items:center; gap:10px; }
.eyebrow { font-size:15px; font-weight:650; color:var(--rust); letter-spacing:.08em; }
.landing h1 { font-size:clamp(52px,5.8vw,82px); line-height:1.17; letter-spacing:-.055em; font-weight:850; margin:22px 0 34px; }
h1 span { color:var(--rust); position:relative; white-space:nowrap; }
h1 svg { width:103%; height:.23em; position:absolute; bottom:-.08em; left:-1%; opacity:.8; }
.lead { max-width:25em; text-wrap:pretty; font-size:clamp(16px,1.32vw,19px); color:var(--text-secondary); line-height:1.9; }
.actions { margin:34px 0 18px; gap:14px; }
.landing .action { justify-content:center; border-radius:12px; font-size:16px; min-height:54px; padding-inline:26px; font-weight:650; transition:transform .2s,box-shadow .2s; }
.landing .primary { color:var(--on-accent); background:var(--rust); box-shadow:0 8px 22px var(--accent-glow); }
.landing .secondary { border:1px solid var(--border-hover); background:var(--bg-card); }
.landing .action:hover { transform:translateY(-2px); box-shadow:var(--shadow-md); }
.landing .sub-link { font-size:14px; color:var(--text-muted); }
.sub-link a:hover,.landing a.sub-link:hover,.footer-links a:hover { color:var(--rust); text-decoration:underline; }
.preview { padding:9px; border-radius:32px; background:var(--bg-card); border:1px solid var(--border-default); box-shadow:0 30px 65px -26px #45200e50,0 6px 12px #45200e08; position:relative; }
.scene { position:relative; aspect-ratio:1.19; border-radius:24px; overflow:hidden; color:#fff; background:#332a26; }
.scene img,.scene::after { position:absolute; width:100%; height:100%; object-fit:cover; object-position:center 30%; }
.scene img { animation:enter .45s ease; }
.scene::after { content:''; background:linear-gradient(transparent 26%,rgba(18,13,10,.09) 42%,rgba(18,13,10,.93) 100%); }
.badge,.question { position:absolute; z-index:1; }
.badge { top:20px; left:20px; background:#191714aa; backdrop-filter:blur(12px); border:1px solid #ffffff35; padding:6px 13px; font-size:13px; border-radius:22px; gap:8px; }
.badge i { width:7px; height:7px; border-radius:50%; background:#a2f2c0; }
.question { inset:auto 6% 7%; }
.speaker { font-size:14px; font-weight:600; margin-bottom:10px; }
.wave { gap:3px; height:20px; }
.wave i { width:3px; border-radius:4px; background:#ffbb91; animation:speak 1.3s infinite alternate ease-in-out; }
.question p { font-size:clamp(18px,1.66vw,24px); line-height:1.54; font-weight:600; animation:enter .35s ease; text-wrap:balance; }
.roles { display:flex; gap:6px; padding:10px 3px 2px; }
.roles button { flex:1; padding:12px 0; border-radius:18px; color:var(--text-secondary); font-size:15px; }
.roles button:hover,.steps button:hover { background:var(--bg-hover); }
.roles button[aria-pressed=true],.steps button[aria-pressed=true] { color:var(--rust); background:var(--accent-soft); font-weight:650; }
.demo { background:var(--bg-base); scroll-margin-top:64px; outline:none; border-block:1px solid var(--border-default); }
.walkthrough,.toolkit { grid-template-columns:.8fr 1.2fr; }
.landing h2 { font-size:clamp(34px,3.3vw,48px); line-height:1.3; letter-spacing:-.04em; margin-top:14px; text-wrap:balance; }
.steps { display:grid; margin-top:32px; gap:6px; }
.steps button { display:flex; gap:14px; align-items:center; padding:18px; border-radius:12px; text-align:left; }
.steps span { font-variant-numeric:tabular-nums; font-size:13px; }
.steps small { font-weight:400; color:var(--text-muted); }
.example { background:var(--bg-card); border-radius:24px; padding:clamp(22px,3vw,40px); box-shadow:0 18px 48px -22px #321a121f; border:1px solid var(--border-default); }
.example header { font-size:14px; }
.example img { border-radius:50%; }
.example header button { margin-left:auto; padding:10px 0 10px 8px; color:var(--rust); }
.landing h3 { margin:24px 0; font-size:21px; line-height:1.5; }
.answer { line-height:1.75; color:var(--text-secondary); animation:enter .25s ease; }
.answer b { font-size:14px; display:flex; margin-bottom:6px; align-items:center; }
.answer .highlight { background:var(--accent-soft); padding:18px 20px; border-radius:14px; margin-top:18px; min-height:148px; }
.highlight b,.landing .advance { color:var(--rust); }
.landing .advance { padding:16px 0 4px; font-weight:600; margin-left:auto; }
.example button:hover { text-decoration:underline; }
.toolkit { align-items:start; }
.toolkit h2 { max-width:7em; }
.toolkit a { display:grid; grid-template-columns:auto 6em 1fr auto; gap:15px; padding:23px 6px; align-items:center; border-bottom:1px solid var(--border-default); }
.toolkit svg:first-child,.toolkit a:hover { color:var(--rust); }
.toolkit span { font-size:14px; color:var(--text-muted); }
.toolkit svg:last-child { transition:transform .2s; }
.toolkit a:hover svg:last-child { transform:translateX(5px); }
.footer { border-top:1px solid var(--border-default); padding:34px 0; justify-content:space-between; flex-wrap:wrap; gap:24px; color:var(--text-muted); font-size:13px; }
.footer-brand { font-size:16px; color:var(--text-primary); font-weight:700; }
.footer-links { flex-wrap:wrap; gap:15px; }
.footer-links a { gap:4px; }
@keyframes enter { from {opacity:.35; transform:translateY(5px)} }
@keyframes speak { to {transform:scaleY(.35)} }
@media(max-width:960px) {
  .hero,.walkthrough,.toolkit { gap:4%; }
  .landing .action { padding-inline:18px; }
  .scene { aspect-ratio:.95; }
  .steps button { flex-wrap:wrap; gap:6px 12px; }
  .steps small { width:100%; }
}
@media(max-width:760px) {
  .wrap,.footer { width:min(91%,540px); }
  .hero,.walkthrough,.toolkit { grid-template-columns:1fr; padding-block:46px; gap:30px; }
  .hero { padding-top:34px; }
  .hero::before { inset:28% -20% 0; }
  .copy { text-align:center; }
  .copy .eyebrow,.actions { justify-content:center; }
  .landing h1 { font-size:clamp(42px,12.5vw,62px); margin:14px 0 24px; }
  .lead { margin:auto; text-wrap:balance; line-height:1.75; }
  .actions { margin:22px 0 12px; gap:10px; }
  .landing .action { font-size:15px; min-height:48px; padding-inline:14px; gap:7px; }
  .landing .sub-link { font-size:13px; }
  .scene { aspect-ratio:1.14; border-radius:18px; }
  .preview { border-radius:24px; padding:6px; }
  .roles { padding-top:6px; }
  .roles button { font-size:14px; }
  .question p { font-size:17px; }
  .badge { top:14px; left:14px; font-size:12px; }
  .steps { grid-template-columns:repeat(3,1fr); gap:2px; margin-top:22px; }
  .steps button { justify-content:center; font-size:14px; padding:13px 2px; gap:5px; }
  .steps small { display:none; }
  .steps span { font-size:11px; }
  .landing h3 { font-size:18px; margin:18px 0; }
  .answer { font-size:15px; }
  .example { padding:18px; border-radius:18px; }
  .toolkit h2 { max-width:none; }
  .toolkit a { grid-template-columns:auto 1fr auto; gap:4px 12px; padding:16px 4px; }
  .toolkit span { grid-column:2; }
  .toolkit svg:last-child { grid-column:3; grid-row:1/3; }
}
@media(prefers-reduced-motion:reduce) {
  .landing * { animation:none!important; transition:none!important; }
}
</style>
