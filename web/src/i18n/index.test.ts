import { describe, expect, it } from 'vitest';
import { en } from './locales/en';
import { ko } from './locales/ko';
import i18n, { countryLabel, normalizeLanguage, translateBackendMessage } from './index';

function collectKeys(record: object, prefix = ''): string[] {
  const keys: string[] = [];
  const entries: [string, unknown][] = Object.entries(record);
  for (const [key, value] of entries) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === 'object' && value !== null) {
      keys.push(...collectKeys(value, path));
    } else {
      keys.push(path);
    }
  }

  return keys.sort();
}

describe('i18n', () => {
  it('keeps English and Korean translation keys in sync', () => {
    expect(collectKeys(ko)).toEqual(collectKeys(en));
  });

  it('normalizes language codes to en or ko', () => {
    expect(normalizeLanguage('ko-KR')).toBe('ko');
    expect(normalizeLanguage('ko')).toBe('ko');
    expect(normalizeLanguage('en-US')).toBe('en');
    expect(normalizeLanguage(undefined)).toBe('en');
  });

  it('localizes country codes via Intl.DisplayNames', () => {
    expect(countryLabel('JP', 'en', 'Auto')).toBe('Japan');
    expect(countryLabel('JP', 'ko', '자동')).toBe('일본');
    expect(countryLabel('', 'ko', '추천 국가')).toBe('추천 국가');
  });

  it('maps known backend messages and preserves unknown ones', async () => {
    await i18n.changeLanguage('ko');
    const koT = i18n.getFixedT('ko');
    expect(translateBackendMessage('Invalid console token.', koT)).toBe(ko.backend.invalidToken);
    expect(translateBackendMessage('Unexpected upstream error', koT)).toBe(
      'Unexpected upstream error',
    );
  });
});
