// Analyze mono 48 kHz PCM. Score contiguous 50 ms frames so that a quiet intro
// or an overloaded section is less likely to become the prompt for the model.
export const maxSeconds = 30;
const frames = 20, step = 48000 / frames;
export function suggestedClip(samples, limit = maxSeconds) {
  const windowSize = limit * frames;
  const energy = new Float32Array(Math.floor(samples.length / step));
  let peak = 0;
  for (let i = 0; i < energy.length; i++) {
    let sum = 0;
    for (let j = i * step; j < (i + 1) * step; j += 4) sum += samples[j] ** 2;
    energy[i] = Math.sqrt(sum * 4 / step);
    peak = Math.max(peak, energy[i]);
  }
  const threshold = Math.max(0.001, peak * 0.035);
  const score = x => x < threshold ? 0 : x > 0.75 ? -1 : 1;
  let active = 0, best = -Infinity, bestStart = 0;
  for (let i = 0; i < energy.length; i++) {
    active += score(energy[i]);
    const first = i + 1 - windowSize;
    if (first < 0) continue;
    if (first > 0) active -= score(energy[first - 1]);
    const quality = active - 2 * Number(energy[i] >= threshold)
                           - 2 * Number(energy[first] >= threshold);
    if (quality > best) {
      bestStart = first;
      best = quality;
    }
  }
  let left = bestStart, right = Math.min(energy.length, left + windowSize);
  while (left < right && energy[left] < threshold) left++;
  while (right > left && energy[right - 1] < threshold) right--;
  if (left === right) return [0, Math.min(limit, samples.length / 48000)];
  // Three frames of padding keep the attack and release of the first/last words.
  const size = Math.min(windowSize, energy.length, Math.max(3 * frames, right - left + 6));
  const offset = Math.max(0, Math.min(energy.length - size, Math.floor((left + right - size) / 2)));
  return [offset / frames, size / frames];
}
