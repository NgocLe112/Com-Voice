// Runs on a dedicated worker. Only fixed public model URLs are fetched.
// VieNeu-TTS v3 Nano, Phạm Nguyễn Ngọc Bảo, Apache 2.0. See licenses/NOTICE.txt.
import * as ort from './vendor/ort.wasm.min.mjs';
import { fbank, resample, trim } from './signal.js';
import { phrases } from './language.js';
import { suggestedClip } from './sample-window.js';

ort.env.wasm.wasmPaths = new URL('./vendor/', import.meta.url).href;
ort.env.wasm.numThreads = 1;
ort.env.wasm.proxy = false;
ort.env.logLevel = 'error';
const f32 = (data, dims) => new ort.Tensor('float32', data, dims);
const mask = n => new ort.Tensor('bool', new Uint8Array(n).fill(1), [1,n]);
const tokenTensor = ids => new ort.Tensor('int64', BigInt64Array.from(ids, BigInt), [1, ids.length]);
const notify = (message, progress) => postMessage({type:'status', message, progress});
const sessions = new Map();
let cfg, lexicon, nullInputs, constants, cache, readyBytes = 0, totalBytes = 0;

async function initialize() {
  if (cfg) return;
  const [meta, words, raw] = await Promise.all(['model.json','vi.json','conditioning.bin'].map(async name => {
    const r = await fetch('./' + name);
    if (!r.ok) throw new Error('Không mở được dữ liệu ứng dụng. Hãy tải lại trang.');
    return name.endsWith('.bin') ? r.arrayBuffer() : r.json();
  }));
  lexicon = words;
  constants = new Float32Array(raw);
  totalBytes = Object.values(meta.graphs).reduce((n, file) => n + file.size, 0);
  try { cache = await caches.open('giong-minh-nano-1'); } catch {}
  cfg = meta;
}

async function graphBytes(name) {
  const {size, sha256} = cfg.graphs[name];
  const path = cfg.source + name + '.onnx';
  let buffer;
  const report = (n, local) => {
    const percent = Math.min(100, Math.floor((readyBytes + n) * 100 / totalBytes));
    notify((local ? 'Đang mở mô hình' : 'Đang tải mô hình') + ' · ' + percent + '%', 0.35 * percent / 100);
  };
  async function verify(data) {
    if (data?.byteLength !== size) return false;
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
    return Array.from(digest, n => n.toString(16).padStart(2, '0')).join('') === sha256;
  }
  try { buffer = await (await cache?.match(path))?.arrayBuffer(); } catch {}
  if (buffer && await verify(buffer)) {
    report(size, true);
    return new Uint8Array(buffer);
  }
  for (let attempt = 0; attempt < 2; attempt++) {
    const deadline = new AbortController();
    let timer;
    const reset = () => {
      clearTimeout(timer);
      timer = setTimeout(() => deadline.abort(), 60000);
    };
    try {
      report(0, false);
      reset();
      const response = await fetch(path + (attempt ? '?download=true' : ''), {
        credentials:'omit', referrerPolicy:'no-referrer', signal:deadline.signal
      });
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const reader = response.body.getReader();
      const data = new Uint8Array(size);
      let end = 0, lastNotice = 0;
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        data.set(value, end);
        end += value.length;
        if (end - lastNotice > 512000) {
          report(end, false);
          lastNotice = end;
          reset();
        }
      }
      clearTimeout(timer);
      if (end !== size || !await verify(data)) throw new Error('Invalid model file');
      try { await cache?.put(path, new Response(data)); }
      catch { postMessage({type:'temporary'}); }
      report(size, false);
      return data;
    } catch (e) {
      if (attempt) throw new Error('Không tải được mô hình. Kiểm tra kết nối tới Hugging Face, rồi bấm tạo lại.');
    } finally { clearTimeout(timer); }
  }
}

async function session(name) {
  if (sessions.has(name)) return sessions.get(name);
  const bytes = await graphBytes(name);
  const graph = await ort.InferenceSession.create(bytes, {
    executionProviders:['wasm'], graphOptimizationLevel:'all',
    enableCpuMemArena:false, enableMemPattern:false
  });
  sessions.set(name, graph);
  readyBytes += cfg.graphs[name].size;
  return graph;
}

async function extract(name, inputs) {
  const graph = await session(name);
  try {
    const out = await graph.run(inputs);
    return out[graph.outputNames[0]];
  } finally {
    await graph.release();
    sessions.delete(name);
  }
}

