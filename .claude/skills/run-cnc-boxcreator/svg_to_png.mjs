// Render an SVG the generator wrote to a PNG, to look at it.
//   node .claude/skills/run-cnc-boxcreator/svg_to_png.mjs <file.svg> <out.png> [width_px]
// The files are sized in inches (a 48 in wide sheet, 96 in per sheet down) with
// stroke-width 0.001 in, which Carbide Create wants and a browser draws as nothing.
// So the SVG is placed in the page inline and every stroke is redrawn 1.5 px wide;
// the file itself is not changed. A white sheet with a grey border shows the stock.
import { createRequire } from 'module';
import { readFileSync } from 'fs';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');   // the container's preinstalled Playwright

const [svgPath, outPath, widthArg] = process.argv.slice(2);
if (!svgPath || !outPath) { console.error('usage: svg_to_png.mjs <file.svg> <out.png> [width_px]'); process.exit(2); }
const width = Number(widthArg || 1600);
const svg = readFileSync(svgPath, 'utf8').replace(/^<\?xml[^>]*>\s*/, '');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width, height: 400 }, deviceScaleFactor: 1 });
await page.setContent(`<!DOCTYPE html><html><head><style>
  body { margin: 0; background: #fff; }
  svg { display: block; width: ${width}px; height: auto; outline: 1px solid #999; }
  svg * { vector-effect: non-scaling-stroke; stroke-width: 1.5px !important; }
</style></head><body>${svg}</body></html>`);
const box = await page.evaluate(() => {
  const s = document.querySelector('svg');
  if (!s) return null;
  const r = s.getBoundingClientRect();
  return { h: r.height, paths: s.querySelectorAll('path,rect,circle,line,polyline,polygon').length };
});
if (!box || !box.h) { console.error('no <svg> drawn from ' + svgPath); process.exit(1); }
await page.setViewportSize({ width, height: Math.ceil(box.h) });
await page.screenshot({ path: outPath });
console.log(`${width}x${Math.ceil(box.h)}, ${box.paths} shapes -> ${outPath}`);
await browser.close();
