const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require('./playwright.cjs');

async function main() {
  const [base, output, source, translated] = process.argv.slice(2);
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1080, height: 740 }, reducedMotion: 'reduce' });
    const capture = name => page.screenshot({ path: path.join(output, name + '.png') });
    await page.goto(base);
    await page.locator('#startupSplash').waitFor({ state: 'hidden' });
    const open = page.getByRole('button', { name: /Reading-study.pdf/ }).first();
    await open.waitFor();
    await capture('library');
    const reply = page.waitForResponse(r => /\/api\/document\/[a-f0-9]+$/.test(r.url()));
    await open.click();
    const response = await reply;
    let observation;
    if (response.status() === 503) {
      await page.locator('#notice').waitFor();
      const message = await page.locator('#noticeText').innerText();
      assert.equal(message, '双语阅读已关闭');
      assert.equal(await page.locator('.sentence').count(), 0);
      observation = { state: 'off', message };
    } else {
      assert.equal(response.status(), 200);
      const sentence = page.locator('.sentence').first();
      await sentence.waitFor();
      const read = () => sentence.innerText().then(value => value.trim());
      observation = { state: 'on', translated: await read() };
      assert.equal(observation.translated, translated);
      await capture('translated');
      await sentence.click();
      observation.source = await read();
      assert.equal(observation.source, source);
      await capture('original');
      await sentence.click();
      observation.restored = await read();
      assert.equal(observation.restored, translated);
      await capture('restored');
    }
    await fs.writeFile(path.join(output, 'reader.json'), JSON.stringify(observation));
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
