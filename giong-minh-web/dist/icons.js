const paths = {
  studio: 'M3 10v4 M7.5 6v12 M12 3v18 M16.5 7v10 M21 10v4',
  wave: 'M2 10v4 M6 7v10 M10 3v18 M14 5v14 M18 8v8 M22 11v2',
  history: 'M3 5v5h5 M3.2 10A9 9 0 1 1 5 18 M12 7.4v5l3.5 2',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 0 1 5.8-1c1.1 3-2.8 3.4-2.8 5.5 M12 17h.01',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 11v5 M12 7.5v.1',
  type: 'M3 8V5h18v3 M12 5v14 M8.5 19h7',
  wand: 'M3 18 14.5 6.5l3 3L6 21a1 1 0 0 1-1.4 0L3 19.4a1 1 0 0 1 0-1.4 M11 10l3 3 M6 3v5M3.5 5.5h5M19 14v6M16 17h6M20 2v3M18.5 3.5h3',
  file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M8 12h8M8 16h6',
  trash: 'M3 6h18 M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2 M5.5 6l.9 13a2 2 0 0 0 2 2h7.2a2 2 0 0 0 2-2l.9-13 M10 10v7 M14 10v7',
  speed: 'M3.5 18a10 10 0 1 1 17 0Z M12 14l4-5 M6 13h.1 M8 9h.1 M12 7h.1 M18 13h.1',
  voice: 'M13.5 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M2 21v-1a6 6 0 0 1 6-6h3a6 6 0 0 1 6 6v1 M17 6a4 4 0 0 1 0 5 M20 3a8 8 0 0 1 0 11',
  check: 'm4 12 5 5L20 6',
  mic: 'M8 6a4 4 0 0 1 8 0v6a4 4 0 0 1-8 0z M4.5 11a7.5 7.5 0 1 0 15 0 M12 18.5V22 M9 22h6',
  upload: 'M12 16V3 M6.5 8.5 12 3l5.5 5.5 M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  download: 'M12 3v13 M6.5 10.5 12 16l5.5-5.5 M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  search: 'M18.5 10.5a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M16.5 16.5 22 22',
  headphones: 'M3 14v-2a9 9 0 0 1 18 0v2 M3 13h4a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H6a3 3 0 0 1-3-3z M21 13h-4a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h1a3 3 0 0 0 3-3z',
  down: 'm6 9 6 6 6-6',
  stop: 'M6 5h12a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z',
  play: 'M6.5 4.8a1.2 1.2 0 0 1 1.8-1.05l12 7.2a1.2 1.2 0 0 1 0 2.1l-12 7.2a1.2 1.2 0 0 1-1.8-1.05z',
  pause: 'M6 4h3.5v16H6zM14.5 4H18v16h-3.5z',
  volume: 'M3 9h4l5-4v14l-5-4H3z M16 9a4.3 4.3 0 0 1 0 6 M19 5.5a9 9 0 0 1 0 13',
  mute: 'M3 9h4l5-4v14l-5-4H3z M16 9l6 6 M16 15l6-6',
  lock: 'M7 10V7a5 5 0 0 1 10 0v3 M6 10h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z M12 15v2',
  x:'M6 6l12 12M6 18 18 6',
  edit:'M4 16 16 4a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14 6l4 4',
  retry:'M4 5v5h5 M4 10a8 8 0 1 1 .6 6',
};

export function icon(key) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', 'icon icon-' + key);
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', paths[key]);
  svg.append(path);
  return svg;
}

export const $ = id => document.getElementById(id);
export function label(button, key, text) {
  button.replaceChildren(icon(key), ...(text ? [text] : []));
}
document.querySelectorAll('[data-i]').forEach(el => el.replaceWith(icon(el.dataset.i)));
