import { expect, test } from '@playwright/test';

for (const [scenario, result] of [
  ['Missing acknowledgment', 'Rollout paused'],
  ['Healthy update', 'Rollout complete'],
]) {
  test(scenario, async ({ page }) => {
    await page.goto('/');
    const target = page.getByRole('row', { name: /pico-02/ });
    const targetVersion = await target.getByRole('cell').nth(1).innerText();
    await page.getByLabel('Simulation scenario').selectOption({ label: scenario });
    const start = page.getByRole('button', { name: 'Start rollout' });
    await expect(start).toBeInViewport();
    await start.click();
    await expect(page.getByRole('heading', { name: result })).toBeVisible({ timeout: 10_000 });
    if (scenario === 'Missing acknowledgment') {
      await expect(page.getByText('Canary did not confirm the requested version.')).toBeVisible();
      await expect(target.getByRole('cell').nth(1)).toHaveText(targetVersion);
    } else {
      await expect(target.getByRole('cell').nth(1)).not.toHaveText(targetVersion);
      await page.getByText('pico-01 · Measurement').click();
      const details = page.locator('details').filter({ hasText: 'pico-01 · Measurement' });
      await expect(details.locator('pre')).toContainText('"scheduled": 20');
    }
    await expect(page.getByRole('row', { name: /pico-03/ })).toContainText('v1');
    await page.reload();
    await expect(page.getByRole('heading', { name: result })).toBeVisible({ timeout: 10_000 });
  });
}

test('regression can be investigated and rolled back with the model unavailable', async ({ page }) => {
  await page.route('**/api/rollouts/*/investigate', route => route.fulfill({
    json: { status: 'unavailable', summary: 'The canary exceeded the deadline-miss limit.', report: null },
  }));
  await page.goto('/');
  const canary = page.getByRole('row', { name: /pico-01/ }).getByRole('cell').nth(1);
  const prior = await canary.innerText();
  await page.getByLabel('Simulation scenario').selectOption('regression');
  await page.getByRole('button', { name: 'Start rollout' }).click();
  await expect(page.getByRole('heading', { name: 'Rollout paused' })).toBeVisible();
  await expect(canary).not.toHaveText(prior);
  await page.getByRole('button', { name: 'Investigate incident' }).click();
  await expect(page.getByText('Local model unavailable.')).toBeVisible();
  await page.getByRole('button', { name: 'Approve canary rollback' }).click();
  await expect(page.getByRole('heading', { name: 'Recovery verified' })).toBeVisible();
  await expect(canary).toHaveText(prior);
  await expect(page.locator('#evidence-title + ul summary').filter({ hasText: 'Recovery measurement' })).toHaveCount(2);
});
