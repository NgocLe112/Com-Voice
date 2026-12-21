import { $, label } from './icons.js';
import { suggestedClip, maxSeconds } from './sample-window.js';

const rate = 48000;
const message = 'Không đọc được âm thanh. Hãy thử tệp WAV, MP3 hoặc M4A khác.';

export function encodeWave(samples, start, length, sampleRate = rate) {
  const offset = Math.min(Math.round(start * sampleRate), Math.max(0,samples.length - 3 * sampleRate));
  const size = Math.min(samples.length - offset, Math.round(length * sampleRate));
  const buffer = new ArrayBuffer(44 + size * 2);
  const view = new DataView(buffer);
  function ascii(at, text) {
    for (const c of text) view.setUint8(at++, c.charCodeAt(0));
  }
  ascii(0, 'RIFF');
  view.setUint32(4, buffer.byteLength - 8, true);
  ascii(8, 'WAVEfmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, 2 * sampleRate, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ascii(36, 'data');
  view.setUint32(40, size * 2, true);
  for (let i = 0; i < size; i++) {
    const value = Math.max(-1, Math.min(1, samples[i + offset]));
    view.setInt16(44 + i * 2, Math.round(value * 32767), true);
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

async function decode(blob) {
  if (blob.size > 25 * 1024 * 1024) throw new Error('Hãy chọn tệp âm thanh không quá 25 MB.');
  const tempURL = URL.createObjectURL(blob);
  try {
    const probe = new Audio();
    probe.preload = 'metadata';
    await new Promise(resolve => {
      const timer = setTimeout(resolve, 2000);
      probe.onloadedmetadata = probe.onerror = () => { clearTimeout(timer); resolve(); };
      probe.src = tempURL;
    });
    if (Number.isFinite(probe.duration) && probe.duration > 600) {
      throw new Error('Bản thu dài quá 10 phút. Hãy chọn một tệp ngắn hơn.');
    }
  } finally {
    URL.revokeObjectURL(tempURL);
  }
  const ctx = new OfflineAudioContext(1, 1, rate);
  let decoded;
  try {
    decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
  } catch {
    throw new Error(message);
  }
  if (decoded.duration < 3) throw new Error('Cần ít nhất 3 giây. Hãy thử nói tự nhiên trong 20–30 giây.');
  if (decoded.numberOfChannels === 1) return decoded.getChannelData(0);
  const mono = new Float32Array(decoded.length);
  for (let channel = 0; channel < decoded.numberOfChannels; channel++) {
    const samples = decoded.getChannelData(channel);
    for (let j = 0; j < samples.length; j++) mono[j] += samples[j] / decoded.numberOfChannels;
  }
  return mono;
}

function drawMeter(buffer) {
  const canvas = $('meter');
  canvas.width = Math.max(100, canvas.clientWidth * 2);
  canvas.height = 90;
  const ctx = canvas.getContext('2d');
  const bars = Math.floor(canvas.width / 11);
  ctx.fillStyle = buffer ? '#8450fa' : '#d8d0ef';
  for (let i = 0; i < bars; i++) {
    const level = buffer ? Math.abs(buffer[Math.floor(i * buffer.length / bars)] - 128) : 0;
    const h = Math.min(85, 6 + level * 2.4);
    ctx.beginPath();
    ctx.roundRect(i * 11, 45 - h / 2, 6, h, 3);
    ctx.fill();
  }
}

export function setupCapture({save, isBusy, pause}) {
  const dialog = $('capture');
  const file = $('audioFile');
  const duration = $('length'), start = $('start'), review = $('review');
  const take = $('take'), alternate = $('alternate');
  let serial = 0, stream, recorder, frame, context, autoStop, clip, reference, reviewURL;
  let mode, source;

  function releaseMic() {
    clearTimeout(autoStop);
    cancelAnimationFrame(frame);
    if (recorder?.state === 'recording') recorder.stop();
    recorder = null;
    stream?.getTracks().forEach(track => track.stop());
    stream = null;
    context?.close().catch(() => {});
    context = null;
  }
  function releaseReview() {
    review.pause();
    review.removeAttribute('src');
    review.load();
    if (reviewURL) URL.revokeObjectURL(reviewURL);
    reviewURL = null;
    reference = clip = null;
  }
  function dispose() {
    serial++;
    releaseMic();
    releaseReview();
  }
  dialog.addEventListener('close', () => {
    // A queued close event must not cancel a newly opened file.
    if (!dialog.open) dispose();
  });
  window.addEventListener('pagehide', dispose);
  dialog.addEventListener('cancel', event => {
    if (mode === 'saving') event.preventDefault();
  });
  function error(text) {
    $('micError').textContent = text || '';
    $('micError').hidden = !text;
  }
  function display(next) {
    mode = next;
    const busy = ['decoding','opening','saving'].includes(next);
    const preview = next === 'review' || next === 'saving';
    const live = next === 'recording';
    dialog.querySelector('.close').disabled = next === 'saving';
    $('recordPane').hidden = preview || next === 'decoding' || next === 'fileError';
    $('reviewPane').hidden = !preview;
    $('captureTitle').textContent = preview ? 'Nghe lại giọng mẫu' :
      (source === 'file' ? 'Thêm giọng mẫu' : 'Thu giọng mẫu');
    take.disabled = busy;
    alternate.disabled = busy || live;
    take.classList.toggle('live', live);
    $('recordTime').classList.toggle('live', live);
    alternate.textContent = preview && source === 'mic' ? 'Thu lại' : 'Chọn tệp khác';
    if (next === 'fileError') alternate.textContent = 'Thu âm';
    if (next === 'idle' || next === 'opening') alternate.textContent = 'Chọn tệp';
    start.disabled = duration.disabled = $('voiceName').disabled = busy;
    const choices = {
      idle:['mic','Bắt đầu thu'], opening:['mic','Đang mở mic…'], recording:['stop','Dừng thu'],
      decoding:['wave','Đang đọc tệp…'], review:['check','Dùng giọng này'],
      saving:['check','Đang lưu…'], fileError:['upload','Chọn tệp khác']
    };
    label(take, ...choices[next]);
    if (next === 'idle') {
      $('recordTime').textContent = '0,0 / ' + maxSeconds + ' giây';
      drawMeter();
    }
  }

  function openMic() {
    if (isBusy()) return;
    pause();
    dispose();
    source = 'mic';
    error();
    if (!dialog.open) dialog.showModal();
    display('idle');
    take.focus();
  }

  function updateClip() {
    if (!reference) return;
    error();
    const seconds = reference.length / rate;
    duration.max = Math.min(maxSeconds, seconds - Number(start.value));
    const begin = Number(start.value);
    const span = Math.min(Number(duration.value), seconds - begin);
    const fmt = n => n.toLocaleString('vi-VN', {maximumFractionDigits:2}) + ' giây';
    $('startValue').textContent = fmt(begin);
    $('lengthValue').textContent = fmt(span);
    $('reviewHelp').textContent = 'Mẫu dài ' + fmt(span) + '. ' +
      (span < 15 ? 'Bạn có thể dùng mẫu này hoặc chọn 20–30 giây để có thêm dữ liệu.' :
      'Hãy nghe lại và kiểm tra xem có lẫn tiếng nhạc hay giọng người khác không.');
    review.pause();
    if (reviewURL) URL.revokeObjectURL(reviewURL);
    clip = encodeWave(reference, begin, span);
    reviewURL = URL.createObjectURL(clip);
    review.src = reviewURL;
  }
  [start,duration].forEach(input => input.addEventListener('input', updateClip));

  async function prepare(blob, origin) {
    if (isBusy()) return;
    pause();
    dispose();
    const id = serial;
    source = origin;
    error();
    if (!dialog.open) dialog.showModal();
    display('decoding');
    try {
      const mono = await decode(blob);
      if (serial !== id) return;
      reference = mono;
      $('more').open = false;
      $('voiceName').value = '';
      const seconds = reference.length / rate;
      const [from, span] = suggestedClip(mono);
      $('trim').hidden = seconds <= 3.05 || (origin === 'mic' && seconds - span < 0.5);
      start.max = Math.max(0, seconds - 3);
      start.value = from;
      duration.max = Math.min(seconds, maxSeconds);
      duration.value = span;
      display('review');
      updateClip();
    } catch (e) {
      if (serial !== id) return;
      display(origin === 'file' ? 'fileError' : 'idle');
      error(e.message || message);
    }
  }

  async function begin() {
    const id = ++serial;
    error();
    display('opening');
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw new Error();
      const input = await navigator.mediaDevices.getUserMedia({
        audio: {channelCount:1, echoCancellation:true, noiseSuppression:true}, video:false
      });
      if (serial !== id) {
        input.getTracks().forEach(track => track.stop());
        return;
      }
      stream = input;
      context = new AudioContext();
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      context.createMediaStreamSource(stream).connect(analyser);
      const buffer = new Uint8Array(analyser.fftSize);
      recorder = new MediaRecorder(stream);
      const chunks = [];
      const type = recorder.mimeType;
      recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = () => {
        if (id !== serial) return;
        releaseMic();
        prepare(new Blob(chunks, {type: type || chunks[0]?.type}), 'mic');
      };
      recorder.onerror = () => {
        if (serial !== id) return;
        dispose();
        display('idle');
        error('Bản thu bị gián đoạn. Hãy kiểm tra micro và thử lại.');
      };
      recorder.start();
      display('recording');
      const t0 = performance.now();
      function animate(now) {
        const elapsed = Math.min(maxSeconds, Math.max(0,(now - t0) / 1000));
        $('recordTime').textContent = elapsed.toFixed(1).replace('.', ',') + ' / ' + maxSeconds + ' giây';
        analyser.getByteTimeDomainData(buffer);
        drawMeter(buffer);
        frame = requestAnimationFrame(animate);
      }
      frame = requestAnimationFrame(animate);
      autoStop = setTimeout(endTake, maxSeconds * 1000);
    } catch (e) {
      if (serial !== id) return;
      releaseMic();
      display('idle');
      error(e.name === 'NotAllowedError' ?
        'Quyền micro đang bị tắt. Hãy cho phép micro trong cài đặt trang, hoặc chọn tệp thu sẵn.' :
        'Không mở được micro. Hãy kiểm tra thiết bị, mở bằng Chrome hoặc Edge, hoặc chọn tệp thu sẵn.');
    }
  }

  function endTake() {
    if (recorder?.state === 'recording') {
      clearTimeout(autoStop);
      recorder.stop();
      take.disabled = true;
    }
  }
  take.onclick = async () => {
    if (mode === 'fileError') file.click();
    else if (mode === 'idle') await begin();
    else if (mode === 'recording') endTake();
    else if (mode === 'review') {
      display('saving');
      review.pause();
      try {
        await save(clip,$('voiceName').value.trim());
        dialog.close();
      } catch (e) {
        display('review');
        error(e.message);
      }
    }
  };
  alternate.onclick = () => {
    if (mode === 'fileError' || (mode === 'review' && source === 'mic')) openMic();
    else file.click();
  };
  $('record').onclick = $('recordMore').onclick = openMic;
  $('upload').onclick = $('uploadMore').onclick = () => file.click();
  file.onchange = () => {
    if (file.files[0]) prepare(file.files[0], 'file');
    file.value = '';
  };
  const panel = $('reference');
  panel.ondragover = e => {
    e.preventDefault();
    if (!isBusy()) panel.classList.add('drag');
  };
  panel.ondragleave = e => { if (!panel.contains(e.relatedTarget)) panel.classList.remove('drag'); };
  panel.ondrop = e => {
    e.preventDefault();
    panel.classList.remove('drag');
    if (e.dataTransfer.files[0]) prepare(e.dataTransfer.files[0], 'file');
  };
}
