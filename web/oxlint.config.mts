import retn0 from '@retn0/oxlint-config';

export default retn0(
  { react: true, vitest: true },
  { ignorePatterns: ['dist/**', 'node_modules/**'] },
);
