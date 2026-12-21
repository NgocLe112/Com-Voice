import { $, icon, label } from './icons.js';
import { setupCapture, encodeWave } from './record.js';
import { setupPlayer, clock } from './player.js';
import { openLibrary, read, write } from './library.js';

const text = $('text'), submit = $('create');
let voice, toastTimer, worker, idle, busy = false;
const player = setupPlayer(notify);
function notify(message, error=false) {
  const box = $('toast');
  box.textContent = message;
  box.classList.toggle('error',error);
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, error ? 6000 : 3200);
}
function report(e) { notify(e.message,true); }
function problem(message = '') {
  $('problem').textContent = message;
  $('problem').hidden = !message;
}
function question(title, message, action, danger=false) {
  const dialog = $('confirm');
  $('confirmTitle').textContent = title;
  $('confirmText').textContent = message;
  $('accept').textContent = action;
  $('accept').classList.toggle('danger',danger);
  dialog.returnValue = '';
  dialog.showModal();
  return new Promise(resolve => {
    dialog.onclose = () => resolve(dialog.returnValue === 'yes');
    $('accept').onclick = () => dialog.close('yes');
  });
}
document.querySelectorAll('.close').forEach(b => {
  b.onclick = () => b.closest('dialog').close('');
});

function count() {
  const n = Array.from(text.value.normalize('NFC')).length;
  $('count').textContent = n.toLocaleString('vi-VN') + ' / 2.000';
  $('count').classList.toggle('error', n > 2000);
  text.setAttribute('aria-invalid', n > 2000 ? 'true' : 'false');
  return n;
}
text.oninput = count;

function toggleOptions(show) {
  $('manageVoice').hidden = !show;
  $('changeVoice').setAttribute('aria-expanded', String(show));
}
$('changeVoice').onclick = () => toggleOptions($('manageVoice').hidden);


function peaks(samples) {
  const width = Math.ceil(samples.length / 320);
  const bins = new Float32Array(320);
  for (let i = 0; i < samples.length; i++) {
    const k = Math.floor(i/width);
    bins[k] = Math.max(bins[k], Math.abs(samples[i]));
  }
  const max = Math.max(0.001, ...bins);
  return Array.from(bins, x => Math.round(100 * (x / max) ** 0.65));
}

async function sampleData(blob) {
  // Our recorder always encodes 48 kHz 16-bit mono PCM.
  const pcm = new Int16Array(await blob.arrayBuffer(),44);
  let dc = 0, clipped = 0;
  for (const x of pcm) {
    dc += x;
    if (Math.abs(x) > 32600) clipped++;
  }
  if (clipped > pcm.length * 0.035) throw new Error('Bản thu bị vỡ tiếng. Hãy giảm âm lượng micro rồi thử lại.');
  dc /= pcm.length;
  const samples = Float32Array.from(pcm, x => (x - dc) / 32768);
  let peak = 0, active = 0;
  for (const x of samples) peak = Math.max(peak,Math.abs(x));
  for (let i = 0; i < samples.length - 959; i += 960) {
    let e = 0;
    for (let j = 0; j < 960; j++) e += samples[i+j] ** 2;
    if (Math.sqrt(e/960) > Math.max(0.001,peak*0.02)) active++;
  }
  if (peak < 0.008 || active < 50) throw new Error('Không nghe rõ giọng. Hãy thu lại gần micro hơn hoặc chọn đoạn khác.');
  return samples.map(s => 0.9 * s / peak);
}

function release() {
  clearTimeout(idle);
  worker?.terminate();
  worker = null;
}

async function refreshVoice() {
  const list = await read('voices');
  const id = await read('meta','active');
  const next = list.find(v => v.id === id) || list[0];
  $('voiceChoice').replaceChildren(...list.map(v => new Option(v.name, v.id, v === next, v === next)));
  $('choiceWrap').hidden = list.length < 2;
  if (voice?.id !== next?.id) release();
  voice = next;
  $('newVoice').hidden = !!voice;
  $('savedVoice').hidden = !voice;
  $('savedName').textContent = voice?.name || '';
  toggleOptions(false);
  player.setSample(voice);
}

