import { LanguagesIcon, MoonIcon, SunIcon } from 'lucide-react';
import { useSyncExternalStore } from 'react';
import { useTranslation } from 'react-i18next';
import { useTheme } from '@/components/theme-provider';
import { Button } from '@/components/ui/button';
import { normalizeLanguage } from '@/i18n';

const DARK_MEDIA_QUERY = '(prefers-color-scheme: dark)';

function subscribeSystemDark(callback: () => void) {
  const media = window.matchMedia(DARK_MEDIA_QUERY);
  media.addEventListener('change', callback);
  return () => {
    media.removeEventListener('change', callback);
  };
}

function getSystemDarkSnapshot() {
  return window.matchMedia(DARK_MEDIA_QUERY).matches;
}

function getServerDarkSnapshot() {
  return false;
}

export function HeaderControls() {
  const { t, i18n } = useTranslation();
  const { theme, setTheme } = useTheme();
  const systemDark = useSyncExternalStore(
    subscribeSystemDark,
    getSystemDarkSnapshot,
    getServerDarkSnapshot,
  );
  const isDark = theme === 'dark' || (theme === 'system' && systemDark);

  const currentLang = normalizeLanguage(i18n.resolvedLanguage ?? i18n.language);
  const nextLang = currentLang === 'ko' ? 'en' : 'ko';

  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        aria-label={t('common.switchLanguage')}
        onClick={() => {
          void i18n.changeLanguage(nextLang);
        }}
      >
        <LanguagesIcon data-icon="inline-start" />
        <span className="sr-only sm:not-sr-only">{t('common.languageToggle')}</span>
      </Button>

      <Button
        variant="ghost"
        size="icon-sm"
        aria-label={t('common.toggleTheme')}
        onClick={() => {
          setTheme(isDark ? 'light' : 'dark');
        }}
      >
        {isDark ? <SunIcon /> : <MoonIcon />}
      </Button>
    </>
  );
}