async function enroll(samples) {
  // All selected audio (up to 30 s) informs speaker identity. The style
  // encoder separately needs one clear, contiguous excerpt of up to 5 s.
  const features = fbank(resample(samples, 3));
  const spk = await extract('speaker_encoder', {input:f32(features, [1, features.length / 80, 80])});
  const [from, length] = suggestedClip(samples, 5);
  const part = resample(samples.subarray(Math.round(from * 48000), Math.round((from + length) * 48000)), 2);
  const latent = await extract('codec_encoder', {wav:f32(part, [1,1,part.length])});
  const [, channels, frames] = latent.dims;
  const g = cfg.group, steps = Math.min(Math.ceil(frames / g), Math.floor(5 * cfg.flow_fps));
  const ref = new Float32Array(channels * g * steps);
  for (let c = 0; c < channels; c++) {
    for (let t = 0; t < Math.min(frames, steps * g); t++) {
      const x = latent.data[c * frames + t];
      ref[(c * g + t % g) * steps + Math.floor(t / g)] =
        (x - cfg.latent_mean[c]) / cfg.latent_std[c] * cfg.latent_scale;
    }
  }
  const style = await extract('reference_encoder', {ref:f32(ref,[1,channels * g,steps]), ref_mask:mask(steps)});
  if (!spk.data.every(Number.isFinite) || !spk.data.some(x => x !== 0) || !style.data.every(Number.isFinite)) {
    throw new Error('Không nhận diện được giọng nói. Hãy chọn một bản thu rõ hơn.');
  }
  return {embedding:spk.data, style:style.data};
}

function noise(n) {
  const data = new Float32Array(n);
  for (let i = 0; i < n; i += 2) {
    const r = Math.sqrt(-2 * Math.log(1 - Math.random())), a = Math.random() * 2 * Math.PI;
    data[i] = r * Math.sin(a);
    data[i+1] = r * Math.cos(a);
  }
  return data;
}

async function context(ids, spk, style) {
  const {ctx} = await sessions.get('text_encoder').run({ids:tokenTensor(ids), style});
  return {spk, style, ctx, ctx_mask:mask(ids.length)};
}

async function speak(phones, voice, update) {
  const ids = [cfg.bos_id];
  for (const c of phones) if (cfg.vocab[c]) ids.push(cfg.vocab[c]);
  ids.push(cfg.eos_id);
  const full = await context(ids, f32(voice.embedding,[1,192]), f32(voice.style,[1,50,256]));
  const {log_seconds} = await sessions.get('duration_predictor').run({ctx:full.ctx, ctx_mask:full.ctx_mask, spk:full.spk});
  const frames = Math.max(2, Math.round(Math.min(15, Math.exp(log_seconds.data[0])) * cfg.flow_fps));
  const x = f32(noise(144 * frames), [1,144,frames]);
  const flow = sessions.get('vector_estimator'), steps = 12;
  for (let j = 0; j < steps; j++) {
    update(j / steps);
    const t = f32(new Float32Array([j / steps]), [1]);
    const {v} = await flow.run({x, t, ...full});
    const {v:baseline} = await flow.run({x, t, ...nullInputs});
    for (let i = 0; i < x.data.length; i++) {
      const u = baseline.data[i];
      x.data[i] += (u + cfg.cfg_default * (v.data[i] - u)) / steps;
    }
  }
  const {wav} = await sessions.get('codec_decoder').run({x});
  return trim(wav.data);
}

async function run({text, samples, profile}) {
  await initialize();
  const parts = phrases(text, lexicon);
  if (!profile) {
    profile = await enroll(samples);
    postMessage({type:'profile', profile});
  } else if (!sessions.size) {
    readyBytes = ['speaker_encoder','codec_encoder','reference_encoder']
      .reduce((sum, name) => sum + cfg.graphs[name].size, 0);
  }
  for (const name of ['text_encoder','duration_predictor','vector_estimator','codec_decoder']) await session(name);
  if (!nullInputs) {
    nullInputs = await context([cfg.bos_id,cfg.eos_id], f32(constants.slice(0,192), [1,192]),
      f32(constants.slice(192), [1,50,256]));
  }
  const pieces = [];
  let total = 0, peak = 0;
  for (let i = 0; i < parts.length; i++) {
    const status = 'Đang tạo giọng đọc' + (parts.length > 1 ? ' · ' + (i + 1) + '/' + parts.length : '');
    const pcm = await speak(parts[i].phones, profile, frac => notify(status, 0.35 + 0.65 * (i + frac) / parts.length));
    for (const x of pcm) peak = Math.max(peak, Math.abs(x));
    const gap = i + 1 === parts.length ? 0 : Math.round(parts[i].gap * 24000);
    pieces.push({pcm, start:total});
    total += pcm.length + gap;
    if (total > 24000 * 540) throw new Error('Bản đọc quá dài. Hãy chia văn bản thành hai lần đọc.');
  }
  const out = new Float32Array(total), gain = Math.min(3, 0.94 / peak);
  for (const {pcm, start} of pieces) for (let i = 0; i < pcm.length; i++) out[start+i] = pcm[i] * gain;
  postMessage({type:'audio', pcm:out}, [out.buffer]);
}

onmessage = async event => {
  try { await run(event.data); }
  catch (error) {
    console.error(error);
    const msg = error.message || '';
    postMessage({type:'error', message:/^(Không|Hãy|Đoạn|Bản|Văn bản)/.test(msg) ? msg :
      'Trình duyệt chưa chạy được mô hình. Hãy đóng bớt thẻ và thử lại trên Chrome hoặc Edge mới.'});
  }
};
