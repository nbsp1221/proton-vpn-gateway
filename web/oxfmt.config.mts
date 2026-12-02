import config from '@retn0/oxfmt-config';
import { defineConfig } from 'oxfmt';

export default defineConfig({
  ...config,
  ignorePatterns: ['dist/**', 'public/notices/**', 'package-lock.json'],
});
