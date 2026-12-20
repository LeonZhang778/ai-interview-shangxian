const providerLogo = key => `/admin/provider-logos/${key}.png`

const providerDefinitions = [
  { key: 'openai', name: 'OpenAI', logo: providerLogo('openai'), mark: '⎔', color: '#333333', softColor: 'rgba(15, 23, 42, .08)', patterns: [/openai/i, /gpt[-_ ]?image/i, /gpt(?:[-_ ]?\d|\/)/i, /(?:^|[\/:._-])o[1-4](?:[-_./\s]|$)/i, /chatgpt|codex|dall[-_ ]?e|whisper/i], hosts: ['openai.com'] },
  { key: 'anthropic', name: 'Anthropic', logo: providerLogo('anthropic'), mark: '✳', color: '#c56b45', softColor: 'rgba(197, 107, 69, .12)', patterns: [/anthropic|claude/i], hosts: ['anthropic.com'] },
  { key: 'google', name: 'Google', logo: providerLogo('google'), mark: 'G', color: '#4285f4', softColor: 'rgba(66, 133, 244, .12)', patterns: [/google|gemini|gemma|learnlm/i], hosts: ['googleapis.com', 'generativelanguage.googleapis.com'] },
  { key: 'deepseek', name: 'DeepSeek', logo: providerLogo('deepseek'), mark: '◈', color: '#3978ef', softColor: 'rgba(57, 120, 239, .12)', patterns: [/deep[-_ ]?seek/i], hosts: ['deepseek.com'] },
  { key: 'xai', name: 'xAI', logo: providerLogo('xai'), mark: '𝕏', color: '#333333', softColor: 'rgba(15, 23, 42, .08)', patterns: [/\bxai\b|grok/i], hosts: ['x.ai'] },
  { key: 'alibaba', name: 'Alibaba', logo: providerLogo('alibaba'), mark: '阿', color: '#e97920', softColor: 'rgba(233, 121, 32, .12)', patterns: [/alibaba|qwen|qwq|qvq|tongyi|wanx/i], hosts: ['aliyuncs.com', 'dashscope.aliyuncs.com'] },
  { key: 'moonshot', name: 'Moonshot AI', logo: providerLogo('moonshot'), mark: 'K', color: '#3867e8', softColor: 'rgba(56, 103, 232, .12)', patterns: [/moonshot|\bkimi\b/i], hosts: ['moonshot.ai'] },
  { key: 'zhipu', name: 'Zhipu AI', logo: providerLogo('zhipu'), mark: '智', color: '#6957df', softColor: 'rgba(105, 87, 223, .12)', patterns: [/zhipu|chatglm|glm[-_ ]?\d|cogview/i], hosts: ['bigmodel.cn'] },
  { key: 'minimax', name: 'MiniMax', logo: providerLogo('minimax'), mark: '≋', color: '#e34759', softColor: 'rgba(227, 71, 89, .12)', patterns: [/minimax|\babab\b/i], hosts: ['minimax.io', 'minimaxi.com'] },
  { key: 'xiaomi', name: 'Xiaomi MiMo', logo: providerLogo('xiaomi'), mark: 'Mi', color: '#ffffff', softColor: '#111111', patterns: [/xiaomi|\bmimo(?:[-_ ]|\d|$)/i], hosts: ['xiaomimimo.com'] },
  { key: 'tencent', name: 'Tencent Hunyuan', logo: providerLogo('tencent'), mark: '◉', color: '#3285ee', softColor: 'rgba(50, 133, 238, .12)', patterns: [/tencent|hunyuan|\bhy(?:[-_ ]?\d+|[-_ ]?(?:flash|turbo|lite|pro|vision|code))(?:[-_.\s]|$)/i], hosts: ['hunyuan.cloud.tencent.com', 'tencentcloudapi.com'] },
  { key: 'mistral', name: 'Mistral', mark: 'M', color: '#ed7046', softColor: 'rgba(237, 112, 70, .12)', patterns: [/mistral|mixtral|codestral|pixtral|devstral/i], hosts: ['mistral.ai'] },
  { key: 'meta', name: 'Meta', mark: '∞', color: '#1476ce', softColor: 'rgba(20, 118, 206, .12)', patterns: [/meta[-_ ]?llama|llama[-_ ]?\d/i], hosts: ['meta.ai'] },
  { key: 'microsoft', name: 'Microsoft', mark: '▦', color: '#3478d4', softColor: 'rgba(52, 120, 212, .12)', patterns: [/microsoft|\bphi[-_ ]?\d/i], hosts: ['microsoft.com', 'azure.com'] },
  { key: 'amazon', name: 'Amazon', mark: 'a', color: '#dc841b', softColor: 'rgba(220, 132, 27, .12)', patterns: [/amazon|\bnova[-_ ]|\btitan[-_ ]/i], hosts: ['amazonaws.com', 'bedrock.amazonaws.com'] },
  { key: 'cohere', name: 'Cohere', mark: 'C', color: '#526e68', softColor: 'rgba(82, 110, 104, .14)', patterns: [/cohere|command[-_ ]?r/i], hosts: ['cohere.ai'] },
  { key: 'baidu', name: 'Baidu', mark: '度', color: '#397de8', softColor: 'rgba(57, 125, 232, .12)', patterns: [/baidu|ernie|wenxin/i], hosts: ['baidu.com', 'qianfan.baidubce.com'] },
  { key: 'bytedance', name: 'ByteDance', mark: '火', color: '#3678e5', softColor: 'rgba(54, 120, 229, .12)', patterns: [/bytedance|doubao|volcengine|seed[-_ ]?\d/i], hosts: ['volces.com', 'volcengineapi.com'] },
  { key: 'nvidia', name: 'NVIDIA', mark: 'N', color: '#72a735', softColor: 'rgba(114, 167, 53, .13)', patterns: [/nvidia|nemotron/i], hosts: ['nvidia.com'] },
  { key: 'groq', name: 'Groq', mark: 'G', color: '#e95448', softColor: 'rgba(233, 84, 72, .12)', patterns: [/\bgroq\b/i], hosts: ['groq.com'] },
  { key: 'openrouter', name: 'OpenRouter', mark: '↗', color: '#7457e8', softColor: 'rgba(116, 87, 232, .12)', patterns: [/openrouter/i], hosts: ['openrouter.ai'] },
  { key: 'ollama', name: 'Ollama', mark: '◎', color: '#5d9b70', softColor: 'rgba(93, 155, 112, .12)', patterns: [/ollama/i], hosts: ['ollama.com'] },
]

