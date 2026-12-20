// Integrate samples over each 16 kHz interval, retaining fractional boundaries
// across render quanta (in particular for 44.1 kHz input). No microphone monitor.
class VoiceCapture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Int16Array(320)
    this.reset()
    this.port.onmessage = () => this.reset()
  }

  reset() {
    this.used = 0
    this.sum = 0
    this.remaining = sampleRate
  }

  process(inputs) {
    const channel = inputs[0]?.[0]
    if (!channel) return true
    for (let i = 0; i < channel.length; i++) {
      let weight = 16000
      while (weight > 0) {
        const take = Math.min(weight, this.remaining)
        this.sum += channel[i] * take
        this.remaining -= take
        weight -= take
        if (this.remaining > 0) break
        const sample = this.sum / sampleRate
        this.frame[this.used++] = Math.max(-32768, Math.min(32767, Math.round(sample * 32768)))
        this.remaining = sampleRate
        this.sum = 0
        if (this.used === this.frame.length) {
          this.port.postMessage(this.frame.buffer, [this.frame.buffer])
          this.frame = new Int16Array(320)
          this.used = 0
        }
      }
    }
    return true
  }
}
registerProcessor('voice-capture', VoiceCapture)
