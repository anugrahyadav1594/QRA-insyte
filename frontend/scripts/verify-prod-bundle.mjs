import fs from 'node:fs';
import path from 'node:path';

const nextDir = path.resolve(process.cwd(), 'apps/web/.next');
const staticDir = path.join(nextDir, 'static');

if (!fs.existsSync(nextDir)) {
  console.error('Production build directory apps/web/.next does not exist. Run build first.');
  process.exit(1);
}

const FORBIDDEN_MARKERS = [
  'PROVISIONAL MOCK',
  'createProvisionalMockAdapter',
  '@insyte/mocks',
  'futureCandles',
  'answerKey',
  'correctAnswer',
  'expectedAnswers',
  'rubricAnswer',
];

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

const staticFiles = fs.existsSync(staticDir) ? walk(staticDir) : [];
const clientMaps = staticFiles.filter((f) => f.endsWith('.map'));

if (clientMaps.length > 0) {
  console.error('Source maps found in client static bundle:', clientMaps);
  process.exit(1);
}

const jsFiles = staticFiles.filter((f) => f.endsWith('.js'));
for (const file of jsFiles) {
  const content = fs.readFileSync(file, 'utf8');
  for (const marker of FORBIDDEN_MARKERS) {
    if (content.includes(marker)) {
      console.error(`Forbidden marker "${marker}" found in production bundle: ${file}`);
      process.exit(1);
    }
  }
}

console.log(
  `Verified ${jsFiles.length} client JS files in apps/web/.next/static: 0 source maps, 0 mock/answer-key markers.`,
);