setupCapture({
  isBusy: () => busy,
  pause: player.stopAll,
  save: async (wav, name) => {
    const samples = await sampleData(wav);
    const existing = await read('voices');
    const used = n => existing.some(v => v.name.toLowerCase() === n.toLowerCase());
    if (!name) {
      name = 'Giọng của tôi';
      for (let i = 2; used(name); i++) name = 'Giọng của tôi ' + i;
    }
    if (used(name)) throw new Error('Tên này đã có. Hãy đặt tên khác cho giọng mẫu.');
    const id = crypto.randomUUID();
    const row = {id, name, wav, created:Date.now(), seconds:samples.length/48000, peaks:peaks(samples)};
    await write([['voices',id,row],['meta','active',id]]);
    await refreshVoice();
    problem();
    $('capture').addEventListener('close', () => text.focus(), {once:true});
  }
});
$('voiceChoice').onchange = async event => {
  if (busy) return;
  player.stopAll();
  await write([['meta','active',event.target.value]]);
  await refreshVoice();
};
$('deleteVoice').onclick = async () => {
  if (!voice || busy) return;
  if (!await question('Xóa giọng mẫu?', 'Mẫu “' + voice.name + '” sẽ bị xóa trên trình duyệt này. Các bản đọc đã tạo vẫn được giữ lại.', 'Xóa mẫu', true)) return;
  player.stopAll();
  await write([['voices',voice.id],['meta','active']]);
  await refreshVoice();
};

async function refreshHistory() {
  const latest = (await read('history'))[0];
  $('historyButton').hidden = !latest;
  if (!player.current() && latest) {
    const wav = await read('audio', latest.id);
    if (wav) displayOutput({...latest, wav});
  }
}

function displayOutput(entry) {
  player.setOutput(entry);
  $('player').hidden = !entry && !busy;
  $('output').hidden = !entry || busy;
}
function showPlayer() {
  if ($('player').getBoundingClientRect().bottom > innerHeight) {
    $('player').scrollIntoView({block:'nearest',behavior:'smooth'});
  }
}
async function showHistory() {
  const state = {entries:await read('history')};
  const list = $('entries');
  list.replaceChildren();
  if (!state.entries.length) {
    $('historyButton').hidden = true;
    $('history').close();
    return;
  }
  for (let entry of state.entries) {
    const row = document.createElement('div');
    row.className = 'entry row';
    const open = document.createElement('button');
    open.className = 'entryOpen';
    const copy = document.createElement('span');
    const title = document.createElement('strong');
    title.textContent = entry.text;
    const info = document.createElement('small');
    const date = new Date(entry.created).toLocaleString('vi-VN', {dateStyle:'short',timeStyle:'short'});
    info.textContent = [date, clock(entry.seconds), entry.voice_name].filter(Boolean).join(' · ');
    copy.append(title,info);
    open.append(icon('play'), copy);
    open.onclick = async () => {
      const wav = await read('audio',entry.id);
      if (!wav) return showHistory();
      entry = {...entry, wav};
      $('history').close();
      displayOutput(entry);
      player.listenTo(entry);
      showPlayer();
    };
    const remove = document.createElement('button');
    remove.className = 'iconButton danger';
    remove.setAttribute('aria-label','Xóa bản đọc');
    label(remove,'trash');
    remove.onclick = async () => {
      if (!await question('Xóa bản đọc?', 'Bản đọc và văn bản đi kèm sẽ bị xóa khỏi ứng dụng.', 'Xóa', true)) return;
      try {
        if (player.current() === entry.id) displayOutput(null);
        await write([['history',entry.id],['audio',entry.id]]);
        await refreshHistory();
        await showHistory();
      } catch (e) { $('history').close(); report(e); }
    };
    row.append(open,remove);
    list.append(row);
  }
  if (!$('history').open) $('history').showModal();
}
$('historyButton').onclick = () => showHistory().catch(report);


function setBusy(value) {
  busy = value;
  for (const id of ['record','upload','uploadMore','recordMore','voiceChoice','deleteVoice',
    'historyButton','create','changeVoice','clearModel']) $(id).disabled = busy;
  text.readOnly = busy;
  $('processing').hidden = !busy;
  $('output').hidden = busy || !player.current();
  $('player').hidden = !busy && !player.current();
  $('stop').disabled = false;
  label(submit,'wave',busy ? 'Đang tạo…' : 'Tạo giọng đọc');
  if (busy) {
    $('phase').textContent = 'Đang chuẩn bị giọng mẫu…';
    $('progress').removeAttribute('value');
    showPlayer();
  } else player.redraw();
}
function failure(message) {
  release();
  setBusy(false);
  problem(message);
}

