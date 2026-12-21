// Run locally after installing Playwright: npx playwright test e2e/mobile-score.spec.mjs
// The test intentionally fails when the browser engine silently ignores 390 px.
import { test, expect } from '@playwright/test';

const matchId = 'd19ed234-bc65-445b-b635-b108dd0aea33';
for (const [code, prefix, home, away] of [
  ['fr', '', 'Domicile', 'Extérieur'],
  ['fa', '/fa', 'میزبان', 'میهمان'],
]) {
  test(`score form is usable at 390px in ${code}`, async ({ browser }) => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    const page = await context.newPage();
    await page.goto(`http://127.0.0.1:8012${prefix}/dashboard/matches/${matchId}/score/`);
    const measurement = await page.evaluate(() => ({
      url: location.href, language: document.documentElement.lang,
      innerWidth, clientWidth: document.documentElement.clientWidth,
      scrollWidth: document.documentElement.scrollWidth,
      columns: getComputedStyle(document.querySelector('.score-grid')).gridTemplateColumns,
    }));
    expect(measurement.innerWidth).toBe(390);
    expect(measurement.scrollWidth).toBeLessThanOrEqual(measurement.clientWidth + 1);
    await expect(page.getByLabel(new RegExp(home))).toHaveCount(5);
    await expect(page.getByLabel(new RegExp(away))).toHaveCount(5);
    await expect(page.getByRole('button')).toBeVisible();
    await context.close();
  });
}
