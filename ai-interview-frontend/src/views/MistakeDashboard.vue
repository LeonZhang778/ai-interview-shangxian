<template>
  <main class="review-page">
    <header class="review-header">
      <div>
        <router-link class="review-link" to="/analysis">← 复盘总览</router-link>
        <h1>我的错题</h1>
        <p>面试报告生成后，自动收录低于 6 分的已答题目。未评分和未作答的题目不计入。</p>
      </div>
      <nav class="review-controls">
        <router-link class="review-link" to="/analysis/weaknesses">薄弱知识点</router-link>
        <router-link class="review-link" to="/learning-notes">学习笔记</router-link>
        <router-link class="review-link" to="/flashcards">闪卡复习</router-link>
      </nav>
    </header>
    <MistakeList />
  </main>
</template>
<script setup>
import MistakeList from '../components/MistakeList.vue'
import '../styles/review.css'
</script>
