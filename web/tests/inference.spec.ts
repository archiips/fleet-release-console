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
