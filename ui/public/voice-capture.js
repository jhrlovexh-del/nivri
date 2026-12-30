// Mono samples only. Never copy microphone input to the output bus.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = new Float32Array(3200);
    this.length = this.total = 0;
    this.ended = false;
    this.port.onmessage = () => {
      if (!this.ended) this.flush(true);
    };
  }
  flush(final) {
    this.port.postMessage({
      samples: this.samples.slice(0, this.length),
      final,
    });
    this.length = 0;
    this.ended = final;
  }
  process(inputs) {
    if (this.ended) return false;
    for (const x of inputs[0]?.[0] ?? []) {
      this.samples[this.length++] = x;
      this.total++;
      if (this.length === 3200) this.flush(this.total >= 120 * 16000);
      if (this.ended) return false;
    }
    return true;
  }
}
registerProcessor("nivri-capture", Capture);
