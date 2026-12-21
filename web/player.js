import { $, label } from './icons.js';

export function clock(seconds) {
  const n = Math.floor(seconds || 0);
  const pad = x => String(x).padStart(2,'0');
  return pad(Math.floor(n / 60)) + ':' + pad(n % 60);
}

export function paint(canvas, peaks, position, small=false) {
  const ratio = Math.max(1,window.devicePixelRatio || 1);
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h || !peaks?.length) return;
  canvas.width = w * ratio;
  canvas.height = h * ratio;
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  const n = Math.max(1,Math.floor(w / (small ? 4 : 5)));
  const width = small ? 2.4 : 2.9;
  for (let i=0; i<n; i++) {
    const x = i/n;
    const from = Math.floor(x * peaks.length);
    const to = Math.ceil((i+1) * peaks.length / n);
    const level = Math.max(...peaks.slice(from,to)) / 100;
    ctx.fillStyle = x < position ? '#6740ed' : small ? '#ac98f2' : '#c6baf5';
    const size = Math.min(h,Math.max(4,level*h));
    ctx.beginPath();
    ctx.roundRect(x*w, (h-size)/2, width, size, width/2);
    ctx.fill();
  }
}

export function setupPlayer(notice) {
  const audio = $('audio'), sample = $('sampleAudio'), play = $('play'), listen = $('samplePlay');
  const seek = $('seek'), download = $('download');
  let active, voice;

  function stopAll() {
    [sample, audio].forEach(a => a.pause());
  }
  function reset() {
    audio.pause();
    active = null;
    audio.removeAttribute('src');
    audio.load();
    $('resultName').textContent = '';
    $('duration').textContent = '00:00';
    $('format').disabled = play.disabled = download.disabled = seek.disabled = true;
    redraw();
  }
  function setOutput(entry) {
    if (!entry) return reset();
    stopAll();
    active = entry;
    audio.src = '/api/audio/' + active.id + '.wav';
    $('resultName').textContent = active.text;
    $('resultName').title = active.text.slice(0,180);
    $('duration').textContent = clock(active.seconds);
    $('format').disabled = play.disabled = download.disabled = seek.disabled = false;
    redraw();
  }
  function setSample(item) {
    sample.pause();
    voice = item;
    $('shortNote').hidden = !voice || voice.seconds >= 15;
    if (voice) {
      sample.src = '/api/voice?v=' + item.version;
      $('sampleLength').textContent = item.seconds.toFixed(1).replace('.',',') + ' s';
    } else {
      sample.removeAttribute('src');
      sample.load();
    }
    redraw();
  }
  function redraw() {
    const pos = active ? (audio.currentTime || 0) / active.seconds : 0;
    seek.value = Math.round(1000 * pos);
    $('elapsed').textContent = clock(audio.currentTime);
    seek.setAttribute('aria-valuetext', clock(audio.currentTime));
    paint($('track'), active?.peaks, pos);
    if (voice) paint($('sampleWave'), voice.peaks, sample.currentTime / voice.seconds, true);
  }
  function update() {
    label(play, audio.paused ? 'play' : 'pause');
    play.setAttribute('aria-label', audio.paused ? 'Phát bản đọc' : 'Tạm dừng bản đọc');
    label(listen, sample.paused ? 'play' : 'pause');
    listen.setAttribute('aria-label', sample.paused ? 'Nghe giọng mẫu' : 'Tạm dừng giọng mẫu');

  }
  async function toggle(target) {
    if (!target.paused) return target.pause();
    stopAll();
    try { await target.play(); } catch (e) {
      if (e.name !== 'AbortError') notice('Không phát được âm thanh. Hãy tải lại trang.', true);
    }
  }
  [sample,audio].forEach(a => {
    a.ontimeupdate = redraw;
    a.onplay = a.onpause = a.onended = update;
    a.onloadedmetadata = redraw;
  });
  seek.oninput = () => {
    if (active) audio.currentTime = Number(seek.value) * active.seconds / 1000;
    redraw();
  };
  play.onclick = () => toggle(audio);
  listen.onclick = () => toggle(sample);
  download.onclick = async () => {
    if (!active) return;
    const id = active.id;
    const ext = $('format').value;
    download.disabled = true;
    label(download, 'download', 'Đang tải…');
    try {
      const response = await fetch('/api/audio/' + id + '.' + ext + '?download=1');
      if (!response.ok) throw new Error();
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = response.headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1] || 'Giong-Minh.' + ext;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch {
      notice('Không tải được bản đọc. Hãy thử lại.', true);
    } finally {
      download.disabled = !active;
      label(download, 'download', 'Tải xuống');
    }
  };
  const resize = new ResizeObserver(redraw);
  resize.observe($('track'));
  resize.observe($('sampleWave'));
  reset();
  return {
    stopAll, setOutput, setSample, redraw,
    current: () => active?.id,
    playing: () => !audio.paused,
    listenTo(entry) {
      if (entry.id !== active?.id) setOutput(entry);
      toggle(audio);
    }
  };
}
