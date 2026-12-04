import retn0 from '@retn0/eslint-config';
import eslintConfigOxlint from '@retn0/eslint-config-oxlint';
import oxlintConfig from './oxlint.config.mts';

export default retn0(
  { environments: ['browser'], react: true, vitest: true },
  eslintConfigOxlint(oxlintConfig),
  { ignores: ['dist/**'] },
);
