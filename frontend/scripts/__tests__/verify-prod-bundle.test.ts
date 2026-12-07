import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { LEAKAGE_GUARD_KEYS, MOCK_IDENTIFIERS, verifyProdBundle } from '../verify-prod-bundle.mjs';

const tempDirs: string[] = [];

function createTempBundle(chunkContent: string, fileName = 'chunk.js'): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'insyte-bundle-test-'));
  tempDirs.push(dir);
  const chunksDir = path.join(dir, 'static', 'chunks');
  fs.mkdirSync(chunksDir, { recursive: true });
  fs.writeFileSync(path.join(chunksDir, fileName), chunkContent, 'utf8');
  return dir;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    if (dir && fs.existsSync(dir)) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  }
});

describe('verifyProdBundle', () => {
  it('passes on a clean production chunk directory', () => {
    const dir = createTempBundle('console.log("clean bundle");');
    expect(verifyProdBundle(dir)).toEqual({ checkedFiles: 1 });
  });

  it('fails when any mock adapter identifier is injected into a chunk', () => {
    for (const marker of MOCK_IDENTIFIERS) {
      const dir = createTempBundle(`export const x = "${marker}";`);
      expect(() => verifyProdBundle(dir)).toThrow(marker);
    }
  });

  it('fails when any leakage-guard key is injected into a chunk', () => {
    for (const key of LEAKAGE_GUARD_KEYS) {
      const dir = createTempBundle(`const payload = { ${key}: [] };`);
      expect(() => verifyProdBundle(dir)).toThrow(key);
    }
  });

  it('fails when a source map file is present in static output', () => {
    const dir = createTempBundle('//# sourceMappingURL=chunk.js.map', 'chunk.js.map');
    expect(() => verifyProdBundle(dir)).toThrow(/Source maps found/i);
  });
});
