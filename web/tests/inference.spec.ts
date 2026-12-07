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


for (const width of [1080, 390]) {
  test(`two-model replay follows admission evidence at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto('/#inference');
    if (width === 1080) {
      const response = await page.request.post('/api/inference/sample/multi');
      expect(response.ok()).toBeTruthy();
      const { artifact } = await response.json();
      await page.getByLabel('Import benchmark JSON').setInputFiles({
        name: 'two-model-comparison.json', mimeType: 'application/json',
        buffer: Buffer.from(JSON.stringify(artifact)),
      });
    } else {
      await page.getByRole('button', { name: 'Load two-model example' }).click();
    }
    const replay = page.getByRole('region', { name: 'Two-model request replay' });
    const time = replay.getByRole('slider', { name: /Replay time/ });
    await time.fill('150');
    await expect(replay.getByRole('button', { name: 'request-03 Queued' })).toBeVisible();
    await replay.getByRole('button', { name: 'request-03 Queued' }).click();
    await expect(replay.locator('dl')).toContainText('340.0 ms');
    await time.fill('200');
    await expect(replay.getByRole('button', { name: 'request-04 Executing' })).toBeVisible();
    await time.fill('220');
    await expect(replay.getByRole('button', { name: 'request-04 Streaming' })).toBeVisible();
    await replay.getByRole('combobox', { name: 'Replay policy' }).selectOption('baseline');
    await time.fill('220');
    await expect(replay.getByRole('button', { name: 'request-04 Executing' })).toBeVisible();
    await expect(replay.locator('dl')).toContainText('0.0 ms');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await replay.getByRole('button', { name: 'Play request replay' }).click();
    await expect(replay.getByRole('button', { name: 'request-04 Completed' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Release passed' })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  });
}

test('showcase replays measured T4 evidence and both illustrative scenes', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/project.html#inference');
  await page.getByText('Replay the measured two-model T4 experiment').click();
  const measured = page.locator('#measured-inference');
  await expect(measured.getByText(/Imported GPU capture/)).toBeVisible();
  await expect(measured.getByRole('heading', { name: 'Inconclusive comparison' })).toBeVisible();
  const lab = page.getByRole('region', { name: 'Inside an AI reply' });
  await lab.getByRole('button', { name: 'Play example' }).click();
  await expect(lab.getByRole('button', { name: 'Verified text streams' })).toHaveAttribute('aria-pressed', 'true');
  await lab.getByRole('button', { name: 'Diagnosis' }).click();
  await lab.getByRole('button', { name: 'Play example' }).click();
  await expect(lab.getByText('Same time window', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('3D draft replay advances from proposal to rejection to delivery', async ({ page }) => {
  await page.goto('/project.html#inference-lab');
  const lab = page.getByRole('region', { name: 'Inside an AI reply' });
  await expect(lab.locator('[data-renderer="webgl"] canvas')).toBeVisible();
  await lab.getByRole('button', { name: 'Play example' }).click();
  await expect(lab.getByRole('button', { name: 'Target rejects “failed”' })).toHaveAttribute('aria-pressed', 'true');
  await expect(lab.getByRole('button', { name: 'Verified text streams' })).toHaveAttribute('aria-pressed', 'true');
  await lab.getByRole('button', { name: 'Diagnosis', exact: true }).click();
  await lab.getByRole('button', { name: 'Fleet matches the event window' }).click();
  await expect(lab.getByText('Same time window', { exact: true })).toBeVisible();
});
