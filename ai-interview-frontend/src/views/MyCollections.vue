<template>
  <div class="my-collections-page">
    <div class="main-container">
      <!-- 标题行 -->
      <header class="page-head">
        <div class="page-head-text">
          <h1>我的收藏</h1>
          <p class="page-head-desc">管理你收藏的面经，按分组整理更高效</p>
        </div>
      </header>

      <!-- 分组标签栏 -->
      <div class="group-tabs" role="tablist" aria-label="按分组筛选收藏">
        <div class="group-tabs-inner">
          <div
            class="group-tab group-tab-all"
            :class="{ active: activeGroupId === null }"
            role="tab"
            :aria-selected="activeGroupId === null"
            tabindex="0"
            @click="switchGroup(null)"
            @keydown.enter.prevent="switchGroup(null)"
            @keydown.space.prevent="switchGroup(null)"
          >
            <span class="group-tab-label">全部</span>
            <span class="group-count">{{ totalCount }}</span>
          </div>

          <div
            class="group-tab"
            :class="{ active: activeGroupId === 0, 'is-zero': ungroupedCount === 0 }"
            role="tab"
            :aria-selected="activeGroupId === 0"
            :aria-disabled="ungroupedCount === 0 ? 'true' : undefined"
            :tabindex="ungroupedCount === 0 && activeGroupId !== 0 ? -1 : 0"
            @click="switchGroup(0, ungroupedCount)"
            @keydown.enter.prevent="switchGroup(0, ungroupedCount)"
            @keydown.space.prevent="switchGroup(0, ungroupedCount)"
          >
            <span class="group-tab-label">未分组</span>
            <span class="group-count">{{ ungroupedCount }}</span>
          </div>

          <div
            v-for="g in groups"
            :key="g.id"
            class="group-tab"
            :class="{ active: activeGroupId === g.id, 'is-zero': g.count === 0 }"
            role="tab"
            :aria-selected="activeGroupId === g.id"
            :aria-disabled="g.count === 0 ? 'true' : undefined"
            :tabindex="g.count === 0 && activeGroupId !== g.id ? -1 : 0"
            @click="switchGroup(g.id, g.count)"
            @keydown.enter.prevent="switchGroup(g.id, g.count)"
            @keydown.space.prevent="switchGroup(g.id, g.count)"
          >
            <template v-if="editingGroupId === g.id">
              <input
                v-model="editingName"
                class="group-name-input"
                aria-label="重命名分组"
                @click.stop
                @keydown.stop
                @blur="saveGroupName(g.id)"
                @keyup.enter="saveGroupName(g.id)"
                @keyup.escape="cancelEditGroup"
                ref="editInput"
                maxlength="20"
              />
            </template>
            <template v-else>
              <span class="group-tab-label">{{ g.name }}</span>
              <span class="group-count">{{ g.count }}</span>
              <span class="group-actions" @click.stop @keydown.stop>
                <button
                  type="button"
                  class="group-action"
                  :aria-label="`重命名分组：${g.name}`"
                  title="重命名"
                  @click.stop="startEditGroup(g)"
                ><BaseIcon name="pencil" :size="14" /></button>
                <button
                  type="button"
                  class="group-action"
                  :aria-label="`删除分组：${g.name}`"
                  title="删除"
                  @click.stop="confirmDeleteGroup(g)"
                ><BaseIcon name="trash" :size="14" /></button>
              </span>
            </template>
          </div>

          <button
            v-if="!showAddGroup"
            type="button"
            class="group-tab group-add"
            @click="showAddGroup = true"
          >+ 新建分组</button>
          <div class="group-tab group-add-input" v-else>
            <input
              v-model="newGroupName"
              class="group-name-input"
              placeholder="分组名称"
              aria-label="新分组名称"
              @keydown.stop
              @blur="handleAddGroupBlur"
              @keyup.enter="createGroup"
              @keyup.escape="cancelAddGroup"
              ref="addGroupInput"
              maxlength="20"
            />
          </div>
        </div>
      </div>

      <!-- 收藏列表 -->
      <div v-if="loading" class="loading-state" role="status">加载中…</div>

      <!-- 空态：用共享 EmptyState，插画/文案/按钮同中轴 -->
      <EmptyState
        v-else-if="collections.length === 0 && activeGroupId === null"
        illustration="star"
        title="还没有收藏面经"
        description="在面经详情页点击「收藏」，就能在这里按分组整理你的面经。"
        primary-label="去面经广场看看"
        primary-to="/experiences"
        secondary-label="投稿面经"
        secondary-to="/experiences/submit"
      />

      <!-- 空态：某个分组里已经没有收藏了 -->
      <EmptyState
        v-else-if="collections.length === 0"
        illustration="star"
        title="这个分组还没有收藏"
        description="在面经详情页点击「收藏」，再把收藏移动到该分组，就能在这里看到。"
        primary-label="查看全部收藏"
        @primary="switchGroup(null)"
      />

      <template v-else>
        <div class="list-toolbar">
          <p class="list-count" aria-live="polite">共 {{ totalCount }} 篇收藏</p>
        </div>

        <div class="collections-grid">
          <article
            v-for="item in collections"
            :key="item.experience.id"
            class="collection-card"
          >
            <div class="card-top">
              <h3 class="card-title">
                <router-link :to="`/experiences/${item.experience.id}`" class="card-title-link">
                  {{ item.experience.title }}
                </router-link>
              </h3>
              <div class="card-meta">
                <span class="meta-company">{{ item.experience.company }}</span>
                <span class="meta-position">{{ item.experience.position }}</span>
              </div>
              <p class="card-summary" v-if="item.experience.summary">{{ item.experience.summary }}</p>
              <div class="card-tags" v-if="item.experience.tags?.length">
                <ArticleTag
                  v-for="tag in item.experience.tags"
                  :key="tag"
                  :label="tag"
                  semantic="topic"
                />
              </div>
            </div>

            <div class="card-bottom">
              <div class="card-stats">
                <span class="stat-item"><BaseIcon name="eye" :size="14" class="stat-icon" /> 阅读 {{ num(item.experience.view_count) }}</span>
                <span class="stat-item"><BaseIcon name="thumbs-up" :size="14" class="stat-icon" /> 点赞 {{ num(item.experience.like_count) }}</span>
                <span class="stat-item"><BaseIcon name="star" :size="14" class="stat-icon" /> 收藏 {{ num(item.experience.collect_count) }}</span>
              </div>
              <div class="card-group-move">
                <label class="group-select-label" :for="`group-select-${item.experience.id}`">移动到</label>
                <select
                  :id="`group-select-${item.experience.id}`"
                  :value="item.group_id || ''"
                  @change="handleMove(item.experience.id, $event.target.value)"
                  class="group-select"
                  :aria-label="`移动到分组：${item.experience.title}`"
                >
                  <option value="">未分组</option>
                  <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
                </select>
              </div>
            </div>
          </article>
        </div>

        <!-- 分页 -->
        <div v-if="totalPages > 1" class="pagination">
          <button
            class="page-btn"
            :disabled="currentPage <= 1 || loading"
            @click="changePage(currentPage - 1)"
          >上一页</button>
          <span class="page-info" aria-live="polite">{{ currentPage }} / {{ totalPages }}</span>
          <button
            class="page-btn"
            :disabled="currentPage >= totalPages || loading"
            @click="changePage(currentPage + 1)"
          >下一页</button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick, computed } from 'vue'
