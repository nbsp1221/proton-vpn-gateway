import {
  AlertCircleIcon,
  LayoutDashboardIcon,
  LockIcon,
  ServerIcon,
  SettingsIcon,
  ShieldCheckIcon,
} from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { HeaderControls } from '@/components/header-controls';
import { OverviewView } from '@/components/overview-view';
import { ServersView } from '@/components/servers-view';
import { SettingsView } from '@/components/settings-view';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { TooltipProvider } from '@/components/ui/tooltip';
import { UnlockScreen } from '@/components/unlock-screen';
import { useGatewayConsole } from '@/hooks/use-gateway-console';
import { translateBackendMessage } from '@/i18n';

type NavView = 'overview' | 'servers' | 'settings';

function ConsoleHeader({
  view,
  onSelectView,
  onLock,
}: {
  view: NavView;
  onSelectView: (next: NavView) => void;
  onLock: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const navItems: { id: NavView; label: string; icon: typeof LayoutDashboardIcon }[] = [
    { id: 'overview', label: t('nav.overview'), icon: LayoutDashboardIcon },
    { id: 'servers', label: t('nav.servers'), icon: ServerIcon },
    { id: 'settings', label: t('nav.settings'), icon: SettingsIcon },
  ];

  return (
    <header className="bg-background/90 sticky top-0 z-30 border-b backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-4 px-4 sm:px-8">
        <div className="flex items-center gap-3">
          <span className="bg-primary text-primary-foreground flex size-9 shrink-0 items-center justify-center rounded-xl">
            <ShieldCheckIcon className="size-5" />
          </span>
          <span className="font-heading text-base font-semibold tracking-tight">{t('brand')}</span>
        </div>

        <nav aria-label={t('nav.primaryLabel')} className="hidden items-center gap-1 md:flex">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = view === item.id;
            return (
              <Button
                key={item.id}
                size="sm"
                variant={active ? 'secondary' : 'ghost'}
                aria-current={active ? 'page' : undefined}
                onClick={() => {
                  onSelectView(item.id);
                }}
              >
                <Icon data-icon="inline-start" />
                {item.label}
              </Button>
            );
          })}
        </nav>

        <div className="flex items-center gap-1.5">
          <HeaderControls />

          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void onLock();
            }}
          >
            <LockIcon data-icon="inline-start" />
            <span className="sr-only sm:not-sr-only">{t('nav.lock')}</span>
          </Button>
        </div>
      </div>

      <nav
        aria-label={t('nav.mobileLabel')}
        className="flex items-center gap-1 border-t px-1 py-2 sm:px-4 md:hidden"
      >
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = view === item.id;
          return (
            <Button
              key={item.id}
              size="sm"
              variant={active ? 'secondary' : 'ghost'}
              aria-current={active ? 'page' : undefined}
              className="min-w-0 flex-1 px-1.5 sm:px-3"
              onClick={() => {
                onSelectView(item.id);
              }}
            >
              <Icon data-icon="inline-start" />
              {item.label}
            </Button>
          );
        })}
      </nav>
    </header>
  );
}

export default function App() {
  const { t } = useTranslation();
  const [view, setView] = useState<NavView>('overview');
  const consoleState = useGatewayConsole();

  const routeAlertMessage =
    consoleState.bannerError ||
    (consoleState.gateway?.message ? translateBackendMessage(consoleState.gateway.message, t) : '');

  if (consoleState.phase === null) {
    return (
      <TooltipProvider>
        <div className="bg-background flex min-h-dvh items-center justify-center px-4">
          {consoleState.bannerError ? (
            <Card className="w-full max-w-md">
              <CardHeader>
                <Alert variant="destructive">
                  <AlertCircleIcon />
                  <AlertTitle>{t('alerts.routeTitle')}</AlertTitle>
                  <AlertDescription>{consoleState.bannerError}</AlertDescription>
                </Alert>
              </CardHeader>
              <CardContent>
                <Button
                  disabled={consoleState.busy}
                  onClick={() => {
                    void consoleState.refreshSession();
                  }}
                >
                  {consoleState.busy ? t('common.loading') : t('common.retry')}
                </Button>
              </CardContent>
            </Card>
          ) : (
            <div className="flex w-full max-w-md flex-col gap-4">
              <Skeleton className="h-10 w-48" />
              <Skeleton className="h-48 w-full rounded-2xl" />
            </div>
          )}
        </div>
      </TooltipProvider>
    );
  }

  if (consoleState.phase === 'locked') {
    return (
      <TooltipProvider>
        <UnlockScreen
          busy={consoleState.busy}
          error={consoleState.authError}
          onUnlock={consoleState.unlock}
        />
      </TooltipProvider>
    );
  }

  return (
    <TooltipProvider>
      <div className="bg-background min-h-dvh">
        <ConsoleHeader view={view} onSelectView={setView} onLock={consoleState.lockConsole} />

        <main className="mx-auto flex max-w-5xl flex-col gap-6 px-4 py-8 pb-20 sm:px-8 sm:py-10">
          {routeAlertMessage && (
            <Alert variant="destructive">
              <AlertCircleIcon />
              <AlertTitle>{t('alerts.routeTitle')}</AlertTitle>
              <AlertDescription className="flex flex-wrap items-center justify-between gap-3">
                <span>{routeAlertMessage}</span>
                {consoleState.gateway && consoleState.gateway.policy.mode === 'vpn' && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={consoleState.verifying}
                    onClick={() => {
                      if (consoleState.gateway) {
                        void consoleState.applyPolicy(consoleState.gateway.policy);
                      }
                    }}
                  >
                    {t('alerts.retryRoute')}
                  </Button>
                )}
              </AlertDescription>
            </Alert>
          )}

          {view === 'overview' && (
            <OverviewView
              protonConnected={consoleState.phase === 'authenticated'}
              gateway={consoleState.gateway}
              tailnet={consoleState.tailnet}
              servers={consoleState.servers}
              activeServerInfo={consoleState.activeServerInfo}
              verifying={consoleState.verifying}
              tailnetBusy={consoleState.tailnetBusy}
              onApplyPolicy={consoleState.applyPolicy}
              onToggleProxy={consoleState.toggleProxy}
              onToggleExitNode={consoleState.toggleExitNode}
              onOpenServers={() => {
                setView('servers');
              }}
              onOpenSettings={() => {
                setView('settings');
              }}
            />
          )}

          {view === 'servers' && (
            <ServersView
              protonConnected={consoleState.phase === 'authenticated'}
              gateway={consoleState.gateway}
              servers={consoleState.servers}
              verifying={consoleState.verifying}
              onApplyPolicy={consoleState.applyPolicy}
              onOpenSettings={() => {
                setView('settings');
              }}
            />
          )}

          {view === 'settings' && (
            <SettingsView
              phase={consoleState.phase}
              eligibleServerCount={consoleState.eligibleServerCount}
              gateway={consoleState.gateway}
              tailnet={consoleState.tailnet}
              busy={consoleState.busy}
              verifying={consoleState.verifying}
              authError={consoleState.authError}
              onProtonLogin={consoleState.protonLogin}
              onProtonVerifyTwoFa={async (code) => {
                const ok = await consoleState.protonVerifyTwoFa(code);
                if (ok) {
                  setView('overview');
                }
              }}
              onProtonSignOut={consoleState.protonSignOut}
              onRefreshCatalog={consoleState.refreshSession}
              onApplyPolicy={consoleState.applyPolicy}
              onLockConsole={consoleState.lockConsole}
            />
          )}
        </main>
      </div>
    </TooltipProvider>
  );
}
