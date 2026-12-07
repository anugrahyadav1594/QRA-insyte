import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

export const MOCK_IDENTIFIERS = [
  'PROVISIONAL MOCK',
  'PROVISIONAL_MOCK_LABEL',
  'createProvisionalMockAdapter',
  '@insyte/mocks',
  'provisional-attempt-1',
  'provisional mock',
  'SYNTHETIC-DEV-ONLY',
  'generateSyntheticDevCandles',
  'DEV-FIXTURE-ONLY',
];

export const LEAKAGE_GUARD_KEYS = [
  'futureCandles',
  'future_candles',
  'answerKey',
  'answer_key',
  'correctAnswer',
  'correct_answer',
  'expectedAnswers',
  'expected_answers',
  'rubricAnswer',
  'rubric_answer',
];

export const FORBIDDEN_MARKERS = [...MOCK_IDENTIFIERS, ...LEAKAGE_GUARD_KEYS];

function walk(dir) {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  let files = [];
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files = files.concat(walk(full));
    } else {
      files.push(full);
    }
  }
  return files;
}

export function verifyProdBundle(nextDir) {
  const staticDir = path.join(nextDir, 'static');
  if (!fs.existsSync(nextDir)) {
    throw new Error(`Production build directory does not exist: ${nextDir}`);
  }

  const staticFiles = fs.existsSync(staticDir) ? walk(staticDir) : [];
  const clientMaps = staticFiles.filter((f) => f.endsWith('.map'));

  if (clientMaps.length > 0) {
    throw new Error(`Source maps found in client static bundle: ${clientMaps.join(', ')}`);
  }

  const jsFiles = staticFiles.filter((f) => f.endsWith('.js'));
  for (const file of jsFiles) {
    const content = fs.readFileSync(file, 'utf8');
    for (const marker of FORBIDDEN_MARKERS) {
      if (content.includes(marker)) {
        throw new Error(`Forbidden marker "${marker}" found in production bundle: ${file}`);
      }
    }
  }

  return { checkedFiles: jsFiles.length };
}

const isDirectRun =
  process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectRun) {
  const defaultNextDir = path.resolve(process.cwd(), 'apps/web/.next');
  try {
    const result = verifyProdBundle(defaultNextDir);
    console.log(
      `Verified ${result.checkedFiles} client JS files in ${defaultNextDir}/static: 0 source maps, 0 mock/answer-key markers.`,
    );
  } catch (err) {
    console.error(err instanceof Error ? err.message : String(err));
    process.exit(1);
  }
}
