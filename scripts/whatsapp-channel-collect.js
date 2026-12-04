// whatsapp-channel-collect.js — run INSIDE web.whatsapp.com with one channel open, through
// Claude in Chrome's javascript_tool (docs/adr/0012). READ-ONLY: it scrolls the open channel's
// message pane and reads rendered text. It clicks nothing, sends nothing, reacts to nothing.
//
// It reads ONLY `#main` (the open conversation pane), never the chat list: a page-wide text
// read (get_page_text) also returns the operator's personal chats (measured 2026-12-04).
//
// The pane is virtualized: a row's text exists only while it is rendered, and the channel opens
// at the first unread post, not the newest. So the collector scrolls DOWN in half-viewport steps,
// keeps the longest text seen per data-id, and dates each post from the day separator above it
// in DOM order. One call runs at most ~33 s (the tool times out at 45 s); state lives on
// window.__waChan, so call it again until `done` is true. Reload the page to reset.
//
// Inject this file's text verbatim, then evaluate:  await __waCollect(7)
// Returns {done, header, total, posts:[{date, text}]} for the last DAYS days (incl. today);
// posts with no text (media only) come back with text "".
window.__waCollect = async function (DAYS) {
  const main = document.querySelector('#main');
  if (!main) return { error: 'no open conversation (#main missing)' };
  const header = (main.querySelector('header')?.innerText || '').split('\n')[0].trim();
  const sc = [...main.querySelectorAll('div')].find(
    (d) => d.scrollHeight > d.clientHeight + 50 && getComputedStyle(d).overflowY !== 'visible',
  );
  if (!sc) return { error: 'no scroll container in #main', header };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const dayRe = /^(Today|Yesterday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|\d{1,2}\/\d{1,2}\/\d{4})$/;
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const wd = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const toDate = (l) => {
    if (l === 'Today') return new Date(today);
    const d = new Date(today);
    if (l === 'Yesterday') { d.setDate(d.getDate() - 1); return d; }
    const i = wd.indexOf(l);
    if (i >= 0) { d.setDate(d.getDate() - ((today.getDay() - i + 7) % 7 || 7)); return d; }
    const [m, dd, y] = l.split('/').map(Number); // en-US locale separators (M/D/YYYY)
    return new Date(y, m - 1, dd);
  };
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const cutoff = new Date(today);
  cutoff.setDate(cutoff.getDate() - DAYS);
  if (!window.__waChan || window.__waChan.header !== header)
    window.__waChan = { header, posts: new Map(), done: false, stuck: 0, phase: 'up' };
  const S = window.__waChan;
  const t0 = Date.now();
  // Phase 'up': scroll back until a day separator older than the window is rendered (or the top).
  while (Date.now() - t0 < 33000 && S.phase === 'up') {
    const older = [...main.querySelectorAll('span,div')].some(
      (e) => e.children.length === 0 && dayRe.test(e.textContent.trim()) && toDate(e.textContent.trim()) < cutoff,
    );
    const prev = sc.scrollTop;
    if (older || prev === 0) { S.phase = 'down'; break; }
    sc.scrollTop = Math.max(0, prev - sc.clientHeight * 0.8);
    await sleep(1000);
  }
  // Phase 'down': collect every rendered post on the way to the newest one.
  while (Date.now() - t0 < 33000 && S.phase === 'down' && !S.done) {
    const rows = [...main.querySelectorAll('[role="row"]')];
    const labs = [...main.querySelectorAll('span,div')].filter(
      (e) => e.children.length === 0 && dayRe.test(e.textContent.trim()),
    );
    const nodes = [...rows.map((e) => ({ k: 'r', e })), ...labs.map((e) => ({ k: 'l', e }))].sort((a, b) =>
      a.e === b.e ? 0 : a.e.compareDocumentPosition(b.e) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1,
    );
    let cur = null;
    for (const n of nodes) {
      if (n.k === 'l') { cur = toDate(n.e.textContent.trim()); continue; }
      const id = n.e.querySelector('[data-id]')?.getAttribute('data-id');
      if (!id || !cur) continue;
      const txt = n.e.innerText.trim();
      const p = S.posts.get(id) || { date: iso(cur), text: '' };
      if (txt.length > p.text.length) p.text = txt.slice(0, 3000);
      S.posts.set(id, p);
    }
    const prev = sc.scrollTop;
    sc.scrollTop = prev + sc.clientHeight * 0.5;
    await sleep(1000);
    if (Math.abs(sc.scrollTop - prev) < 2) { if (++S.stuck >= 3) S.done = true; } else S.stuck = 0;
  }
  const posts = [...S.posts.values()].filter((p) => p.date >= iso(cutoff));
  return { done: S.done, header, total: posts.length, posts: S.done ? posts : [] };
};
'__waCollect loaded';
