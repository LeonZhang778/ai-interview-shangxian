// Only the next in-app navigation may reuse the explicit lobby confirmation.
let entry
export function allowVoiceEntry(id, { record, allowInterrupt }) {
  entry = { id: String(id), record, allowInterrupt }
}
export function consumeVoiceEntry(id) {
  const next = entry
  entry = null
  return next?.id === String(id) ? next : null
}

export const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
export function deviceIssue(realtime = false) {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) return '请使用 HTTPS 或本机地址访问，并启用麦克风。'
  if (realtime) return window.AudioContext && window.AudioWorkletNode && window.WebSocket
    ? '' : '此浏览器不支持实时音频，请更换浏览器。'
  if (!Recognition || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return '浏览器不支持语音对话，请使用支持语音识别的浏览器，或选择文字面试。'
  return ''
}
export function openMic() {
  return navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
}
export function stopMic(stream) {
  stream?.getTracks().forEach(track => track.stop())
}
export function utterance(text) {
  const line = new SpeechSynthesisUtterance(text)
  line.lang = 'zh-CN'
  const voice = speechSynthesis.getVoices().find(v => /^zh[-_]CN/i.test(v.lang))
  if (voice) line.voice = voice
  return line
}
