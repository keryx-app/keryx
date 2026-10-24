//  @ts-check

import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { tanstackConfig } from '@tanstack/eslint-config'
import { createNodeResolver } from 'eslint-plugin-import-x'

// Bulletproof React boundaries: shared code → features → routes, and no
// feature imports another. Zones are built from the folder list so a new
// feature is covered without touching this file.
const features = readdirSync(join(import.meta.dirname, 'src/features'), {
  withFileTypes: true,
})
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)

const featureZones = features.map((feature) => ({
  target: `./src/features/${feature}`,
  from: './src/features',
  except: [`./${feature}`],
  message:
    'A feature must not import another feature. Move shared code to src/api, src/components, src/hooks, src/lib or src/utils, or compose the features in src/routes (see CLAUDE.md).',
}))

export default [
  ...tanstackConfig,
  {
    rules: {
      'import/no-cycle': 'off',
      'import/order': 'off',
      'sort-imports': 'off',
      '@typescript-eslint/array-type': 'off',
      '@typescript-eslint/require-await': 'off',
      'pnpm/json-enforce-catalog': 'off',
    },
  },
  {
    files: ['src/**/*.{ts,tsx}'],
    settings: {
      // Resolves the `@/` alias from tsconfig. Without it the rule below
      // can't see aliased imports and silently passes.
      'import-x/resolver-next': [
        createNodeResolver({
          extensions: ['.ts', '.tsx', '.js'],
          tsconfig: { configFile: join(import.meta.dirname, 'tsconfig.json') },
        }),
      ],
    },
    rules: {
      'import/no-restricted-paths': [
        'error',
        {
          basePath: import.meta.dirname,
          zones: [
            ...featureZones,
            {
              target: './src/features',
              from: './src/routes',
              message:
                'Features must not import routes. Routes import features, not the other way round.',
            },
            {
              target: [
                './src/api',
                './src/components',
                './src/hooks',
                './src/lib',
                './src/utils',
              ],
              from: ['./src/features', './src/routes'],
              message:
                'Shared code must not import features or routes. Pass what you need in as props or slots.',
            },
          ],
        },
      ],
    },
  },
  {
    ignores: [
      'eslint.config.js',
      'prettier.config.js',
      'src/api/openapi/**',
      'src/components/ui/**',
    ],
  },
]
