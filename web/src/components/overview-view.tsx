import {
  ArrowRightIcon,
  ExternalLinkIcon,
  GlobeIcon,
  NetworkIcon,
  PowerIcon,
  RadioIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  ShieldOffIcon,
} from 'lucide-react';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { GatewayStatus, Policy, Server, TailnetStatus } from '@/api';
import { tailnetProxyUrl } from '@/api';
import { CopyField } from '@/components/copy-field';
import { ServerLoadOverview } from '@/components/server-load';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Field, FieldLabel } from '@/components/ui/field';
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Separator } from '@/components/ui/separator';
import { Skeleton } from '@/components/ui/skeleton';
import { Spinner } from '@/components/ui/spinner';
import { Switch } from '@/components/ui/switch';
import { countryLabel } from '@/i18n';

type OverviewViewProps = {
  protonConnected: boolean;
  gateway: GatewayStatus | undefined;
  tailnet: TailnetStatus | undefined;
  servers: Server[];
  activeServerInfo: Server | undefined;
  verifying: boolean;
  tailnetBusy: boolean;
  onApplyPolicy: (next: Policy) => Promise<void>;
  onToggleProxy: (enabled: boolean) => Promise<void>;
  onToggleExitNode: (enabled: boolean) => Promise<void>;
  onOpenServers: () => void;
  onOpenSettings: () => void;
};

type ClientAccessCardProps = {
  gateway: GatewayStatus;
  tailnet: TailnetStatus | undefined;
  verifying: boolean;
  tailnetBusy: boolean;
  onToggleProxy: (enabled: boolean) => Promise<void>;
  onToggleExitNode: (enabled: boolean) => Promise<void>;
  onOpenSettings: () => void;
};

