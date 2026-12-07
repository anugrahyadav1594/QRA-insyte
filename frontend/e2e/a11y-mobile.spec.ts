import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const ROUTES = ['/', '/tutorial', '/tutorial/complete', '/dev-chart-spike'] as const;

const WIDTH_HEIGHT_MATRIX = [
  { name: '320-portrait', width: 320, height: 568 },
  { name: '375-portrait', width: 375, height: 667 },
  { name: '667-landscape', width: 667, height: 375 },
  { name: '768-portrait', width: 768, height: 1024 },
  { name: '1024-landscape', width: 1024, height: 768 },
  { name: '1280-desktop', width: 1280, height: 800 },
] as const;

test.describe('Step 6 Accessibility & Mobile Pass', () => {
  for (const route of ROUTES) {
    test(`axe WCAG 2.1 AA check passes on ${route}`, async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 800 });
      await page.goto(route, { waitUntil: 'networkidle' });
      await expect(page.getByText(/Loading/i)).toHaveCount(0, { timeout: 10_000 });

      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
        .analyze();

      expect(results.violations).toEqual([]);
    });

    test(`every visible interactive control is >= 44x44 CSS px on ${route}`, async ({ page }) => {
      await page.setViewportSize({ width: 375, height: 667 });
      await page.goto(route, { waitUntil: 'networkidle' });
      await expect(page.getByText(/Loading/i)).toHaveCount(0, { timeout: 10_000 });

      const controls = page.locator(
        'main button:visible, main a:visible, main input:visible, main [role="slider"]:visible',
      );
      const count = await controls.count();
      expect(count).toBeGreaterThan(0);

      for (let i = 0; i < count; i += 1) {
        const box = await controls.nth(i).boundingBox();
        expect(box).not.toBeNull();
        if (box) {
          expect(box.width).toBeGreaterThanOrEqual(44);
          expect(box.height).toBeGreaterThanOrEqual(44);
        }
      }
    });
  }

  for (const vp of WIDTH_HEIGHT_MATRIX) {
    test(`no horizontal overflow at ${vp.name} (${vp.width}x${vp.height})`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      for (const route of ROUTES) {
        await page.goto(route, { waitUntil: 'networkidle' });
        await expect(page.getByText(/Loading/i)).toHaveCount(0, { timeout: 10_000 });
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflow).toBe(false);
      }
    });
  }

  test('supports 200% text zoom without horizontal overflow on mobile and desktop', async ({
    page,
  }) => {
    for (const vp of [
      { width: 375, height: 667 },
      { width: 1280, height: 800 },
    ]) {
      await page.setViewportSize(vp);
      for (const route of ['/', '/tutorial', '/tutorial/complete']) {
        await page.goto(route, { waitUntil: 'networkidle' });
        await expect(page.getByText(/Loading/i)).toHaveCount(0, { timeout: 10_000 });
        await page.evaluate(() => {
          document.documentElement.style.fontSize = '32px';
        });
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(overflow).toBe(false);
      }
    }
  });

  test('keyboard operation for zone handles, candle stepping, swing markers, and Escape exit', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/dev-chart-spike', { waitUntil: 'networkidle' });

    // Enter Draw mode
    await page.getByRole('button', { name: /^Draw$/i }).click();
    await expect(page.getByRole('button', { name: /^Draw$/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    // Move high zone handle via keyboard (ArrowUp and Shift+ArrowUp)
    const highHandle = page.getByTestId('zone-handle-high');
    await highHandle.focus();
    const initialLive = await page.getByTestId('chart-live-readout').textContent();
    await page.keyboard.press('ArrowUp');
    await page.keyboard.press('Shift+ArrowUp');
    const afterZoneLive = await page.getByTestId('chart-live-readout').textContent();
    expect(afterZoneLive).not.toBe(initialLive);

    // Switch to Swing Marker sub-mode, step candles with ArrowRight, toggle with Enter
    await page.getByRole('button', { name: /Swing Marker/i }).click();
    const chartSurface = page.getByTestId('chart-surface');
    await chartSurface.focus();
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Shift+ArrowRight');
    await expect(page.getByTestId('candle-inspector')).toBeVisible();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('chart-draft-readout')).toContainText(/Swings: \d+/);

    // Escape exits Draw mode back to Pan
    await page.keyboard.press('Escape');
    await expect(page.getByRole('button', { name: /^Pan$/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  test.describe('reduced motion preference', () => {
    test.use({ reducedMotion: 'reduce' });

    test('respects prefers-reduced-motion: reduce on interactive controls', async ({ page }) => {
      await page.goto('/', { waitUntil: 'networkidle' });
      const startBtn = page.getByRole('button', { name: /Start Tutorial/i });
      await expect(startBtn).toBeVisible();

      const transitionDuration = await startBtn.evaluate(
        (el) => parseFloat(getComputedStyle(el).transitionDuration),
      );
      expect(transitionDuration).toBeLessThanOrEqual(0.001);
    });
  });
});
