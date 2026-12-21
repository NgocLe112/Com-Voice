// Each browser profile has an independent voice library. No account identifiers.
const memory = new Map();
let database;
const warn = () => {
  const el = document.getElementById('localNotice');
  el.textContent = 'Bộ nhớ trình duyệt không khả dụng hoặc đã đầy. Hãy tải bản đọc về trước khi đóng trang.';
  el.hidden = false;
};

export async function openLibrary() {
  try {
    database = await new Promise((resolve,reject) => {
      const request = indexedDB.open('giong-minh-web', 1);
      request.onupgradeneeded = () => {
        for (const store of ['meta','voices','history','audio']) request.result.createObjectStore(store);
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = request.onblocked = () => reject(request.error);
    });
    database.onversionchange = () => database.close();
  } catch { warn(); }
}

// Commit metadata and audio together or keep the pending changes in this tab.
export async function write(changes) {
  if (database) {
    try {
      await new Promise((resolve,reject) => {
        const tx = database.transaction([...new Set(changes.map(c => c[0]))], 'readwrite');
        tx.oncomplete = resolve;
        tx.onabort = tx.onerror = () => reject(tx.error);
        try {
          for (const [table, key, value] of changes) {
            const store = tx.objectStore(table);
            if (value === undefined) store.delete(key);
            else store.put(value,key);
          }
        } catch(e) { tx.abort(); reject(e); }
      });
      for (const [table,key] of changes) memory.get(table)?.delete(key);
      return;
    } catch { warn(); }
  }
  for (const [table,key,value] of changes) {
    if (!memory.has(table)) memory.set(table, new Map());
    memory.get(table).set(key, value);
  }
}

export async function read(table, key) {
  const overlay = memory.get(table);
  if (key !== undefined && overlay?.has(key)) return overlay.get(key);
  let result;
  if (database) {
    try {
      result = await new Promise((resolve,reject) => {
        const store = database.transaction(table).objectStore(table);
        const req = key === undefined ? store.getAll() : store.get(key);
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => reject(req.error);
      });
    } catch { warn(); }
  }
  if (key !== undefined) return result;
  const rows = new Map((result || []).map(row => [row.id, row]));
  for (const [key, row] of overlay || []) row ? rows.set(key,row) : rows.delete(key);
  return Array.from(rows.values()).sort((a,b) => b.created - a.created);
}
