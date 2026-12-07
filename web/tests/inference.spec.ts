import { expect, test } from '@playwright/test';

test('review and replay a simulated inference regression, then reopen the saved report', async ({ page }) => {
  await page.goto('/#inference');
  await page.getByRole('button', { name: 'Load simulated comparison' }).click();
  const review = page.getByRole('region', { name: 'GPU inference validation' });
  await expect(review.getByRole('heading', { name: 'Hold the release' })).toBeVisible();
  await expect(review.getByText(/Simulated example.*Recovery verified/)).toBeVisible();
  await expect(review.getByRole('row', { name: /Candidate/ })).toContainText('6 of 18');
  await review.getByRole('button', { name: 'Play reply comparison' }).click();
  await expect(review.getByRole('button', { name: 'Play reply comparison' })).toBeDisabled();
  await expect(review.getByRole('link', { name: 'Download comparison JSON' })).toHaveAttribute('download', 'inference-comparison.json');
  await page.reload();
  await expect(review.getByRole('heading', { name: 'Hold the release' })).toBeVisible();
  await expect(review.getByRole('row', { name: /Restored settings/ })).toContainText('0 of 18');
});

test('public GPU replay shows the same scene with no API on mobile', async ({ page }) => {
  const api: string[] = [];
  await page.route('**/api/**', route => {
    api.push(route.request().url());
    return route.abort();
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/project.html#inference');
  const replay = page.getByRole('region', { name: 'GPU inference validation' });
  await expect(replay.getByText(/Simulated example.*Recovery verified/)).toBeVisible();
  await expect(replay.locator('.inference-gpu')).toHaveCount(3);
  await replay.getByRole('button', { name: 'Play reply comparison' }).click();
  await expect(replay.getByRole('button', { name: 'Play reply comparison' })).toBeDisabled();
  await replay.getByText('Compare the timing numbers', { exact: true }).click();
  await expect(replay.getByRole('row', { name: /Candidate/ })).toContainText('110.0 ms');
  await expect(replay.getByLabel('Import benchmark JSON')).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  expect(api).toEqual([]);
});