function ClientAccessCard({
  gateway,
  tailnet,
  verifying,
  tailnetBusy,
  onToggleProxy,
  onToggleExitNode,
  onOpenSettings,
}: ClientAccessCardProps) {
  const { t } = useTranslation();
  const tailnetIpv4 = tailnet?.addresses.find((address) => !address.includes(':')) ?? '';

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg font-semibold tracking-tight">
          {t('overview.clientAccessTitle')}
        </CardTitle>
        <CardDescription>{t('overview.clientAccessDescription')}</CardDescription>
      </CardHeader>

      <CardContent className="flex flex-col gap-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3.5">
            <div className="bg-muted text-muted-foreground flex size-10 shrink-0 items-center justify-center rounded-xl">
              <RadioIcon className="size-4" />
            </div>
            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-medium">{t('overview.tailscaleTitle')}</span>
                {!tailnet ? (
                  <Badge variant="outline">{t('overview.tailscaleStarting')}</Badge>
                ) : tailnet.state === 'NeedsLogin' ? (
                  <Badge variant="outline">{t('overview.tailscaleSignInRequired')}</Badge>
                ) : !tailnet.advertising ? (
                  <Badge variant="outline">{t('overview.tailscalePaused')}</Badge>
                ) : tailnet.available ? (
                  <Badge variant="secondary" className="bg-primary/12 text-primary">
                    {t('overview.tailscaleAvailable')}
                  </Badge>
                ) : (
                  <Badge variant="outline">{t('overview.tailscalePending')}</Badge>
                )}
              </div>
              <span className="text-muted-foreground text-sm">
                {!tailnet
                  ? t('overview.tailscaleStarting')
                  : tailnet.state === 'NeedsLogin'
                    ? tailnet.login_url
                      ? t('overview.tailscaleNeedsLoginDesc')
                      : t('overview.tailscaleWaitingLink')
                    : tailnet.advertising && !tailnet.available
                      ? t('overview.tailscalePendingDesc')
                      : tailnetIpv4
                        ? t('overview.tailscaleIpDesc', { ip: tailnetIpv4 })
                        : t('overview.tailscaleStarting')}
              </span>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2 self-end sm:self-center">
            {tailnet?.state === 'NeedsLogin' && tailnet.login_url ? (
              <Button
                size="sm"
                render={<a href={tailnet.login_url} target="_blank" rel="noreferrer" />}
                nativeButton={false}
              >
                {t('overview.tailscaleSignInButton')}
                <ExternalLinkIcon data-icon="inline-end" />
              </Button>
            ) : tailnet?.state === 'Running' && tailnet.advertising && !tailnet.available ? (
              <Button size="sm" variant="outline" onClick={onOpenSettings}>
                {t('overview.tailscaleApprovalGuide')}
              </Button>
            ) : tailnet?.state === 'Running' ? (
              <Switch
                aria-label={t('overview.tailscaleToggleLabel')}
                checked={tailnet.advertising}
                disabled={tailnetBusy}
                onCheckedChange={(checked) => {
                  void onToggleExitNode(checked);
                }}
              />
            ) : null}
          </div>
        </div>

        <Separator />

        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3.5">
            <div className="bg-muted text-muted-foreground flex size-10 shrink-0 items-center justify-center rounded-xl">
              <NetworkIcon className="size-4" />
            </div>
            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-medium">{t('overview.proxyTitle')}</span>
                <Badge variant={gateway.policy.proxy ? 'secondary' : 'outline'}>
                  {gateway.policy.proxy
                    ? t('overview.proxyPortBadge', { port: gateway.port })
                    : t('overview.proxyOffBadge')}
                </Badge>
              </div>
              <span className="text-muted-foreground font-mono text-xs tabular-nums">
                {gateway.policy.proxy
                  ? `http://127.0.0.1:${gateway.port}${tailnetIpv4 ? ` · ${tailnetProxyUrl(tailnetIpv4)}` : ''}`
                  : t('overview.proxyOffDesc')}
              </span>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2 self-end sm:self-center">
            <Switch
              aria-label={t('overview.proxyToggleLabel')}
              checked={gateway.policy.proxy}
              disabled={verifying}
              onCheckedChange={(checked) => {
                void onToggleProxy(checked);
              }}
            />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export function OverviewView({
  protonConnected,
  gateway,
  tailnet,
  servers,
  activeServerInfo,
  verifying,
  tailnetBusy,
  onApplyPolicy,
  onToggleProxy,
  onToggleExitNode,
  onOpenServers,
  onOpenSettings,
}: OverviewViewProps) {
  const { t, i18n } = useTranslation();
  const lang = i18n.resolvedLanguage ?? i18n.language;

  const countryItems = useMemo(() => {
    const counts = new Map<string, number>();
    for (const server of servers) {
      if (server.routable) {
        counts.set(server.country, (counts.get(server.country) ?? 0) + 1);
      }
    }

    const sorted = [...counts.entries()].sort((a, b) =>
      countryLabel(a[0], lang, a[0]).localeCompare(countryLabel(b[0], lang, b[0]), lang),
    );
    return [
      { value: '', label: t('common.recommendedCountryAuto') },
      ...sorted.map(([code, count]) => ({
        value: code,
        label: `${countryLabel(code, lang, code)} (${code}) · ${count}`,
      })),
    ];
  }, [lang, servers, t]);

  if (!gateway) {
    return (
      <div className="flex flex-col gap-8">
        <Card>
          <CardHeader>
            <Skeleton className="h-7 w-56" />
            <Skeleton className="h-4 w-80" />
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </CardContent>
        </Card>
      </div>
    );
  }

  const isVpn = gateway.phase === 'vpn';
  const isDirect = gateway.phase === 'direct';
  const isBlocked = gateway.phase === 'blocked';
  const isVpnRecovery = protonConnected && gateway.policy.mode === 'vpn' && isBlocked;
  const ipv4 = gateway.addresses.find((address) => !address.includes(':')) ?? '';
  const ipv6 = gateway.addresses.find((address) => address.includes(':')) ?? '';

  const headline = verifying
    ? t('overview.verifyingHeadline')
    : isVpn
      ? `${countryLabel(gateway.policy.country, lang, t('common.recommendedCountry'))} · ${gateway.server}`
      : isDirect
        ? t('overview.directHeadline')
        : t('overview.blockedHeadline');

  const subtitle = isVpn
    ? gateway.policy.server
      ? t('overview.subtitleVpnPinned')
      : t('overview.subtitleVpnAuto')
    : isDirect
      ? t('overview.subtitleDirect')
      : !protonConnected
        ? t('overview.subtitleNeedsProton')
        : gateway.configured
          ? t('overview.subtitleBlockedConfigured')
          : t('overview.subtitleBlockedFresh');

  function handlePrimaryToggle() {
    if (!gateway) {
      return;
    }

    if (!protonConnected) {
      onOpenSettings();
      return;
    }

    void onApplyPolicy({ ...gateway.policy, mode: isVpn ? 'off' : 'vpn' });
  }

  function handleTurnVpnOff() {
    if (!gateway) {
      return;
    }

    void onApplyPolicy({ ...gateway.policy, mode: 'off' });
  }

  return (
    <div className="flex flex-col gap-8">
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:grid sm:items-center">
          <div className="flex items-start gap-4">
            <div
              className={
                isVpn
                  ? 'bg-primary/12 text-primary flex size-12 shrink-0 items-center justify-center rounded-2xl'
                  : isBlocked
                    ? 'bg-destructive/10 text-destructive flex size-12 shrink-0 items-center justify-center rounded-2xl'
                    : 'bg-muted text-muted-foreground flex size-12 shrink-0 items-center justify-center rounded-2xl'
              }
            >
              {isVpn ? (
                <ShieldCheckIcon className="size-6" />
              ) : isBlocked ? (
                <ShieldOffIcon className="size-6" />
              ) : (
                <GlobeIcon className="size-6" />
              )}
            </div>

            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <CardTitle className="text-2xl font-semibold tracking-tight tabular-nums">
                  {headline}
                </CardTitle>
                {verifying ? (
                  <Badge variant="secondary">{t('overview.badgeVerifying')}</Badge>
                ) : isVpn ? (
                  <Badge variant="secondary" className="bg-primary/12 text-primary">
                    {t('overview.badgeProtected')}
                  </Badge>
                ) : isDirect ? (
                  <Badge variant="outline">{t('overview.badgeDirect')}</Badge>
                ) : (
                  <Badge variant="destructive">{t('overview.badgeBlocked')}</Badge>
                )}
              </div>
              <CardDescription className="text-sm">
                {verifying ? t('overview.applyingSettings') : subtitle}
              </CardDescription>
            </div>
          </div>

          <CardAction>
            {!protonConnected ? (
              <Button onClick={onOpenSettings}>
                {t('overview.signInProton')}
                <ArrowRightIcon data-icon="inline-end" />
              </Button>
            ) : (
              <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                {isVpnRecovery && (
                  <Button variant="outline" disabled={verifying} onClick={handleTurnVpnOff}>
                    <PowerIcon data-icon="inline-start" />
                    {t('overview.turnVpnOff')}
                  </Button>
                )}
                <Button
                  variant={isVpn ? 'outline' : 'default'}
                  disabled={verifying}
                  onClick={handlePrimaryToggle}
                >
                  {verifying ? (
                    <Spinner data-icon="inline-start" />
                  ) : (
                    <PowerIcon data-icon="inline-start" />
                  )}
                  {verifying
                    ? t('overview.verifyingButton')
                    : isVpn
                      ? t('overview.turnVpnOff')
                      : isVpnRecovery || gateway.message
                        ? t('overview.retryVpn')
                        : t('overview.connectVpn')}
                </Button>
              </div>
            )}
          </CardAction>
        </CardHeader>

        <CardContent className="flex flex-col gap-6">
          {protonConnected && (
            <>
              <Separator />

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-12 sm:items-end">
                <Field className="sm:col-span-7">
                  <FieldLabel htmlFor="overview-country">{t('overview.exitCountry')}</FieldLabel>
                  <Select
                    items={countryItems}
                    value={gateway.policy.country}
                    disabled={verifying}
                    onValueChange={(value) => {
                      void onApplyPolicy({
                        ...gateway.policy,
                        mode: 'vpn',
                        country: value ?? '',
                        server: '',
                      });
                    }}
                  >
                    <SelectTrigger id="overview-country" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent alignItemWithTrigger={false}>
                      <SelectGroup>
                        {countryItems.map((item) => (
                          <SelectItem key={item.value || 'auto'} value={item.value}>
                            {item.label}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>

                <div className="flex items-center justify-between gap-3 sm:col-span-5 sm:justify-end">
                  <Button variant="outline" onClick={onOpenServers}>
                    {gateway.policy.server
                      ? t('overview.pinnedButton', { server: gateway.policy.server })
                      : t('overview.chooseServerButton')}
                    <ArrowRightIcon data-icon="inline-end" />
                  </Button>
                </div>
              </div>
            </>
          )}

          <Separator />

          {isBlocked ? (
            <div className="bg-muted/60 text-muted-foreground flex items-center gap-3 rounded-xl px-4 py-3 text-sm">
              <ShieldAlertIcon className="text-destructive size-4 shrink-0" />
              <span>{t('overview.blockedNotice')}</span>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 md:grid-cols-12 md:items-end">
              <div className="flex flex-col gap-1.5 md:col-span-4">
                <span className="text-muted-foreground text-xs font-medium">
                  {t('overview.exitIpv4')}
                </span>
                <CopyField
                  label={t('overview.exitIpv4')}
                  value={ipv4 || t('common.unknownAddress')}
                  copyable={Boolean(ipv4)}
                />
              </div>

              <div className="flex flex-col gap-1.5 md:col-span-5">
                <span className="text-muted-foreground text-xs font-medium">
                  {t('overview.exitIpv6')}
                </span>
                <CopyField
                  label={t('overview.exitIpv6')}
                  value={ipv6 || (isDirect ? t('common.hostIpv4Only') : t('common.unknownAddress'))}
                  copyable={Boolean(ipv6)}
                />
              </div>

              {isVpn && activeServerInfo?.load !== null && activeServerInfo?.load !== undefined ? (
                <div className="md:col-span-3 md:pb-1.5">
                  <ServerLoadOverview load={activeServerInfo.load} />
                </div>
              ) : (
                <div className="text-muted-foreground text-xs md:col-span-3 md:pb-2.5 md:text-right">
                  {gateway.policy.block_off
                    ? t('overview.blockWhenOffOn')
                    : t('overview.directFallbackOn')}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <ClientAccessCard
        gateway={gateway}
        tailnet={tailnet}
        verifying={verifying}
        tailnetBusy={tailnetBusy}
        onToggleProxy={onToggleProxy}
        onToggleExitNode={onToggleExitNode}
        onOpenSettings={onOpenSettings}
      />
    </div>
  );
}
