// Render one personalised card's phone layout at 400px and capture its two text panels at 3x
// (= 2x of the 600px paste card). Usage: node render_panels.js <filled.html> <outdir>
// Writes text_1.png and text_2.png (unpadded) and prints the section geometry as JSON.
const { chromium } = require('playwright');
const [file, outdir] = process.argv.slice(2);
const T = v => Math.ceil(v * 1.5 - 1e-6) / 1.5;   // round up to a whole pixel at 600px
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 400, height: 1600 }, deviceScaleFactor: 3 });
  await p.goto('file://' + file, { waitUntil: 'networkidle' });
  const g = await p.evaluate((src) => {
    const T = eval(src);
    const set = (img, w, h) => { img.style.setProperty('width', w + 'px', 'important'); img.style.setProperty('height', h + 'px', 'important'); img.style.setProperty('max-width', 'none', 'important'); };
    const vis = [...document.querySelectorAll('img')].filter(i => i.offsetParent);
    const by = n => vis.find(i => i.src.endsWith(n));
    document.querySelector('table.card').style.setProperty('width', '400px', 'important');
    for (const td of document.querySelectorAll('td.col-l')) td.style.setProperty('width', (110 / 1.5) + 'px', 'important');
    for (const td of document.querySelectorAll('td.col-r')) td.style.setProperty('width', (95 / 1.5) + 'px', 'important');
    set(by('m_top.gif'), 400, 121 / 1.5); set(by('m_centre.gif'), 400, 91 / 1.5); set(by('m_bottom_v2.gif'), 400, 117 / 1.5);
    // The vines are drawn separately in the paste card; shrink them so the text alone sets each section's height.
    for (const n of ['m_upper_left.gif', 'm_upper_right.gif', 'm_lower_left_v2.gif', 'm_lower_right_v2.gif']) set(by(n), 10, 1);
    for (const i of vis) if (i.src.endsWith('.png')) { const r = i.getBoundingClientRect(); set(i, T(r.width), T(r.height)); }
    // Keep long signature lines clear of the panel edges (and the vines beside them): they wrap
    // earlier instead of running edge to edge.
    document.getElementById('teamOnCard').closest('p').style.setProperty('padding', '0 10px', 'important');
    const c1 = document.querySelector('td.c1');
    c1.style.setProperty('height', T(c1.getBoundingClientRect().height) + 'px', 'important');
    const c2 = [...document.querySelectorAll('td.c2')];
    const box = e => { const r = e.getBoundingClientRect(); return { y: r.y, h: r.height }; };
    return { c1: box(c1), s2top: c2[0].getBoundingClientRect().y, ctaY: by('group_48098421.png').closest('td').getBoundingClientRect().y };
  }, T.toString());
  const x = 110 / 1.5, w = 395 / 1.5;
  await p.screenshot({ path: outdir + '/text_1.png', clip: { x, y: g.c1.y, width: w, height: g.c1.h } });
  await p.screenshot({ path: outdir + '/text_2.png', clip: { x, y: g.s2top, width: w, height: g.ctaY - g.s2top } });
  console.log(JSON.stringify(g));
  await b.close();
})();
