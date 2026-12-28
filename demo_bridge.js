/* Between the page of the release and Python in the worker. The page asks /api/... as always; here the question goes to the worker and not to a server. */
(() => {
  const real = window.fetch.bind(window), tab = window.open.bind(window), here = new URL('./', document.baseURI).href, waiting = new Map(), REPO = 'https://github.com/agdanish/aushank';
  let n = 0, worker, broken = '';
  const bar = () => document.getElementById('demostate');
  let last = ['Loading', false];
  const state = (t, bad) => { last = [t, bad]; const b = bar(); if (b) { b.textContent = t; b.classList.toggle('bad', !!bad); b.hidden = !t; } };
  const fail = why => {
    broken = why; document.documentElement.classList.add('demo-bad'); console.error('demo:', why);
    state('This browser could not start the demo. Use a current Chrome, Edge, Firefox or Safari, or run the release on your computer.', true);
    for (const w of waiting.values()) w.no(Error(why)); waiting.clear();
  };
  const begin = () => {
    try {
      if (typeof WebAssembly !== 'object') throw Error('no WebAssembly');
      worker = new Worker(new URL('demo_worker.mjs', here), { type: 'module' });
    } catch (e) { return setTimeout(() => fail(String(e.message || e))); }
    worker.onerror = e => fail(e.message || 'the worker did not load');
    worker.onmessage = ({ data: d }) => {
      if (d.failed) return fail(d.failed);
      if (d.stage) { return state(d.stage > 4 ? 'Step 5 of 5: Checking the samples.' : `Step ${d.stage} of 5: ${d.text}. The first visit loads about 22 MB.`); }
      const w = waiting.get(d.id); waiting.delete(d.id); state(''); document.documentElement.classList.remove('demo-wait');
      if (w) d.error ? (console.error('demo:', d.error), w.no(Error(d.error))) : w.yes(d.out);
    };
  };
  const ask = async (method, path, body) => {
    if (broken) throw Error(broken);
    const raw = body === undefined || body === null ? null : await new Response(body).arrayBuffer();
    return new Promise((yes, no) => { waiting.set(++n, { yes, no }); worker.postMessage({ id: n, method, path, body: raw }, raw ? [raw] : []); });
  };
  const bytes = s => Uint8Array.from(s, c => c.charCodeAt(0));
  const pictures = t => t.replaceAll('"/samples/', '"samples/').replaceAll('"/lab/', '"samples/lab/');          // the pictures are plain files beside this page
  window.fetch = async (url, o = {}) => {
    const u = typeof url === 'string' ? url : url.url;
    if (!/^\/(api|evidence|slip)\//.test(u)) return real(url, o);
    const a = await ask((o.method || 'GET').toUpperCase(), u, o.body), json = (a.headers['Content-Type'] || '').includes('json');
    const b = bytes(a.body);
    return new Response(json ? pictures(new TextDecoder().decode(b)) : b, { status: a.status, headers: { 'Content-Type': a.headers['Content-Type'] || '' } });
  };
  // Evidence records, return slips and the CSV: the app makes them, this tab shows them.
  document.addEventListener('click', async e => {
    const l = e.target.closest && e.target.closest('a[href]'), path = l && l.getAttribute('href');
    if (!path || !/^\/(evidence|slip)\/|^\/api\/record\.csv/.test(path)) return;
    e.preventDefault();
    const save = l.hasAttribute('download'), w = save ? null : tab('about:blank', '_blank');
    try {
      const a = await ask('GET', path), kind = a.headers['Content-Type'];
      let text = new TextDecoder().decode(bytes(a.body));
      if (save) {
        const url = URL.createObjectURL(new Blob([bytes(a.body)], { type: kind })), x = document.createElement('a');
        x.href = url; x.download = (/filename="([^"]+)"/.exec(a.headers['Content-Disposition'] || '') || [, 'aushank'])[1]; x.click();
        return setTimeout(() => URL.revokeObjectURL(url), 60000);
      }
      for (const m of new Set([...text.matchAll(/href="(\/evidence\/[\w-]+\.json)"( download)?/g)].map(m => m[1]))) {          // the JSON goes into the page itself: the new tab has no Python
        const j = await ask('GET', m), name = (/filename="([^"]+)"/.exec(j.headers['Content-Disposition'] || '') || [, 'aushank-evidence.json'])[1];
        text = text.replace(new RegExp(`href="${m.replaceAll('/', '\\/').replaceAll('.', '\\.')}" download`), () => `href="data:application/json;base64,${btoa(j.body)}" download="${name}"`);
      }
      text = text.replaceAll('="/favicon', `="${here}favicon`).replaceAll('="/apple', `="${here}apple`).replaceAll('/assets/', `${here}assets/`)
        .replace(/(<body[^>]*>|<\/style>(?![\s\S]*<body))/, m => `${m}<p style="font:13px/1.4 system-ui,sans-serif;background:#edf1ff;color:#15223e;margin:0;padding:8px 14px">Recorded Patram Demonstration, Included Samples Only. Made in your browser from an invented bill.</p>`);
      const url = URL.createObjectURL(new Blob([text], { type: kind }));
      if (w) w.location.replace(url); else location.assign(url);
    } catch (x) { if (w) w.close(); alert('This record could not be made: ' + x.message); }
  }, true);
  document.addEventListener('DOMContentLoaded', () => {
    const b = document.createElement('aside'); b.id = 'demobar'; b.setAttribute('aria-label', 'About this demo');
    b.innerHTML = `<b>Recorded Patram Demonstration, Included Samples Only.</b> <span>The rules run in your browser; the readings are stored replies of Patram 1.5. To read your own bill, <a href="${REPO}" target="_blank" rel="noopener">run the release</a>. Answers live in this tab only: a reload starts again.</span> <span id="demostate" role="status">Loading</span>`;
    document.body.prepend(b); state(...last);
    const size = () => document.documentElement.style.setProperty('--bar', b.offsetHeight + 'px'); size(); new ResizeObserver(size).observe(b);
  });
  document.documentElement.classList.add('demo-wait');
  begin();
})();