import BaseIcon from '../components/BaseIcon.vue'
import ArticleTag from '../components/ArticleTag.vue'
import EmptyState from '../components/EmptyState.vue'
import {
  getMyCollections,
  getCollectionGroups,
  createCollectionGroup,
  updateCollectionGroup,
  deleteCollectionGroup,
  moveCollection
} from '../api/experience'

const collections = ref([])
const groups = ref([])
const loading = ref(true)
const activeGroupId = ref(null)
const currentPage = ref(1)
const pageSize = 20
const totalCount = ref(0)
const ungroupedCount = ref(0)
const showAddGroup = ref(false)
const newGroupName = ref('')
const editingGroupId = ref(null)
const editingName = ref('')
const addGroupInput = ref(null)
const editInput = ref(null)

const totalPages = computed(() => Math.max(1, Math.ceil(totalCount.value / pageSize)))

/** 统计数字缺失时显示 —，避免出现 undefined / NaN */
function num(value) {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  return Number.isFinite(n) ? n : '—'
}

async function loadData() {
  loading.value = true
  try {
    const params = { page: currentPage.value, size: pageSize }
    if (activeGroupId.value !== null) params.group_id = activeGroupId.value

    const [collectionsRes, groupsRes] = await Promise.all([
      getMyCollections(params),
      getCollectionGroups()
    ])

    collections.value = collectionsRes.items || []
    totalCount.value = collectionsRes.total || 0
    groups.value = groupsRes.groups || []
    ungroupedCount.value = groupsRes.ungrouped_count || 0
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

/**
 * 切换分组。
 * count 传入分组条数：为 0 的 tab 已标 aria-disabled 并视觉弱化，点了也不切换，
 * 避免用户点进空分组后一脸茫然。
 */
function switchGroup(groupId, count) {
  if (count === 0 && groupId !== null && activeGroupId.value !== groupId) return
  activeGroupId.value = groupId
  currentPage.value = 1
  loadData()
}

function changePage(page) {
  currentPage.value = page
  loadData()
}

async function handleMove(experienceId, groupId) {
  try {
    await moveCollection(experienceId, groupId || null)
    loadData()
  } catch (e) {
    console.error(e)
  }
}

async function createGroup() {
  const name = newGroupName.value.trim()
  if (!name) {
    cancelAddGroup()
    return
  }
  try {
    await createCollectionGroup(name)
    newGroupName.value = ''
    showAddGroup.value = false
    loadData()
  } catch (e) {
    console.error(e)
  }
}

function handleAddGroupBlur() {
  setTimeout(() => { createGroup() }, 100)
}

function cancelAddGroup() {
  newGroupName.value = ''
  showAddGroup.value = false
}

function startEditGroup(group) {
  editingGroupId.value = group.id
  editingName.value = group.name
  nextTick(() => {
    if (editInput.value?.[0]) editInput.value[0].focus()
  })
}

async function saveGroupName(groupId) {
  const name = editingName.value.trim()
  if (!name) {
    cancelEditGroup()
    return
  }
  try {
    await updateCollectionGroup(groupId, { name })
    editingGroupId.value = null
    editingName.value = ''
    loadData()
  } catch (e) {
    console.error(e)
  }
}

function cancelEditGroup() {
  editingGroupId.value = null
  editingName.value = ''
}

async function confirmDeleteGroup(group) {
  if (!confirm(`确定删除分组「${group.name}」？分组内的收藏不会被删除。`)) return
  try {
    await deleteCollectionGroup(group.id)
    if (activeGroupId.value === group.id) activeGroupId.value = null
    loadData()
  } catch (e) {
    console.error(e)
  }
}

onMounted(loadData)
</script>

<style scoped>
.my-collections-page {
  min-height: 100vh;
  padding: 32px 0 60px;
}

/* 容器宽度统一 960 */
.main-container {
  max-width: 960px;
  margin-inline: auto;
  padding-inline: 24px;
}

/* 标题行 */
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}

.page-head-text h1 {
  margin: 0 0 6px;
  font-size: 26px;
  font-weight: 800;
  line-height: 1.3;
  color: var(--text-primary);
}

.page-head-desc {
  margin: 0;
  font-size: 13px;
  color: var(--text-muted);
}

/* 分组标签 */
.group-tabs {
  margin-bottom: 14px;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}

.group-tabs-inner {
  display: flex;
  gap: 8px;
  padding: 2px 0;
  min-width: max-content;
}

.group-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-default);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 13px;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  outline: none;
  transition: background .12s, border-color .12s, color .12s;
}

