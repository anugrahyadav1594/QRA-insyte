import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const specPath = process.env.OPENAPI_SPEC_PATH;
if (!specPath) {
  console.error(
    'OPENAPI_SPEC_PATH is not set. Set it (e.g. OPENAPI_SPEC_PATH=../backend/openapi.json) before running generate:api.',
  );
  process.exit(1);
}

const resolvedSpecPath = path.resolve(process.cwd(), specPath);
if (!fs.existsSync(resolvedSpecPath)) {
  console.error(`OpenAPI spec file not found at: ${resolvedSpecPath}`);
  process.exit(1);
}

const outputPath = path.resolve(process.cwd(), 'src/generated/openapi.ts');
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

execFileSync('npx', ['openapi-typescript', resolvedSpecPath, '-o', outputPath], {
  stdio: 'inherit',
});

console.log(`Generated OpenAPI types at ${outputPath}`);