function startWorker(script, samples) {
  if (!worker) worker = new Worker('./synth.js', {type:'module'});
  const current = worker;
  current.onerror = e => {
    if (current === worker) failure('Không thể mở bộ tạo giọng. Hãy tải lại trang bằng Chrome, Edge hoặc Safari mới.');
  };
  current.onmessage = async event => {
    if (current !== worker || !busy) return;
    const m = event.data;
    if (m.type === 'status') {
      $('phase').textContent = m.message;
      $('progress').max = 1;
      $('progress').value = m.progress;
    } else if (m.type === 'temporary') {
      notify('Trình duyệt không còn chỗ lưu mô hình. Bạn vẫn có thể tạo bản đọc lần này.');
    } else if (m.type === 'profile') {
      voice.profile = m.profile;
      // Save derived features only for a voice still present in this browser.
      const selected = voice;
      if (await read('voices', selected.id)) await write([['voices',selected.id,selected]]);
    } else if (m.type === 'error') failure(m.message);
    else if (m.type === 'audio') {
      $('stop').disabled = true;
      const entry = {id:crypto.randomUUID(), text:script, created:Date.now(), seconds:m.pcm.length/24000,
        voice_name:voice.name, peaks:peaks(m.pcm)};
      const wav = encodeWave(m.pcm, 0, entry.seconds, 24000);
      await write([['history',entry.id,entry],['audio',entry.id,wav]]);
      displayOutput({...entry,wav});
      $('historyButton').hidden = false;
      $('firstUse').hidden = true;
      setBusy(false);
      showPlayer();
      idle = setTimeout(release, 60000);
    }
  };
  current.postMessage({text:script,samples,profile:voice.profile},samples ? [samples.buffer] : []);
}

submit.onclick = async () => {
  if (busy || submit.disabled) return;
  problem();
  if (!voice) {
    $('upload').focus();
    return notify('Hãy tải giọng lên hoặc thu âm trước.');
  }
  const script = text.value.trim();
  if (!script || count() > 2000) {
    text.focus();
    return notify(script ? 'Mỗi lần đọc tối đa 2.000 ký tự.' : 'Hãy nhập văn bản cần đọc.');
  }
  clearTimeout(idle);
  player.stopAll();
  toggleOptions(false);
  setBusy(true);
  try {
    const samples = voice.profile ? null : await sampleData(voice.wav);
    if (busy) startWorker(script, samples);
  } catch (e) { failure(e.message); }
};
$('stop').onclick = () => {
  release();
  setBusy(false);
  notify('Đã dừng tạo bản đọc.');
};
text.onkeydown = e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    submit.click();
  }
};
$('clearModel').onclick = async () => {
  if (busy || !await question('Xóa mô hình?', 'Bạn sẽ cần tải lại mô hình khi tạo bản đọc mới.', 'Xóa mô hình', true)) return;
  release();
  try {
    await caches.delete('giong-minh-nano-1');
    $('firstUse').hidden = false;
    notify('Đã xóa bộ nhớ đệm của mô hình.');
  } catch { notify('Trình duyệt không cho phép quản lý bộ nhớ đệm.',true); }
};

async function boot() {
  count();
  await openLibrary();
  await refreshVoice();
  await refreshHistory();
  submit.disabled = false;
  try {
    const cache = await caches.open('giong-minh-nano-1');
    const keys = (await cache.keys()).map(r => r.url);
    const needed = ['text_encoder','duration_predictor','codec_decoder','vector_estimator'];
    if (!voice?.profile) needed.push('speaker_encoder','codec_encoder','reference_encoder');
    $('firstUse').hidden = needed.every(name => keys.some(url => url.endsWith('/'+name+'.onnx')));
  } catch {}
}
window.addEventListener('pagehide',() => {
  release();
  if (busy) setBusy(false);
});
boot().catch(e => problem('Không thể mở dữ liệu trên thiết bị này. Hãy thử tải lại trang.'));
