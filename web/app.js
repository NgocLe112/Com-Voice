import { $, icon, label } from './icons.js';
import { setupCapture } from './record.js';
import { setupPlayer, clock } from './player.js';

const text = $('text'), submit = $('create');
let voice, job, latest, revision, toastTimer;
let syncNumber = 0;
const player = setupPlayer(notify);
function notify(message, error=false) {
  const box = $('toast');
  box.textContent = message;
  box.classList.toggle('error',error);
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, error ? 6000 : 3300);
}
async function api(path, method='GET', body) {
  const headers = {'X-Giong-Minh':'1'};
  if (body && !(body instanceof Blob)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch('/api/' + path, {method, headers, body, signal:AbortSignal.timeout(15000)});
  } catch {
    const e = new Error('Mất kết nối với ứng dụng. Hãy mở lại Mo Ung Dung.cmd rồi tải lại trang.');
    e.offline = true;
    throw e;
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof result.detail === 'string' ? result.detail : 'Không thực hiện được. Hãy kiểm tra dữ liệu và thử lại.');
  }
  return result;
}
function report(e) { notify(e.message,true); }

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
  $('count').textContent = n.toLocaleString('vi-VN') + ' / 5.000';
  $('count').classList.toggle('error', n > 5000);
  text.setAttribute('aria-invalid', n > 5000 ? 'true' : 'false');
  return n;
}
text.oninput = count;

function toggleOptions(show) {
  $('manageVoice').hidden = !show;
  $('changeVoice').setAttribute('aria-expanded', String(show));
}
$('changeVoice').onclick = () => toggleOptions($('manageVoice').hidden);

function setVoice(item, items) {
  const choice = $('voiceChoice');
  choice.replaceChildren(...items.map(x => new Option(x.name, x.id, x.active, x.active)));
  $('choiceWrap').hidden = items.length < 2;
  if (voice?.version === item?.version) return;
  voice = item;
  $('newVoice').hidden = !!item;
  $('savedVoice').hidden = !item;
  $('savedName').textContent = item?.name || '';
  toggleOptions(false);
  player.setSample(item);
}
$('voiceChoice').onchange = async event => {
  player.stopAll();
  try {
    await api('voices/' + event.target.value + '/select', 'POST');
    await syncStudio();
  } catch (e) {
    event.target.value = voice?.id || '';
    report(e);
  }
};
setupCapture({
  isBusy: () => !!job,
  pause: player.stopAll,
  save: async (blob,name) => {
    await api('voices?name=' + encodeURIComponent(name),'POST',blob);
    await syncStudio();
    notify('Đã lưu mẫu. Lần sau bạn chỉ cần nhập văn bản.');
    $('capture').addEventListener('close', () => text.focus(), {once:true});
  }
});
$('deleteVoice').onclick = async () => {
  const selected = voice;
  if (!await question('Xóa giọng mẫu?', 'Mẫu “' + selected.name + '” sẽ bị xóa. Các bản đọc đã tạo vẫn được giữ lại.', 'Xóa mẫu',true)) return;
  try {
    player.stopAll();
    await api('voice?version=' + encodeURIComponent(selected.version),'DELETE');
    await syncStudio();
  } catch (e) { report(e); }
};

function displayOutput(entry) {
  player.setOutput(entry);
  $('player').hidden = !entry && !job;
  $('output').hidden = !entry || !!job;
}
function showPlayer() {
  if ($('player').getBoundingClientRect().bottom > innerHeight) {
    $('player').scrollIntoView({block:'nearest',behavior:'smooth'});
  }
}
async function showHistory() {
  const state = await api('studio');
  const list = $('entries');
  list.replaceChildren();
  if (!state.entries.length) {
    $('historyButton').hidden = true;
    $('history').close();
    return;
  }
  for (const entry of state.entries) {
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
    open.onclick = () => {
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
        await api('audio/' + entry.id,'DELETE');
        await syncStudio();
        await showHistory();
      } catch (e) { $('history').close(); report(e); }
    };
    row.append(open,remove);
    list.append(row);
  }
  if (!$('history').open) $('history').showModal();
}
$('historyButton').onclick = () => showHistory().catch(report);

function setJob(next) {
  job = next;
  const busy = !!next;
  for (const id of ['record','upload','uploadMore','recordMore','voiceChoice','deleteVoice','historyButton','create']) {
    $(id).disabled = busy;
  }
  text.readOnly = busy;
  $('player').hidden = !busy && !player.current();
  $('processing').hidden = !busy;
  $('output').hidden = busy || !player.current();
  $('stop').disabled = false;
  label(submit,'wave',busy ? 'Đang tạo…' : 'Tạo giọng đọc');
  if (busy) {
    showProgress(next);
    showPlayer();
    setTimeout(poll,350);
  } else player.redraw();
}
function showProgress(status) {
  $('phase').textContent = status.message;
  const bar = $('progress');
  if (status.total > 1 && status.done > 0) {
    bar.max = status.total;
    bar.value = status.done;
  } else bar.removeAttribute('value');
}
async function poll() {
  if (!job) return;
  try {
    const status = await api('job/' + job.id);
    if (status.state === 'running') {
      showProgress(status);
      setTimeout(poll,650);
      return;
    }
    if (status.state === 'success') {
      latest = status.entry.id;
      displayOutput(status.entry);
      $('historyButton').hidden = false;
    }
    setJob(null);
    if (status.state === 'success') showPlayer();
    else notify(status.message,status.state === 'error');
  } catch (e) { setJob(null); report(e); }
}
$('stop').onclick = async () => {
  if (!job) return;
  $('stop').disabled = true;
  try {
    await api('job/' + job.id,'DELETE');
  } catch (e) { $('stop').disabled = false; report(e); }
};
submit.onclick = async () => {
  if (job || submit.disabled) return;
  if (!voice) {
    $('upload').focus();
    return notify('Hãy tải giọng lên hoặc thu âm trước.');
  }
  if (!text.value.trim() || count() > 5000) {
    text.focus();
    return notify(text.value.trim() ? 'Mỗi lần đọc tối đa 5.000 ký tự.' : 'Hãy nhập văn bản cần đọc.');
  }
  player.stopAll();
  submit.disabled = true;
  try {
    setJob(await api('render','POST',{text:text.value, voice:voice.version}));
  } catch (e) { submit.disabled = false; report(e); updateStatus(); }
};
text.onkeydown = e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault();
    submit.click();
  }
};

async function syncStudio() {
  const current = ++syncNumber;
  const state = await api('studio?latest=true');
  if (current !== syncNumber || job) return;
  revision = state.revision;
  setVoice(state.voice, state.voices);
  const entry = state.entries[0];
  $('historyButton').hidden = !entry;
  if (latest !== entry?.id || !player.current()) {
    latest = entry?.id;
    if (!entry || !player.playing()) displayOutput(entry);
  }
  if (state.job) setJob(state.job);
}
async function updateStatus() {
  const status = $('privacy');
  let ready = false;
  try {
    const data = await api('status');
    ready = data.ready;
    if (ready && !job && data.revision !== revision && !document.querySelector('dialog[open]')) await syncStudio();
  } catch {}
  status.classList.toggle('error',!ready);
  status.querySelector('span').textContent = ready ? 'Giọng mẫu chỉ được lưu trên máy của bạn.' : 'Mất kết nối. Mở lại Giọng Mình rồi tải lại trang.';
}
count();
syncStudio().catch(report);
setInterval(updateStatus, 15000);
window.addEventListener('focus',updateStatus);
