import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { TrialAudio } from '../src/utils/realtimeAudio.js'

function recorder(sampleRate) {
  const frames = []
  let Processor
  const code = readFileSync(new URL('../public/voice-capture.worklet.js', import.meta.url), 'utf8')
  runInNewContext(code, {
    sampleRate,
    AudioWorkletProcessor: class {
      port = { postMessage: (buf, transfer) => frames.push(structuredClone(buf, { transfer })) }
    },
    registerProcessor(name, ctor) {
      assert.equal(name, 'voice-capture')
      Processor = ctor
    }
  })
  const processor = new Processor()
  function feed(count, level) {
    for (let i = 0; i < count; i += 128) {
      const chunk = new Float32Array(Math.min(count - i, 128)).fill(level)
      assert.equal(processor.process([[chunk]]), true)
    }
  }
  return { processor, frames, feed }
}

for (const rate of [44100, 48000]) {
  test(`${rate} Hz yields 50 contiguous 20 ms PCM frames per second`, () => {
    const { frames, feed } = recorder(rate)
    feed(rate, 0.25)
    assert.equal(frames.length, 50)
    for (const frame of frames) {
      assert.equal(frame.byteLength, 640)
      assert.ok(new Int16Array(frame).every(value => value === 8192))
    }
  })
}

test('mute reset discards partial samples and clips rather than wrapping', () => {
  const { processor, frames, feed } = recorder(44100)
  feed(881, 0.5)
  assert.equal(frames.length, 0)
  processor.port.onmessage({ data: 'reset' })
  feed(882, -1.2)
  feed(882, 1.2)
  assert.equal(frames.length, 2)
  assert.ok(new Int16Array(frames[0]).every(value => value === -32768))
  assert.ok(new Int16Array(frames[1]).every(value => value === 32767))
})

function player() {
  const started = [], stopped = [], released = []
  const track = { stop: () => released.push('track') }
  const context = {
    currentTime: 1,
    createBuffer(channels, size, rate) {
      assert.equal(channels, 1)
      assert.equal(rate, 24000)
      const data = new Float32Array(size)
      return { duration: size / rate, getChannelData: () => data }
    },
    createBufferSource: () => ({
      connect() {}, start(t) { started.push({ t, source: this }) }, stop() { stopped.push(this) }
    }),
    async close() { released.push('context') }
  }
  const audio = Object.assign(Object.create(TrialAudio.prototype), {
    track, stream: { getTracks: () => [track] }, context, sources: new Set(), nextTime: 0,
    input: { disconnect: () => released.push('disconnect'), connect: () => released.push('connect') },
    capture: { port: { close: () => released.push('port'), postMessage: msg => released.push(msg) } }
  })
  return { audio, started, stopped, released }
}

test('PCM playback is contiguous, interrupt stops only pending sources and resets timing', () => {
  const { audio, started, stopped } = player()
  const frame = new Int16Array(480).fill(-16384).buffer
  audio.play(frame)
  audio.play(frame)
  assert.equal(started[0].source.buffer.getChannelData(0)[0], -0.5)
  assert.equal(started[1].t, started[0].t + 0.02)
  started[0].source.onended()
  audio.interrupt()
  assert.deepEqual(stopped, [started[1].source])
  audio.play(frame)
  assert.equal(started[2].t, started[0].t)
  audio.close()
  assert.equal(stopped.length, 2)
})

test('mute disconnects input, unmute resets capture and close releases once', () => {
  const { audio, released } = player()
  audio.setMuted(true)
  assert.equal(audio.track.enabled, false)
  audio.setMuted(false)
  assert.equal(audio.track.enabled, true)
  audio.close()
  audio.close()
  assert.deepEqual(released, ['disconnect', 'reset', 'connect', 'track', 'disconnect', 'port', 'context'])
})
