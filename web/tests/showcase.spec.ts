import { expect, test } from '@playwright/test';

test('visitor completes a simulated release and opens cited evidence', async ({ page }) => {
  const external: string[] = [];
  await page.route('**/api/**', route => {
    external.push(route.request().url());
    return route.abort();
  });
  await page.goto('/project.html');
  await expect(page.getByText('Simulation replay', { exact: true })).toBeVisible();
  const start = page.getByRole('button', { name: 'Run simulated rollout' });
  await expect(start).toBeInViewport();
  await start.press('Enter');
  await page.getByRole('button', { name: 'Review canary results' }).press('Enter');
  await expect(page.getByText('40% · 8 of 20')).toBeVisible();
  await page.getByRole('button', { name: 'Open saved investigation' }).press('Enter');
  await page.getByRole('button', { name: /Candidate measurement/ }).press('Enter');
  await expect(page.getByText(/"late": 8/)).toBeVisible();
  await page.getByRole('button', { name: 'Approve simulated rollback' }).press('Enter');
  await expect(page.getByRole('heading', { name: 'Recovery verified', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /Recovery measurement/ })).toBeVisible();
  await page.getByRole('button', { name: 'Replay from start' }).press('Enter');
  await expect(page.getByRole('button', { name: 'Run simulated rollout' })).toBeVisible();
  expect(external).toEqual([]);
});

test('live operations view charts the measured pause and verified recovery', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Simulation scenario').selectOption('regression');
  await page.getByRole('button', { name: 'Start rollout' }).click();
  await expect(page.getByRole('heading', { name: 'Rollout paused' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Incident timeline' })).toBeVisible();
  await expect(page.getByText('40% · 8 of 20')).toBeVisible();
  await page.getByRole('button', { name: 'Approve canary rollback' }).click();
  await expect(page.getByRole('heading', { name: 'Recovery verified' })).toBeVisible();
  await expect(page.getByRole('button', { name: /Recovery measurement/ })).toBeVisible();
});

test('mobile replay fits the viewport and can start by keyboard', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/project.html#demo');
  const start = page.getByRole('button', { name: 'Run simulated rollout' });
  await expect(start).toBeInViewport();
  await start.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Canary updated' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});
