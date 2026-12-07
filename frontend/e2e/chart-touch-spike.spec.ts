import { expect, test } from '@playwright/test';

test.describe('Stage 3 Chart Touch-Emulation Spike', () => {
  test.use({ hasTouch: true, viewport: { width: 375, height: 667 } });

  test('verifies tool modes, >=44px zone handle drag without scroll conflict, and orientation preservation', async ({
    page,
  }) => {
    await page.goto('/dev-chart-spike', { waitUntil: 'networkidle' });

    await expect(page.getByText(/SYNTHETIC-DEV-ONLY/i)).toBeVisible();

    // Reversible tool mode switching
    const drawBtn = page.getByRole('button', { name: /Draw/i });
    await drawBtn.click();
    await expect(page.getByRole('button', { name: /\[ACTIVE\] Draw/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /Exit Draw Mode/i })).toBeVisible();

    // Verify >= 44x44 touch hit areas on zone handles
    const highHandle = page.getByTestId('zone-handle-high');
    const lowHandle = page.getByTestId('zone-handle-low');
    await expect(highHandle).toBeVisible();
    await expect(lowHandle).toBeVisible();

    const highBox = await highHandle.boundingBox();
    const lowBox = await lowHandle.boundingBox();
    expect(highBox).not.toBeNull();
    expect(lowBox).not.toBeNull();
    if (highBox && lowBox) {
      expect(highBox.width).toBeGreaterThanOrEqual(44);
      expect(highBox.height).toBeGreaterThanOrEqual(44);
      expect(lowBox.width).toBeGreaterThanOrEqual(44);
      expect(lowBox.height).toBeGreaterThanOrEqual(44);

      const initialReadout = await page.getByTestId('chart-draft-readout').textContent();
      const scrollBefore = await page.evaluate(() => window.scrollY);

      // Emulate pointer/touch drag on high handle
      const startX = highBox.x + highBox.width / 2;
      const startY = highBox.y + highBox.height / 2;
      await page.mouse.move(startX, startY);
      await page.mouse.down();
      await page.mouse.move(startX, startY - 30, { steps: 6 });
      await page.mouse.up();

      const afterReadout = await page.getByTestId('chart-draft-readout').textContent();
      const scrollAfter = await page.evaluate(() => window.scrollY);

      expect(afterReadout).not.toBe(initialReadout);
      expect(scrollAfter).toBe(scrollBefore);

      // Switch viewport to landscape and confirm draft survives
      await page.setViewportSize({ width: 667, height: 375 });
      await expect(page.getByTestId('chart-draft-readout')).toHaveText(afterReadout ?? '');
    }

    // Exit draw mode back to Pan
    await page.getByRole('button', { name: /Exit Draw Mode/i }).click();
    await expect(page.getByRole('button', { name: /\[ACTIVE\] Pan/i })).toBeVisible();
  });
});
