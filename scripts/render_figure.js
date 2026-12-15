#!/usr/bin/env node
// 図解のJSONから透過PNGを作る（960x760）
// 使い方: node scripts/render_figure.js figures/step.json [work/step.png]
// JSON例: { "template": "steps", "title": "...", "items": ["...", "..."] }
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
(async () => {
  const spec = process.argv[2];
  if (!spec) { console.error('図解のJSONを指定してね'); process.exit(1); }
  const data = JSON.parse(fs.readFileSync(spec, 'utf8'));
  const out = process.argv[3] || path.join('work', path.basename(spec, '.json') + '.png');
  const tpl = path.resolve(__dirname, '..', 'templates', 'figures', `${data.template}.html`);
  if (!fs.existsSync(tpl)) { console.error(`テンプレートがないよ: ${tpl}`); process.exit(1); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 960, height: 760 } });
  await page.addInitScript(d => { window.DATA = d; }, data);
  await page.goto('file://' + tpl);
  await page.evaluate(() => document.fonts.ready);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await page.screenshot({ path: out, omitBackground: true });
  await browser.close();
  console.log(`✅ 図解PNG: ${out}`);
})();
