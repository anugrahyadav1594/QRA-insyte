import tsParser from '@typescript-eslint/parser';
import tsPlugin from '@typescript-eslint/eslint-plugin';
import importPlugin from 'eslint-plugin-import';

export default [
  {
    ignores: ['**/node_modules/**', '**/.next/**', '**/out/**', '**/dist/**', '**/coverage/**'],
  },
  {
    files: ['**/*.ts', '**/*.tsx'],
    languageOptions: {
      parser: tsParser,
      parserOptions: {
        ecmaVersion: 'latest',
        sourceType: 'module',
        ecmaFeatures: { jsx: true },
      },
    },
    plugins: {
      '@typescript-eslint': tsPlugin,
      import: importPlugin,
    },
    rules: {
      ...tsPlugin.configs.recommended.rules,
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_' }],
      '@typescript-eslint/no-explicit-any': 'error',
      'import/no-cycle': 'error',
    },
  },
  {
    files: ['packages/**/*.ts', 'packages/**/*.tsx'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@insyte/web', '@insyte/web/*', '**/apps/web/**'],
              message: 'Packages must never depend on apps/web.',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['packages/features-*/**/*.ts', 'packages/features-*/**/*.tsx'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@insyte/web', '@insyte/web/*', '**/apps/web/**'],
              message: 'Feature packages must never depend on apps/web.',
            },
            {
              group: ['@insyte/mocks', '@insyte/mocks/*'],
              message: 'Feature packages must never import @insyte/mocks directly.',
            },
            {
              group: ['openapi-fetch'],
              message: 'Feature packages must reach the backend only through @insyte/api-client.',
            },
          ],
        },
      ],
    },
  },
];
