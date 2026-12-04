import { useTranslation } from 'react-i18next';
import { Progress } from '@/components/ui/progress';
import { cn } from '@/lib/utils';

export type LoadTier = 'low' | 'mid' | 'high' | 'unknown';

/**
 * Matches Proton VPN official load tiers and gateway.py's 91% overload threshold:
 * - 1-75%: Low (emerald)
 * - 76-90%: Medium (amber)
 * - 91-100%: High / Overloaded (red)
 */
export function getLoadTier(load: number | null): LoadTier {
  if (load === null) {
    return 'unknown';
  }

  if (load <= 75) {
    return 'low';
  }

  if (load <= 90) {
    return 'mid';
  }

  return 'high';
}

function getTierStyles(tier: LoadTier) {
  switch (tier) {
    case 'low':
      return {
        text: 'text-load-low',
        indicator: '[&_[data-slot=progress-indicator]]:bg-load-low',
      };
    case 'mid':
      return {
        text: 'text-load-mid',
        indicator: '[&_[data-slot=progress-indicator]]:bg-load-mid',
      };
    case 'high':
      return {
        text: 'text-load-high',
        indicator: '[&_[data-slot=progress-indicator]]:bg-load-high',
      };
    case 'unknown':
      return {
        text: 'text-muted-foreground',
        indicator: '[&_[data-slot=progress-indicator]]:bg-muted-foreground/40',
      };
  }
}

export function ServerLoadInline({ load }: { load: number | null }) {
  const value = Math.max(0, Math.min(100, load ?? 0));
  const tier = getLoadTier(load);
  const styles = getTierStyles(tier);

  return (
    <div className="flex items-center gap-2.5">
      <Progress
        value={value}
        className={cn('w-20 shrink-0 [&_[data-slot=progress-track]]:h-1.5', styles.indicator)}
      />
      <span className={cn('w-9 text-right text-xs font-semibold tabular-nums', styles.text)}>
        {load === null ? '—' : `${load}%`}
      </span>
    </div>
  );
}

export function ServerLoadOverview({ load }: { load: number }) {
  const { t } = useTranslation();
  const value = Math.max(0, Math.min(100, load));
  const tier = getLoadTier(load);
  const styles = getTierStyles(tier);
  const tierLabel =
    tier === 'low'
      ? t('servers.loadLow')
      : tier === 'mid'
        ? t('servers.loadMid')
        : tier === 'high'
          ? t('servers.loadHigh')
          : '';

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between text-xs">
        <span className="text-muted-foreground font-medium">{t('overview.serverLoad')}</span>
        <span className={cn('font-semibold tabular-nums', styles.text)}>
          {`${load}%`}
          {tierLabel ? ` · ${tierLabel}` : ''}
        </span>
      </div>
      <Progress
        value={value}
        className={cn('w-full [&_[data-slot=progress-track]]:h-1.5', styles.indicator)}
      />
    </div>
  );
}

export function ServerLoadLegend() {
  const { t } = useTranslation();

  return (
    <div className="text-muted-foreground flex flex-wrap items-center gap-x-3.5 gap-y-1 text-xs">
      <span className="inline-flex items-center gap-1.5">
        <span className="bg-load-low size-2 rounded-full" />
        {t('servers.legendLow')}
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="bg-load-mid size-2 rounded-full" />
        {t('servers.legendMid')}
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="bg-load-high size-2 rounded-full" />
        {t('servers.legendHigh')}
      </span>
    </div>
  );
}
