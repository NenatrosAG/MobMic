/**
 * audio-processor.js - Low Latency AudioWorklet for MobMic
 * Captures microphone audio blocks and passes them directly to main thread.
 */
class MobMicProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.bufferSize = 512; // ~10.6ms buffer at 48kHz
    this._buffer = new Float32Array(this.bufferSize);
    this._bytesWritten = 0;
  }

  process(inputs, outputs, parameters) {
    const input = inputs[0];
    if (!input || input.length === 0) return true;

    const channel = input[0]; // mono channel
    if (!channel) return true;

    for (let i = 0; i < channel.length; i++) {
      this._buffer[this._bytesWritten++] = channel[i];

      if (this._bytesWritten >= this.bufferSize) {
        // Post full chunk to main thread
        this.port.postMessage(this._buffer.slice());
        this._bytesWritten = 0;
      }
    }

    return true;
  }
}

registerProcessor('mobmic-processor', MobMicProcessor);
