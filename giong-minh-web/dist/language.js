const digits = 'không một hai ba bốn năm sáu bảy tám chín'.split(' ');
const groups = ['', 'nghìn', 'triệu', 'tỷ'];
function decimal(s) { return [...s].map(d => digits[Number(d)]).join(' '); }

function number(s) {
  if (s.length > 12 || s.startsWith('0')) return decimal(s);
  const value = Number(s);
  const parts = [];
  for (let j = groups.length - 1; j >= 0; j--) {
    const group = Math.floor(value / 1000 ** j) % 1000;
    if (!group) continue;
    const h = Math.floor(group / 100), t = Math.floor(group / 10) % 10, u = group % 10;
    if (h || parts.length) parts.push(digits[h], 'trăm');
    if (t > 1) parts.push(digits[t], 'mươi');
    else if (t === 1) parts.push('mười');
    else if ((h || parts.length) && u) parts.push('lẻ');
    if (u) parts.push(t > 1 && u === 1 ? 'mốt' : t && u === 5 ? 'lăm' : digits[u]);
    if (j) parts.push(groups[j]);
  }
  return parts.join(' ');
}

function normalize(s) {
  return s.normalize('NFC').toLowerCase()
    .replace(/(\d{1,2})\/(\d{1,2})\/(\d{4})\b/g, (_, d, m, y) => ' '+(+d)+' tháng '+(+m)+' năm '+y)
    .replace(/(\d{1,2}):(\d{2})\b/g, (_, h, m) => (+h)+' giờ '+(+m ? (+m)+' phút' : ''))
    .replace(/\b\d{1,3}(?:\.\d{3})+\b/g, x => x.replaceAll('.', ''))
    .replace(/(\d+),(\d+)/g, (_, integer, part) => number(integer)+' phẩy '+decimal(part))
    .replace(/m[²2](?!\p{L})/gu, ' mét vuông ').replace(/km\b/g, ' ki lô mét ')
    .replace(/\d+/g, d => ' '+number(d)+' ').replace(/%/g, ' phần trăm ').replace(/[₫]/g,' đồng ')
    .replace(/[&+]/g, ' và ').replace(/[;:–—-]+/g, ',').replace(/…/g, '.');
}

export function phrases(text, lexicon) {
  const lines = [];
  for (const paragraph of normalize(text).split(/[\r\n]+/)) {
    let phrase = '', words = 0;
    function finish(punctuation = '.') {
      if (!words) return;
      lines.push({phones:phrase.replace(/[, ]+$/,'') + punctuation, gap:punctuation === ',' ? 0.13 : 0.25});
      phrase = ''; words = 0;
    }
    for (const token of paragraph.match(/[\p{L}\p{M}]+|[,.!?]/gu) || []) {
      if (/[.?!]/.test(token)) { finish(token); continue; }
      if (token === ',') {
        if (words >= 14) finish(',');
        else if (words && !phrase.endsWith(',')) phrase += ',';
        continue;
      }
      const phones = Object.hasOwn(lexicon, token) ? lexicon[token] :
        [...token].map(c => lexicon[c]).filter(Boolean).join(' ');
      if (!phones) continue;
      if (phones.length > 135) throw new Error('Hãy viết ngắn hơn hoặc tách từ quá dài thành nhiều phần.');
      if (words >= 25 || phrase.length + phones.length > 135) finish(',');
      phrase += (words ? ' ' : '') + phones;
      words++;
    }
    finish();
    if (lines.length) lines[lines.length - 1].gap = 0.42;
  }
  if (!lines.length) throw new Error('Hãy nhập một câu tiếng Việt để đọc.');
  if (lines.length > 110) throw new Error('Văn bản có quá nhiều câu ngắn. Hãy chia thành hai lần đọc.');
  return lines;
}
