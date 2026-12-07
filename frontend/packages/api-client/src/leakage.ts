/**
 * Forbidden field names that must NEVER appear in API responses requested/rendered
 * by the UI, in production bundles, or in source maps.
 */
export const FORBIDDEN_LEAKAGE_FIELDS = [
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
] as const;

export function findForbiddenLeakageKeys(payload: unknown, prefix = ''): string[] {
  if (payload === null || typeof payload !== 'object') return [];

  if (Array.isArray(payload)) {
    return payload.flatMap((item, index) =>
      findForbiddenLeakageKeys(item, `${prefix}[${index}]`),
    );
  }

  const hits: string[] = [];
  for (const [key, value] of Object.entries(payload)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if ((FORBIDDEN_LEAKAGE_FIELDS as readonly string[]).includes(key)) {
      hits.push(path);
    }
    hits.push(...findForbiddenLeakageKeys(value, path));
  }
  return hits;
}
