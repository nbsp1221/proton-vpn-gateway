import i18n, { type TFunction } from 'i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import { initReactI18next } from 'react-i18next';
import { en } from './locales/en';
import { ko } from './locales/ko';

export type SupportedLanguage = 'en' | 'ko';

const BACKEND_MESSAGE_KEYS: Partial<Record<string, keyof typeof en.backend>> = {
  'Invalid console token.': 'invalidToken',
  'Proton declined sign-in.': 'protonDeclinedSignIn',
  'Proton declined the code.': 'protonDeclinedCode',
  'Proton sign-out failed.': 'protonSignOutFailed',
  'Route verification failed. Client traffic is blocked.': 'routeVerificationFailed',
  'Could not prepare the Proton connection. Client traffic is blocked.': 'protonSetupFailed',
  'Could not start the route. Client traffic is blocked.': 'routeStartFailed',
  'Health check failed. Client traffic is blocked.': 'healthCheckFailed',
  'Checking the route again. Client traffic is blocked.': 'checkingRouteAgain',
  'Saved policy could not be applied. Client traffic is blocked.': 'savedPolicyFailed',
  'Tailscale timed out. Check the node status before retrying.': 'tailscaleTimeout',
  'Tailscale is not ready. Check the node and retry.': 'tailscaleNotReady',
  'Could not refresh the console session.': 'sessionRefreshFailed',
};

export function normalizeLanguage(language: string | undefined): SupportedLanguage {
  return language?.toLowerCase().startsWith('ko') ? 'ko' : 'en';
}

export function countryLabel(code: string, language: string, fallbackLabel: string): string {
  if (!code) {
    return fallbackLabel;
  }

  try {
    const display = new Intl.DisplayNames([normalizeLanguage(language)], { type: 'region' });
    return display.of(code) ?? code;
  } catch {
    return code;
  }
}

export function translateBackendMessage(message: string, t: TFunction): string {
  const key = BACKEND_MESSAGE_KEYS[message];
  if (!key) {
    return message;
  }

  return t(`backend.${key}`);
}

export function syncDocumentLanguage(language: string | undefined) {
  if (typeof document === 'undefined') {
    return;
  }

  document.documentElement.lang = normalizeLanguage(language);
}

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      ko: { translation: ko },
    },
    fallbackLng: 'en',
    supportedLngs: ['en', 'ko'],
    nonExplicitSupportedLngs: true,
    load: 'languageOnly',
    interpolation: {
      escapeValue: false,
    },
    detection: {
      order: ['localStorage', 'navigator'],
      caches: ['localStorage'],
      lookupLocalStorage: 'pvg-language',
    },
  });

syncDocumentLanguage(i18n.resolvedLanguage ?? i18n.language);
i18n.on('languageChanged', syncDocumentLanguage);

export default i18n;