.group-tab:hover {
  border-color: var(--border-hover);
  background: var(--bg-hover);
}

.group-tab:focus-visible {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

/* 选中态统一：实心强调色 + 白字（与 ArticleTag filter 一致） */
.group-tab.active {
  background: var(--accent-primary);
  border-color: var(--accent-primary);
  color: var(--on-accent);
  font-weight: 600;
}

.group-tab.active:hover {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}

/* 计数为 0 的分组：弱化 + 不可切换 */
.group-tab.is-zero:not(.active) {
  color: var(--text-dim);
  border-style: dashed;
  cursor: default;
}

.group-tab.is-zero:not(.active):hover {
  background: var(--bg-card);
  border-color: var(--border-default);
}

.group-count {
  min-width: 20px;
  padding: 0 5px;
  border-radius: var(--radius-pill);
  background: var(--bg-hover);
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: center;
  line-height: 18px;
}

/* 实心强调色 tab 内的计数：透明底 + currentColor 描边，深浅主题都达标 */
.group-tab.active .group-count {
  background: transparent;
  border: 1px solid currentColor;
  color: var(--on-accent);
}

/* 全部：主计数，数字略强一档 */
.group-tab-all .group-count {
  background: var(--bg-hover);
  color: var(--text-primary);
}

.group-tab-all.active .group-count {
  background: transparent;
  border: 1px solid currentColor;
  color: var(--on-accent);
}

.group-tab-label {
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 160px;
}

.group-actions {
  display: inline-flex;
  gap: 2px;
  margin-left: 2px;
  opacity: 0;
  transition: opacity .12s;
}

.group-tab:hover .group-actions,
.group-tab:focus-within .group-actions {
  opacity: 1;
}

.group-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: currentColor;
  cursor: pointer;
  transition: background .12s;
}

