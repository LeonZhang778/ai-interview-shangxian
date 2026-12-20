export class RealtimeAudio {
  constructor() {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode || !window.AudioContext) {
      throw new Error('请在支持麦克风和 AudioWorklet 的浏览器中通过 HTTPS 或 localhost 访问。')
    }
    this.context = new AudioContext({ latencyHint: 'interactive' })
    this.sources = new Set()
    this.nextTime = 0
  }

  async open(onFrame, onFailure) {
    const context = this.context
    await context.resume()
    await context.audioWorklet.addModule(`${import.meta.env.BASE_URL}voice-capture.worklet.js`)
    if (this.closed) return
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true }
    })
    if (this.closed) {
      stream.getTracks().forEach(track => track.stop())
      return
    }
    this.stream = stream
    this.track = stream.getAudioTracks()[0]
    this.track.onended = onFailure
    this.input = context.createMediaStreamSource(stream)
    this.capture = new AudioWorkletNode(context, 'voice-capture', { numberOfOutputs: 0 })
    this.capture.onprocessorerror = onFailure
    this.capture.port.onmessage = ({ data }) => onFrame(data)
  }

  setMuted(muted) {
    this.track.enabled = !muted
    if (muted) this.input.disconnect()
    else {
      this.capture.port.postMessage('reset')
      this.input.connect(this.capture)
    }
  }

  play(data) {
    const pcm = new Int16Array(data)
    if (!pcm.length) return
    const context = this.context
    const buffer = context.createBuffer(1, pcm.length, 24000)
    const floats = buffer.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) floats[i] = pcm[i] / 32768
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(context.destination)
    source.onended = () => this.sources.delete(source)
    this.sources.add(source)
    const start = this.nextTime > context.currentTime ? this.nextTime : context.currentTime + 0.035
    source.start(start)
    this.nextTime = start + buffer.duration
    return start
  }

  interrupt() {
    for (const source of this.sources) source.stop()
    this.sources.clear()
    this.nextTime = 0
  }

  close() {
    if (this.closed) return
    this.closed = true
    this.interrupt()
    this.stream?.getTracks().forEach(track => track.stop())
    this.input?.disconnect()
    this.capture?.port.close()
    this.context.close().catch(() => {})
  }
}
