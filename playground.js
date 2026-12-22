/* Playground shim: lets the static site run without the local server.
   Serves the graph, map and chapter data from data/*.json and answers the
   Ask box with a keyword search over titles, guests and chapter headings. */
(() => {
  const real = window.fetch.bind(window);
  const root = new URL('.', document.currentScript.src).href;
  let data = null;
  const load = () => data ||= Promise.all(['graph', 'map', 'chapters'].map(n =>
    real(root + 'data/' + n + '.json').then(r => r.json()))).then(([graph, map, chap]) => ({ graph, map, chap }));
  const json = o => new Response(JSON.stringify(o), { headers: { 'Content-Type': 'application/json' } });
  const STOP = new Set('the and for with that this what how does why are can you your about from into when who which would could should have has had not but all any use using get make way ways best good'.split(' '));
  const stem = w => w.replace(/(ing|ed|es|s)$/, '');
  const toks = t => (t.toLowerCase().match(/[a-z]{3,}/g) || []).filter(w => !STOP.has(w)).map(stem);
  const secs = t => (t || '0:0:0').split(':').reduce((a, x) => a * 60 + (+x || 0), 0);
  let index = null;
  const build = d => index ||= (() => {
    const out = [];
    d.graph.nodes.filter(n => n.type === 'episode').forEach(e => {
      out.push({ e, ts: '00:00:00', text: e.title, t: new Set(toks(e.title + ' ' + e.guest)), w: 1 });
      (d.chap[e.episode] || []).forEach(c => out.push({ e, ts: c.ts, text: c.title, t: new Set(toks(c.title + ' ' + e.title)), w: 1.1 }));
    });
    return out;
  })();
  window.fetch = async (input, init) => {
    const u = new URL(typeof input === 'string' ? input : input.url, location.href);
    const i = u.pathname.indexOf('/api/');
    if (i < 0) return real(input, init);
    const route = u.pathname.slice(i), d = await load();
    if (route === '/api/graph') return json(d.graph);
    if (route === '/api/map') return json(d.map);
    if (route === '/api/episode') { const id = u.searchParams.get('id'); return json({ episode: id, chapters: d.chap[id] || [] }); }
    if (route === '/api/ask') {
      const q = u.searchParams.get('q') || '', qt = [...new Set(toks(q))];
      const need = Math.max(1, Math.ceil(qt.length / 2));
      const hits = build(d).map(it => { const m = qt.filter(w => it.t.has(w)).length; return { it, m, s: m / (qt.length || 1) * it.w }; })
        .filter(x => x.m >= need).sort((a, b) => b.s - a.s).slice(0, 20)
        .map(({ it, s }) => ({ episode: it.e.episode, guest: it.e.guest, title: it.e.title, timestamp: it.ts,
          score: +(0.3 + 0.65 * Math.min(1, s)).toFixed(3), text: it.ts === '00:00:00' ? it.e.title : 'Chapter: ' + it.text,
          link: it.e.youtube + (it.e.youtube.includes('?') ? '&' : '?') + 't=' + secs(it.ts) + 's' }));
      return json({ query: q, hits, points: [], cues: [] });
    }
    return real(input, init);
  };
  document.addEventListener('DOMContentLoaded', () => {
    const h = document.getElementById('hints');
    if (h) h.insertAdjacentHTML('afterend', '<p class="order" style="margin-top:14px">Playground: this page searches episode titles, guests and headings. For full search by meaning, run the Atlas on your own machine (see the README).</p>');
    const f = document.querySelector('footer .wrap span:last-child');
    // Must stay in step with the counters build_site.py adds to this page.
    if (f) f.textContent = 'Playground edition. The full app runs locally. Visits to this page are counted by Cloudflare Web Analytics and Umami.';
  });
})();
