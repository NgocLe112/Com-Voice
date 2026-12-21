// The reference recorder supplies mono 48 kHz PCM. Low-pass before decimating.
export function resample(samples, ratio) {
  const radius = 32 * ratio, kernel = [], cutoff = 0.95 / ratio;
  let sum = 0;
  for (let j = -radius; j <= radius; j++) {
    const phase = Math.PI * j / radius;
    const sinc = j ? Math.sin(Math.PI * cutoff * j) / (Math.PI * j) : cutoff;
    const w = sinc * (0.42 + 0.5 * Math.cos(phase) + 0.08 * Math.cos(2 * phase));
    kernel.push(w);
    sum += w;
  }
  const dst = new Float32Array(Math.round(samples.length / ratio));
  for (let n = 0; n < dst.length; n++) {
    const start = n * ratio - radius;
    let value = 0;
    for (let j = Math.max(0, -start); j < Math.min(kernel.length, samples.length - start); j++) {
      value += samples[start + j] * kernel[j];
    }
    dst[n] = value / sum;
  }
  return dst;
}

const N = 512, bins = 80;
const windowPovey = Float64Array.from({length:400}, (_, i) =>
  (0.5 - 0.5 * Math.cos(2 * Math.PI * i / 399)) ** 0.85);
const cos = Float64Array.from({length:N / 2}, (_, i) => Math.cos(-2 * Math.PI * i / N));
const sin = Float64Array.from({length:N / 2}, (_, i) => Math.sin(-2 * Math.PI * i / N));
const reverse = Uint16Array.from({length:N}, (_, i) => {
  let r = 0;
  for (let k = 0; k < 9; k++) r = (r << 1) | ((i >>> k) & 1);
  return r;
});
const mel = f => Math.log1p(f / 700);
const bank = Array.from({length:bins}, (_, i) => {
  const pairs = [];
  for (let j = 1; j < N / 2; j++) {
    const coord = (mel(16000 * j / N) - mel(20)) * (bins + 1) / (mel(8000) - mel(20));
    const weight = 1 - Math.abs(coord - (i + 1));
    if (weight > 0) pairs.push([j, weight]);
  }
  return pairs;
});

// 25 ms frames, 10 ms stride and mean-normalized log mel energy at 16 kHz.
export function fbank(pcm) {
  const frames = 1 + Math.floor((pcm.length - 400) / 160);
  const feats = new Float32Array(frames * bins), means = new Float64Array(bins);
  const re = new Float64Array(N), im = new Float64Array(N);
  for (let frame = 0; frame < frames; frame++) {
    const start = frame * 160;
    let dc = 0;
    for (let j = 0; j < 400; j++) dc += pcm[start + j];
    dc /= 400;
    im.fill(0);
    re.fill(0);
    let last = pcm[start] - dc;
    for (let j = 0; j < 400; j++) {
      const x = pcm[start + j] - dc;
      re[reverse[j]] = (x - 0.97 * last) * windowPovey[j];
      last = x;
    }
    for (let width = 2; width <= N; width *= 2) {
      for (let base = 0; base < N; base += width) {
        for (let j = 0; j < width / 2; j++) {
          const a = base + j, b = a + width / 2, k = j * N / width;
          const u = re[b] * cos[k] - im[b] * sin[k];
          const v = re[b] * sin[k] + im[b] * cos[k];
          re[b] = re[a] - u; im[b] = im[a] - v;
          re[a] += u; im[a] += v;
        }
      }
    }
    for (let j = 0; j < N / 2; j++) re[j] = re[j] ** 2 + im[j] ** 2;
    for (let j = 0; j < bins; j++) {
      let power = 0;
      for (const [k, w] of bank[j]) power += re[k] * w;
      const x = Math.log(Math.max(1.192092896e-7, power));
      feats[frame * bins + j] = x;
      means[j] += x / frames;
    }
  }
  for (let j = 0; j < feats.length; j++) feats[j] -= means[j % bins];
  return feats;
}

export function trim(pcm) {
  let a = 0, b = pcm.length;
  while (a < b && Math.abs(pcm[a]) < 0.008) a++;
  while (b > a && Math.abs(pcm[b - 1]) < 0.008) b--;
  if (b - a < 480 || !pcm.every(Number.isFinite)) throw new Error('Đoạn đọc quá ngắn. Hãy thử một câu đầy đủ hơn.');
  const out = pcm.slice(Math.max(0, a - 800), Math.min(pcm.length, b + 1440));
  for (let j = 0; j < 180; j++) {
    out[j] *= j / 180;
    out[out.length - 1 - j] *= j / 180;
  }
  return out;
}
