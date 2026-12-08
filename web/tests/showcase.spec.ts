import { expect, test } from '@playwright/test';

test('visitor completes a simulated release and opens cited evidence', async ({ page }) => {
  const external: string[] = [];
  await page.route('**/api/**', route => {
    external.push(route.request().url());
    return route.abort();
  });
  await page.goto('/project.html');
  await expect(page.getByText('All devices on old settings', { exact: true })).toBeVisible();
  const start = page.getByRole('button', { name: 'Send the update to one device' });
  await expect(start).toBeInViewport();
  await start.press('Enter');
  const mode = page.getByRole('region', { name: 'Rollout simulation' });
  await expect(mode).toBeFocused();
  await expect(mode.locator('.spatial-scene')).toBeInViewport();
  await expect(mode.getByRole('button', { name: 'Run the same test on both devices' })).toBeInViewport();
  await expect(page.getByRole('heading', { name: 'Try an update on one device.' })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'How the devices did' })).toHaveCount(0);
  await page.getByText('View device details and raw records', {exact: true}).press('Enter');
  const topology = page.getByRole('region', { name: 'Fleet topology' });
  const canary = topology.getByRole('button', { name: /Canary/ });
  const target = topology.getByRole('button', { name: /Target/ });
  await target.press('Enter');
  await expect(target).toHaveAttribute('aria-pressed', 'true');
  await expect(topology.getByText('Waits for the canary', { exact: false })).toBeVisible();
  await expect(page.locator('.spatial-scene')).toHaveAttribute('data-step', '1');
  await expect(canary).toContainText('v2');
  await expect(target).toContainText('v1');
  await page.getByRole('button', { name: 'Run the same test on both devices' }).press('Enter');
  await expect(page.getByText('40% · 8 of 20')).toBeVisible();
  await expect(page.locator('.spatial-scene')).toHaveAttribute('data-step', '2');
  await expect(target).toContainText('Protected');
  const matrix = page.getByRole('region', { name: 'How the devices did' });
  await expect(matrix.locator('[data-missed="true"]')).toHaveCount(8);
  await page.getByRole('button', { name: 'See why it stopped' }).press('Enter');
  await page.getByRole('button', { name: /Candidate measurement/ }).press('Enter');
  await expect(page.getByText(/"late": 8/)).toBeVisible();
  await page.getByRole('button', { name: 'Restore the old settings' }).press('Enter');
  await expect(page.getByRole('heading', { name: 'The device is working again', exact: true })).toBeVisible();
  await expect(canary).toContainText('v1');
  await expect(canary).toContainText('Restored');
  await expect(page.locator('.spatial-scene')).toHaveAttribute('data-step', '4');
  await expect(matrix.getByText('0 of 20 late')).toHaveCount(2);
  await expect(page.getByRole('button', { name: /Recovery measurement/ })).toBeVisible();
  await page.getByRole('button', { name: 'Start over' }).press('Enter');
  await expect(page.getByRole('button', { name: 'Send the update to one device' })).toBeVisible();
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
  const start = page.getByRole('button', { name: 'Send the update to one device' });
  await expect(start).toBeInViewport();
  await start.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'The first device got the update' })).toBeVisible();
  const mode = page.getByRole('region', { name: 'Rollout simulation' });
  await expect(mode.locator('.spatial-scene')).toBeInViewport();
  await expect(mode.getByRole('button', { name: 'Run the same test on both devices' })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});


test('browser without WebGL can complete the replay', async ({ page }) => {
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    Object.defineProperty(HTMLCanvasElement.prototype, 'getContext', {
      value: function (this: HTMLCanvasElement, kind: string, options?: unknown) {
        if (kind === 'webgl' || kind === 'webgl2') return null;
        return Reflect.apply(getContext, this, [kind, options]);
      },
    });
  });
  await page.goto('/project.html');
  const scene = page.locator('.spatial-scene');
  await expect(scene).toHaveAttribute('data-renderer', 'schematic');
  for (const label of ['Send the update to one device', 'Run the same test on both devices', 'See why it stopped', 'Restore the old settings']) {
    await page.getByRole('button', { name: label, exact: true }).press('Enter');
  }
  await expect(scene).toHaveAttribute('data-step', '4');
  await expect(scene.getByText('Old settings restored on the middle device')).toBeVisible();
});

