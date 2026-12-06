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

test('live laptop measurements pause the release and verify a fresh recovery', async ({ page }) => {
  test.skip(!process.env.FLEET_BENCHMARK_BINARY, 'Build and enable the C++ host benchmark');
  await page.goto('/');
  const target = page.getByRole('row', { name: /pico-02/ }).getByRole('cell').nth(1);
  const targetVersion = await target.innerText();
  await page.getByLabel('Simulation scenario').selectOption('host_benchmark');
  await page.getByRole('button', { name: 'Test update' }).click();
  await expect(page.getByRole('heading', { name: 'Rollout paused' })).toBeVisible();
  await expect(page.getByText('The canary missed too many deadlines compared with the baseline.')).toBeVisible();
  await expect(target).toHaveText(targetVersion);

  await page.getByRole('button', { name: 'Candidate measurement', exact: true }).click();
  const record = page.getByRole('region', { name: 'Selected record' });
  await expect(record.getByText(/Measured on this laptop.*p95 wait in queue/)).toBeVisible();
  const path = await record.getByRole('link', { name: 'Download timing CSV' }).getAttribute('href');
  const trace = await page.request.get(path!);
  expect(trace.ok()).toBeTruthy();
  const lines = (await trace.text()).trim().split('\n');
  expect(lines).toHaveLength(85);
  expect(lines[0]).toBe('scheduled_us,deadline_us,queue_us,processing_us,latency_us');

  await page.getByRole('button', { name: 'Replay this run' }).click();
  const replay = page.getByRole('region', { name: 'Replay this laptop run' });
  await expect(replay.getByRole('heading', { name: 'New settings' })).toBeVisible();
  await expect(replay.getByRole('button', { name: 'Show restored settings' })).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await replay.getByRole('button', { name: 'Send 7 readings' }).click();
  await expect(replay.getByText(/readings finished late on the new settings/)).toBeVisible();

  await page.getByRole('button', { name: 'Approve canary rollback' }).click();
  await expect(page.getByRole('heading', { name: 'Recovery verified' })).toBeVisible();
  await replay.getByRole('button', { name: 'Show restored settings' }).click();
  await expect(replay.getByRole('heading', { name: 'After rollback' })).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: 'Recovery measurement', exact: true }).click();
  const recoveryPath = await record.getByRole('link', { name: 'Download timing CSV' }).getAttribute('href');
  expect(recoveryPath).not.toBe(path);
  const recovery = await page.request.get(recoveryPath!);
  expect(recovery.ok()).toBeTruthy();
  expect((await recovery.text()).trim().split('\n')).toHaveLength(85);
  await expect(target).toHaveText(targetVersion);
});