.group-action:hover {
  background: var(--bg-hover);
}

.group-tab.active .group-action:hover {
  background: transparent;
  opacity: .8;
}

.group-action:focus-visible {
  outline: 2px solid var(--border-focus);
  outline-offset: 1px;
}

.group-add {
  border-style: dashed;
  color: var(--text-muted);
}

.group-add:hover {
  color: var(--accent-primary);
  border-color: var(--accent-primary);
  background: var(--bg-card);
}

.group-add-input {
  padding: 0 10px;
}

.group-name-input {
  width: 88px;
  padding: 0;
  border: none;
  outline: none;
  background: transparent;
  color: inherit;
  font-family: inherit;
  font-size: 13px;
}

.group-name-input:focus-visible {
  box-shadow: 0 0 0 2px var(--accent-soft);
  border-radius: 2px;
}

.group-tab.active .group-name-input {
  color: var(--on-accent);
}

/* 计数行 */
.list-toolbar {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  margin-bottom: 10px;
}

.list-count {
  margin: 0;
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

/* 加载态 */
.loading-state {
  padding: 64px 20px;
  text-align: center;
  color: var(--text-muted);
  font-size: 14px;
}

/* 收藏卡片 */
.collections-grid {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.collection-card {
  padding: 18px 20px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-md);
  background: var(--bg-card);
  transition: border-color .12s, box-shadow .12s;
}

.collection-card:hover {
  border-color: var(--border-hover);
  box-shadow: var(--shadow-sm);
}

/* 整卡内任一可聚焦元素聚焦时给可见外框 */
.collection-card:focus-within {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.card-top {
  margin-bottom: 10px;
}

.card-title {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.45;
  color: var(--text-primary);
}

.card-title-link {
  color: inherit;
  text-decoration: none;
}

.card-title-link:hover {
  color: var(--accent-primary);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.card-title-link:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
  border-radius: var(--radius-sm);
}

.card-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.meta-company,
.meta-position {
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  background: var(--bg-hover);
  color: var(--accent-primary);
  font-size: 12px;
}

.meta-position {
  background: var(--bg-hover);
  color: var(--text-secondary);
}

.card-summary {
  margin: 0 0 8px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 4px;
}

.card-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-top: 12px;
  margin-top: 8px;
  border-top: 1px solid var(--border-default);
}

/* 统计口径与 01 列表一致：图标 + 文字，数字用等宽数位 */
.card-stats {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  font-size: 12px;
  color: var(--text-dim);
  font-variant-numeric: tabular-nums;
}

.stat-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.card-group-move {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.group-select-label {
  font-size: 12px;
  color: var(--text-muted);
}

.group-select {
  height: 28px;
  padding: 0 8px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-sm);
  background: var(--bg-input);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 12px;
  outline: none;
  cursor: pointer;
  transition: border-color .12s;
}

.group-select:hover {
  border-color: var(--border-hover);
}

.group-select:focus-visible {
  border-color: var(--border-focus);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.group-select option {
  background: var(--bg-input);
  color: var(--text-primary);
}

/* 分页 */
.pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  margin-top: 24px;
}

.page-btn {
  min-height: 36px;
  padding: 0 18px;
  border: 1px solid var(--border-default);
  border-radius: var(--radius-pill);
  background: var(--bg-card);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 13px;
  cursor: pointer;
  transition: background .12s, border-color .12s;
}

.page-btn:hover:not(:disabled) {
  background: var(--bg-hover);
  border-color: var(--border-hover);
}

.page-btn:focus-visible {
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}

.page-btn:disabled {
  opacity: .4;
  cursor: not-allowed;
}

.page-info {
  font-size: 13px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 768px) {
  .card-bottom {
    align-items: flex-start;
  }

  .list-toolbar {
    justify-content: flex-start;
  }
}
</style>