test('measured replay compares captured bursts and recovery on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/project.html#measured');
  const benchmark = page.getByRole('region', { name: 'What the average missed' });
  await expect(benchmark.getByText('36 of 84 late')).toBeVisible();
  await benchmark.getByText('Explore timing details and download CSVs').click();
  await benchmark.getByRole('combobox', { name: 'Reading group', exact: true }).selectOption('1');
  await expect(benchmark.getByRole('list', { name: 'Readings in group 2' })).toHaveCount(2);
  await benchmark.getByText('Explore timing details and download CSVs').click();
  await benchmark.getByRole('button', { name: 'Show restored settings' }).click();
  await expect(benchmark.getByRole('heading', { name: 'After rollback' })).toBeVisible();
  await expect(benchmark.getByText('0 of 84 late')).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test('benchmark scrubber shows overdue readings before they finish late', async ({ page }) => {
  await page.goto('/project.html#measured');
  await page.getByText('Explore timing details and download CSVs').click();
  const time = page.getByRole('slider', { name: 'Time in group' });
  const candidate = page.getByRole('list', { name: 'New settings reading states' });
  await time.fill('15000');
  await expect(candidate.locator('[data-state="Overdue"]')).toHaveCount(3);
  await time.fill('27000');
  await expect(candidate.locator('[data-state="Finished late"]')).toHaveCount(3);
  await page.getByRole('button', { name: 'Replay the 7 readings' }).click();
  await expect(page.getByRole('button', { name: 'Pause replay' })).toBeVisible();
});


test('pausing freezes token positions and resume continues from that time', async ({ page }) => {
  await page.goto('/project.html#measured');
  await page.getByText('Explore timing details and download CSVs').click();
  const time = page.getByRole('slider', { name: 'Time in group' });
  await time.fill('15000');
  await page.getByRole('button', { name: 'Resume replay' }).click();
  await page.getByRole('button', { name: 'Pause replay' }).click();
  const position = await time.inputValue();
  expect(Number(position)).toBeGreaterThanOrEqual(15000);
  expect(Number(position)).toBeLessThan(27000);
  const token = page.getByRole('list', { name: 'New settings reading states' }).locator('.benchmark-token').last();
  const transform = await token.evaluate(node => getComputedStyle(node).translate);
  await expect(time).toHaveValue(position);
  await page.waitForTimeout(150);
  expect(await token.evaluate(node => getComputedStyle(node).translate)).toBe(transform);
  await page.getByRole('button', { name: 'Resume replay' }).click();
  await expect(page.getByRole('button', { name: 'Replay the 7 readings' })).toBeVisible();
});

test('Kafka replay shows the recorded restart on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/project.html#kafka-recovery');
  const replay = page.getByRole('region', { name: 'What happens if the rollout worker stops?' });
  await replay.getByRole('button', { name: 'Result waits' }).click();
  await expect(replay.getByText('Candidate result waiting')).toBeVisible();
  await replay.getByRole('button', { name: 'Worker catches up' }).click();
  await expect(replay.getByText('Baseline and candidate each saved once')).toBeVisible();
  await replay.getByRole('button', { name: 'Play recovery' }).click();
  await expect(replay.getByRole('button', { name: 'Rollback verified' })).toHaveAttribute('aria-pressed', 'true');
  await expect(replay.getByRole('row', { name: 'Restarted 6 4 Rollback verified' })).toBeVisible();
  await expect(replay.getByText(/6\.06 seconds/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});
