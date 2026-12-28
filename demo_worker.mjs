// Holds Python. One request after the other, as the app answers them.
import { loadPyodide } from './py/pyodide.mjs';
const say = (stage, text) => postMessage({ stage, text });
const ready = (async () => {
  say(1, 'Loading Python');
  const py = await loadPyodide({ indexURL: new URL('./py/', import.meta.url).href });
  say(2, 'Loading numpy');
  await py.loadPackage(new URL('./py/numpy-2.6.0rc1-cp314-cp314-pyemscripten_2026_0_wasm32.whl', import.meta.url).href, { messageCallback() {}, errorCallback(m) { console.warn(m); } });
  say(3, 'Loading the app and the lists');
  const r = await fetch(new URL('./app.zip', import.meta.url));
  if (!r.ok) throw Error('app.zip: ' + r.status);
  py.unpackArchive(await r.arrayBuffer(), 'zip', { extractDir: '/aushank' });
  await Promise.all(["samples/carbon.jpg", "samples/dots.jpg", "samples/folded.jpg", "samples/issue.jpg", "samples/long.jpg", "samples/memo.jpg", "samples/photo.jpg", "samples/lab/blurred.jpg", "samples/lab/both-wrong.jpg", "samples/lab/clean.jpg", "samples/lab/line-lost.jpg", "samples/lab/look-alike.jpg", "samples/lab/missed.jpg", "samples/lab/no-batch-column.jpg", "samples/lab/no-row.jpg", "samples/lab/ocr-right.jpg", "samples/lab/patram-right.jpg", "samples/lab/two_bills.jpg"].map(async f => {          // the same files the page shows, for their fingerprints in the evidence record
    const x = await fetch(new URL('./' + f, import.meta.url));
    if (!x.ok) throw Error(f + ': ' + x.status);
    py.FS.writeFile('/aushank/app/' + f, new Uint8Array(await x.arrayBuffer()));
  }));
  say(4, 'Starting the app');
  py.runPython('import sys; sys.path.insert(0, "/aushank")\nimport demo_host');
  return py.pyimport('demo_host');
})();
ready.then(() => say(5, 'Ready'), e => postMessage({ failed: String(e && e.message || e).slice(-600) }));
let last = ready.catch(() => 0);
onmessage = ({ data: { id, method, path, body } }) => {
  last = last.then(async () => {
    try {
      const host = await ready, b = body && new Uint8Array(body);
      const out = JSON.parse(b && b.length ? host.call(method, path, host.bytes_of(b)) : host.call(method, path));
      postMessage({ id, out });
    } catch (e) { postMessage({ id, error: String(e && e.message || e).slice(-600) }); }
  });
};