const fallbackProvider = {
  key: 'other',
  name: '其他模型',
  mark: '◇',
  color: '#64748b',
  softColor: 'rgba(100, 116, 139, .12)',
}

function findDefinition(value) {
  if (!value) return null
  return providerDefinitions.find(provider => provider.patterns.some(pattern => pattern.test(String(value)))) || null
}

function findHostDefinition(baseUrl) {
  try {
    const hostname = new URL(baseUrl).hostname.toLowerCase()
    return providerDefinitions.find(provider => provider.hosts.some(host => hostname === host || hostname.endsWith(`.${host}`))) || null
  } catch {
    return null
  }
}

/** Group discovered model IDs into recognizable model-provider families without changing source order. */
export function getModelProviderGroups(models = [], baseUrl = '') {
  if (!Array.isArray(models)) return []
  const hostProvider = findHostDefinition(baseUrl)
  const groupsByKey = new Map()

  for (const model of models) {
    if (!model?.id) continue
    const identity = `${model.id} ${model.name || ''}`
    const explicitProvider = String(model.provider || model.owned_by || model.organization || '').trim()
    const provider = findDefinition(explicitProvider)
      || findDefinition(identity)
      || (explicitProvider.trim()
        ? { ...fallbackProvider, key: `provider-${explicitProvider.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-')}`, name: explicitProvider.trim(), mark: explicitProvider.trim().slice(0, 2) }
        : hostProvider || fallbackProvider)

    let group = groupsByKey.get(provider.key)
    if (!group) {
      group = { ...provider, models: [] }
      groupsByKey.set(provider.key, group)
    }
    group.models.push(model)
  }

  return [...groupsByKey.values()]
}
