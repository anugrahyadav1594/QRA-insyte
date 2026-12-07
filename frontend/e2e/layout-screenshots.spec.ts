import fs from 'node:fs';
import path from 'node:path';
import { expect, test } from '@playwright/test';

const VIEWPORTS = [
  { name: '375x667', width: 375, height: 667 },
  { name: '667x375', width: 667, height: 375 },
  { name: '768x1024', width: 768, height: 1024 },
  { name: '1280x800', width: 1280, height: 800 },
] as const;

const ROUTES = [
  { name: 'entry', path: '/' },
  { name: 'tutorial', path: '/tutorial' },
  { name: 'tutorial-complete', path: '/tutorial/complete' },
] as const;

const SCREENSHOT_DIR = path.resolve(process.cwd(), '.playwright-screenshots');

function rectsOverlap(
  a: { x: number; y: number; width: number; height: number },
  b: { x: number; y: number; width: number; height: number },
): boolean {
  return (
    a.x < b.x + b.width &&
    a.x + a.width > b.x &&
    a.y < b.y + b.height &&
    a.y + a.height > b.y
  );
}

test.describe('Step 4(a) viewport screenshots & layout checks', () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  for (const vp of VIEWPORTS) {
    for (const route of ROUTES) {
      test(`captures ${route.path} at ${vp.name} without overlap or overflow`, async ({
        page,
      }) => {
        await page.setViewportSize({ width: vp.width, height: vp.height });
        await page.goto(route.path, { waitUntil: 'networkidle' });

        // Wait for loading state to resolve
        await expect(page.getByText(/Loading/i)).toHaveCount(0, { timeout: 10_000 });

        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, `${route.name}-${vp.name}.png`),
          fullPage: true,
        });

        const hasHorizontalOverflow = await page.evaluate(
          () => document.documentElement.scrollWidth > window.innerWidth,
        );
        expect(hasHorizontalOverflow).toBe(false);

        if (route.name === 'tutorial') {
          const chartBox = await page.getByTestId('chart-slot').boundingBox();
          const submitBtn = page.getByRole('button', { name: /Submit Checkpoint/i });
          const submitBox = await submitBtn.boundingBox();
          const checkpointBox = await page.getByText(/Checkpoint Question/i).boundingBox();

          expect(chartBox).not.toBeNull();
          expect(submitBox).not.toBeNull();
          expect(checkpointBox).not.toBeNull();

          if (chartBox && submitBox && checkpointBox) {
            expect(rectsOverlap(chartBox, submitBox)).toBe(false);
            expect(rectsOverlap(checkpointBox, submitBox)).toBe(false);

            // At 375x667 and 667x375, sticky primary action must be inside the viewport
            if (vp.width < 768) {
              expect(submitBox.y).toBeGreaterThanOrEqual(0);
              expect(submitBox.y + submitBox.height).toBeLessThanOrEqual(vp.height);
            }
          }

          if (vp.width < 1024) {
            const toggle = page.getByRole('button', { name: /Hide Instructions/i });
            await expect(toggle).toBeVisible();
            await toggle.click();
            await expect(
              page.getByRole('button', { name: /Show Instructions/i }),
            ).toBeVisible();
          }
        }
      });
    }
  }
});
