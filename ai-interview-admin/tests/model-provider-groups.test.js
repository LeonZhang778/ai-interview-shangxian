import test from 'node:test'
import assert from 'node:assert/strict'
import { getModelProviderGroups } from '../src/utils/modelProviders.js'

test('groups discovered models by recognizable provider and preserves model order', () => {
  const models = [
    { id: 'claude-haiku-5-5' },
    { id: 'gpt-4o' },
    { id: 'claude-sonnet-5-5', name: 'Claude Sonnet' },
    { id: 'deepseek-v4.1-flash' },
    { id: 'gemini-2.5-pro' },
  ]
  const groups = getModelProviderGroups(models)

  assert.deepEqual(groups.map(group => [group.key, group.name, group.models.length]), [
    ['anthropic', 'Anthropic', 2],
    ['openai', 'OpenAI', 1],
    ['deepseek', 'DeepSeek', 1],
    ['google', 'Google', 1],
  ])
  assert.deepEqual(groups[0].models.map(model => model.id), ['claude-haiku-5-5', 'claude-sonnet-5-5'])
  assert.equal(groups[0].mark, '✳')
  assert.equal(groups[0].logo, '/admin/provider-logos/anthropic.png')
})

test('recognizes OpenAI image and Tencent HY model IDs alongside provider-family prefixes', () => {
  const models = [
    { id: 'gpt-image-2' },
    { id: 'gpt-image-2.5' },
    { id: 'hy4-flash' },
    { id: 'qwen3-max' },
    { id: 'mimo-v2' },
    { id: 'hunyuan-t1' },
    { id: 'hy-flash' },
    { id: 'accounts/fireworks/models/meta-llama-3' },
    { id: 'MiniMax-M2' },
    { id: 'grok-4' },
  ]
  const groups = getModelProviderGroups(models)

  assert.deepEqual(groups.map(group => group.key), [
    'openai', 'tencent', 'alibaba', 'xiaomi', 'meta', 'minimax', 'xai',
  ])
  assert.deepEqual(groups[0].models.map(model => model.id), ['gpt-image-2', 'gpt-image-2.5'])
  assert.deepEqual(groups[1].models.map(model => model.id), ['hy4-flash', 'hunyuan-t1', 'hy-flash'])
  assert.equal(groups[0].logo, '/admin/provider-logos/openai.png')
  assert.equal(groups[1].logo, '/admin/provider-logos/tencent.png')
})

test('uses a known endpoint as fallback when an OpenAI-compatible catalog omits vendor names', () => {
  const models = [{ id: 'reasoner-current' }, { id: 'assistant-fast' }]
  const groups = getModelProviderGroups(models, 'https://api.deepseek.com/v1')

  assert.equal(groups.length, 1)
  assert.equal(groups[0].name, 'DeepSeek')
  assert.equal(groups[0].models.length, 2)
})

test('keeps unidentified models available under a single neutral group', () => {
  const groups = getModelProviderGroups([{ id: 'local-one' }, { id: 'local-two' }], 'http://localhost:8000/v1')

  assert.equal(groups.length, 1)
  assert.equal(groups[0].name, '其他模型')
  assert.deepEqual(groups[0].models.map(model => model.id), ['local-one', 'local-two'])
})

test('ignores malformed entries and returns an empty list for an empty catalog', () => {
  assert.deepEqual(getModelProviderGroups(null), [])
  assert.deepEqual(getModelProviderGroups([{ id: '' }, null]), [])
})

test('uses supplied brand marks for common model providers', () => {
  const models = [
    'gpt-4o', 'claude-3-7-sonnet', 'gemini-2.5-pro', 'deepseek-v3', 'grok-3',
    'qwen-max', 'kimi-k2', 'glm-4', 'minimax-m2', 'mimo-v2', 'hunyuan-t1',
  ].map(id => ({ id }))
  const groups = getModelProviderGroups(models)

  assert.equal(groups.length, models.length)
  assert.ok(groups.every(group => group.logo?.startsWith('/admin/provider-logos/')))
  assert.deepEqual(groups.map(group => group.logo?.split('/').at(-1)), [
    'openai.png', 'anthropic.png', 'google.png', 'deepseek.png', 'xai.png',
    'alibaba.png', 'moonshot.png', 'zhipu.png', 'minimax.png', 'xiaomi.png', 'tencent.png',
  ])
})

test('maps provider-card model IDs to their vendor logos', () => {
  const cases = [
    ['gpt-image-2', 'openai', '/admin/provider-logos/openai.png'],
    ['deepseek-v4.1-flash', 'deepseek', '/admin/provider-logos/deepseek.png'],
    ['glm-5.3', 'zhipu', '/admin/provider-logos/zhipu.png'],
    ['hy4-flash', 'tencent', '/admin/provider-logos/tencent.png'],
  ]

  for (const [id, key, logo] of cases) {
    const [group] = getModelProviderGroups([{ id }])
    assert.equal(group.key, key, id)
    assert.equal(group.logo, logo, id)
  }
})
