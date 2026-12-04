import config from '@retn0/oxfmt-config';
import { defineConfig } from 'oxfmt';

export default defineConfig({
  ...config,
  ignorePatterns: ['dist/**', 'pnpm-lock.yaml'],
  sortTailwindcss: {
    functions: ['cn', 'clsx', 'cva'],
  },
});
