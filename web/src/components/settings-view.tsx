import {
  CheckCircle2Icon,
  ExternalLinkIcon,
  EyeIcon,
  EyeOffIcon,
  InfoIcon,
  LockIcon,
  LogInIcon,
  LogOutIcon,
  RefreshCwIcon,
  ShieldOffIcon,
} from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { GatewayStatus, Phase, Policy, TailnetStatus } from '@/api';
import { consolePortFromLocation, tailnetProxyUrl } from '@/api';
import { CopyField } from '@/components/copy-field';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldGroup,
  FieldLabel,
  FieldTitle,
} from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from '@/components/ui/input-group';
import { InputOTP, InputOTPGroup, InputOTPSlot } from '@/components/ui/input-otp';
import { Separator } from '@/components/ui/separator';
import { Spinner } from '@/components/ui/spinner';
import { Switch } from '@/components/ui/switch';

type ProtonAccountCardProps = {
  phase: Exclude<Phase, 'locked'>;
  eligibleServerCount: number;
  busy: boolean;
  authError: string;
  onProtonLogin: (username: string, password: string) => Promise<void>;
  onProtonVerifyTwoFa: (code: string) => Promise<void>;
  onProtonSignOut: () => Promise<void>;
  onRefreshCatalog: () => Promise<void>;
};

function ProtonAccountCard({
  phase,
  eligibleServerCount,
  busy,
  authError,
  onProtonLogin,
  onProtonVerifyTwoFa,
  onProtonSignOut,
  onRefreshCatalog,
}: ProtonAccountCardProps) {
  const { t } = useTranslation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [otp, setOtp] = useState('');

  async function handleLoginSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onProtonLogin(username.trim(), password);
    setPassword('');
  }

  async function handleTwoFaSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onProtonVerifyTwoFa(otp.trim());
    setOtp('');
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg font-semibold">{t('settings.protonTitle')}</CardTitle>
        <CardDescription>
          {phase === 'authenticated'
            ? t('settings.protonDescSignedIn')
            : phase === 'twofa'
              ? t('settings.protonDescTwoFa')
              : t('settings.protonDescSignedOut')}
        </CardDescription>
        <CardAction>
          <Badge
            variant={phase === 'authenticated' ? 'secondary' : 'outline'}
            className={phase === 'authenticated' ? 'bg-primary/12 text-primary' : undefined}
          >
            {phase === 'authenticated'
              ? t('settings.badgeSignedIn')
              : phase === 'twofa'
                ? t('settings.badgeTwoFa')
                : t('settings.badgeSignedOut')}
          </Badge>
        </CardAction>
      </CardHeader>

      <CardContent className="flex flex-col gap-5">
        {authError && (
          <Alert variant="destructive">
            <AlertTitle>{t('settings.authErrorTitle')}</AlertTitle>
            <AlertDescription>{authError}</AlertDescription>
          </Alert>
        )}

        {phase === 'login' && (
          <form
            id="settings-proton-login"
            onSubmit={(event) => {
              void handleLoginSubmit(event);
            }}
          >
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="settings-username">{t('settings.usernameLabel')}</FieldLabel>
                <Input
                  id="settings-username"
                  name="username"
                  autoComplete="username"
                  value={username}
                  onChange={(event) => {
                    setUsername(event.target.value);
                  }}
                  required
                />
              </Field>

              <Field>
                <FieldLabel htmlFor="settings-password">{t('settings.passwordLabel')}</FieldLabel>
                <InputGroup>
                  <InputGroupInput
                    id="settings-password"
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(event) => {
                      setPassword(event.target.value);
                    }}
                    required
                  />
                  <InputGroupAddon align="inline-end">
                    <InputGroupButton
                      size="icon-xs"
                      aria-label={
                        showPassword ? t('settings.hidePassword') : t('settings.showPassword')
                      }
                      onClick={() => {
                        setShowPassword((prev) => !prev);
                      }}
                    >
                      {showPassword ? <EyeOffIcon /> : <EyeIcon />}
                    </InputGroupButton>
                  </InputGroupAddon>
                </InputGroup>
              </Field>
            </FieldGroup>
          </form>
        )}

        {phase === 'twofa' && (
          <form
            id="settings-proton-twofa"
            onSubmit={(event) => {
              void handleTwoFaSubmit(event);
            }}
          >
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="settings-otp">{t('settings.otpLabel')}</FieldLabel>
                <InputOTP id="settings-otp" maxLength={6} value={otp} onChange={setOtp}>
                  <InputOTPGroup>
                    <InputOTPSlot index={0} />
                    <InputOTPSlot index={1} />
                    <InputOTPSlot index={2} />
                    <InputOTPSlot index={3} />
                    <InputOTPSlot index={4} />
                    <InputOTPSlot index={5} />
                  </InputOTPGroup>
                </InputOTP>
                <FieldDescription>{t('settings.otpHint')}</FieldDescription>
              </Field>
            </FieldGroup>
          </form>
        )}

        {phase === 'authenticated' && (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2.5 text-sm">
              <CheckCircle2Icon className="text-primary size-4 shrink-0" />
              <span className="font-medium">{t('settings.connectedSession')}</span>
            </div>
            <span className="text-muted-foreground text-sm tabular-nums">
              {t('settings.eligibleCount', { count: eligibleServerCount })}
            </span>
          </div>
        )}
      </CardContent>

      <CardFooter className="justify-between gap-2">
        {phase === 'login' && (
          <Button type="submit" form="settings-proton-login" disabled={busy} className="ml-auto">
            {busy ? <Spinner data-icon="inline-start" /> : <LogInIcon data-icon="inline-start" />}
            {busy ? t('settings.signingIn') : t('settings.signIn')}
          </Button>
        )}

        {phase === 'twofa' && (
          <>
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => {
                void onProtonSignOut();
              }}
            >
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="settings-proton-twofa" disabled={busy || otp.length < 6}>
              {busy && <Spinner data-icon="inline-start" />}
              {busy ? t('settings.verifyingCode') : t('settings.verifyCode')}
            </Button>
          </>
        )}

        {phase === 'authenticated' && (
          <>
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => {
                void onRefreshCatalog();
              }}
            >
              <RefreshCwIcon data-icon="inline-start" />
              {t('settings.refreshCatalog')}
            </Button>

            <AlertDialog>
              <AlertDialogTrigger
                render={
                  <Button variant="destructive" size="sm" disabled={busy}>
                    <LogOutIcon data-icon="inline-start" />
                    {t('settings.signOut')}
                  </Button>
                }
              />
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>{t('settings.signOutDialogTitle')}</AlertDialogTitle>
                  <AlertDialogDescription>{t('settings.signOutDialogDesc')}</AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>{t('common.cancel')}</AlertDialogCancel>
                  <AlertDialogAction
                    variant="destructive"
                    onClick={() => {
                      void onProtonSignOut();
                    }}
                  >
                    {t('settings.signOutConfirm')}
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </>
        )}
      </CardFooter>
    </Card>
  );
}

type SettingsViewProps = ProtonAccountCardProps & {
  gateway: GatewayStatus | undefined;
  tailnet: TailnetStatus | undefined;
  verifying: boolean;
  onApplyPolicy: (next: Policy) => Promise<void>;
  onLockConsole: () => Promise<void>;
};

export function SettingsView({
  phase,
  eligibleServerCount,
  gateway,
  tailnet,
  busy,
  verifying,
  authError,
  onProtonLogin,
  onProtonVerifyTwoFa,
  onProtonSignOut,
  onRefreshCatalog,
  onApplyPolicy,
  onLockConsole,
}: SettingsViewProps) {
  const { t } = useTranslation();
  const tailnetIpv4 = tailnet?.addresses.find((address) => !address.includes(':')) ?? '';
  const tailnetIpv6 = tailnet?.addresses.find((address) => address.includes(':')) ?? '';
  const consolePort = consolePortFromLocation(
    typeof window === 'undefined' ? undefined : window.location,
  );
  const proxyPort = gateway?.port ?? 8888;

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <ProtonAccountCard
        phase={phase}
        eligibleServerCount={eligibleServerCount}
        busy={busy}
        authError={authError}
        onProtonLogin={onProtonLogin}
        onProtonVerifyTwoFa={onProtonVerifyTwoFa}
        onProtonSignOut={onProtonSignOut}
        onRefreshCatalog={onRefreshCatalog}
      />

      {gateway && (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg font-semibold">{t('settings.policyTitle')}</CardTitle>
            <CardDescription>{t('settings.policyDesc')}</CardDescription>
          </CardHeader>

          <CardContent className="flex flex-col gap-5">
            <Field orientation="horizontal">
              <FieldContent>
                <FieldTitle>{t('settings.blockOffTitle')}</FieldTitle>
                <FieldDescription>
                  {gateway.policy.block_off
                    ? t('settings.blockOffDescTrue')
                    : t('settings.blockOffDescFalse')}
                </FieldDescription>
              </FieldContent>
              <Switch
                aria-label={t('settings.blockOffTitle')}
                checked={gateway.policy.block_off}
                disabled={verifying}
                onCheckedChange={(checked) => {
                  void onApplyPolicy({ ...gateway.policy, block_off: checked });
                }}
              />
            </Field>

            <Separator />

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-col gap-0.5">
                <span className="text-sm font-medium">{t('settings.emergencyTitle')}</span>
                <span className="text-muted-foreground text-sm">{t('settings.emergencyDesc')}</span>
              </div>
              <Button
                variant="outline"
                size="sm"
                disabled={verifying || gateway.policy.mode === 'blocked'}
                onClick={() => {
                  void onApplyPolicy({ ...gateway.policy, mode: 'blocked' });
                }}
              >
                <ShieldOffIcon data-icon="inline-start" />
                {gateway.policy.mode === 'blocked'
                  ? t('settings.alreadyBlocked')
                  : t('settings.blockAllTraffic')}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">{t('settings.tailscaleTitle')}</CardTitle>
          <CardDescription>{t('settings.tailscaleDesc')}</CardDescription>
        </CardHeader>

        <CardContent className="flex flex-col gap-5">
          {tailnet?.state === 'NeedsLogin' && tailnet.login_url && (
            <Alert>
              <InfoIcon />
              <AlertTitle>{t('settings.tailscaleRegisterTitle')}</AlertTitle>
              <AlertDescription className="flex flex-col gap-3">
                <span>{t('settings.tailscaleRegisterDesc')}</span>
                <div>
                  <Button
                    size="sm"
                    render={<a href={tailnet.login_url} target="_blank" rel="noreferrer" />}
                    nativeButton={false}
                  >
                    {t('overview.tailscaleSignInButton')}
                    <ExternalLinkIcon data-icon="inline-end" />
                  </Button>
                </div>
              </AlertDescription>
            </Alert>
          )}

          {tailnet?.state === 'Running' && tailnet.advertising && !tailnet.available && (
            <Alert>
              <InfoIcon />
              <AlertTitle>{t('settings.tailscaleApproveTitle')}</AlertTitle>
              <AlertDescription className="flex flex-col gap-3">
                <span>{t('settings.tailscaleApproveDesc')}</span>
                <div>
                  <Button
                    size="sm"
                    variant="outline"
                    render={
                      <a
                        href="https://login.tailscale.com/admin/machines"
                        target="_blank"
                        rel="noreferrer"
                      />
                    }
                    nativeButton={false}
                  >
                    {t('settings.openTailscaleMachines')}
                    <ExternalLinkIcon data-icon="inline-end" />
                  </Button>
                </div>
              </AlertDescription>
            </Alert>
          )}

          <FieldGroup>
            {(tailnetIpv4 || tailnetIpv6) && (
              <Field>
                <FieldLabel>{t('settings.tailnetAddressesLabel')}</FieldLabel>
                <div className="flex flex-col gap-2.5">
                  {tailnetIpv4 && (
                    <CopyField prefix="IPv4" label="Tailscale IPv4" value={tailnetIpv4} />
                  )}
                  {tailnetIpv6 && (
                    <CopyField prefix="IPv6" label="Tailscale IPv6" value={tailnetIpv6} />
                  )}
                </div>
              </Field>
            )}

            <Field>
              <FieldLabel>{t('settings.proxyAddressesLabel')}</FieldLabel>
              <div className="flex flex-col gap-2.5">
                <CopyField
                  prefix={t('settings.localPrefix')}
                  label={t('settings.proxyAddressesLabel')}
                  value={`http://127.0.0.1:${proxyPort}`}
                />
                {tailnetIpv4 && (
                  <CopyField
                    prefix={t('settings.tailnetPrefix')}
                    label={t('settings.proxyAddressesLabel')}
                    value={tailnetProxyUrl(tailnetIpv4)}
                  />
                )}
              </div>
            </Field>

            <Field>
              <FieldLabel>{t('settings.sshForwardLabel')}</FieldLabel>
              <CopyField
                label={t('settings.sshForwardLabel')}
                value={`ssh -NT -L 127.0.0.1:${consolePort}:127.0.0.1:${consolePort} -L 127.0.0.1:${proxyPort}:127.0.0.1:${proxyPort} user@linux-host`}
              />
            </Field>
          </FieldGroup>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg font-semibold">{t('settings.consoleTitle')}</CardTitle>
          <CardDescription>{t('settings.consoleDesc')}</CardDescription>
        </CardHeader>

        <CardContent>
          <Field>
            <FieldLabel>{t('settings.retrieveTokenLabel')}</FieldLabel>
            <CopyField
              label={t('unlock.helpCommandLabel')}
              value="docker compose exec console gateway access"
            />
          </Field>
        </CardContent>

        <CardFooter className="justify-between gap-2">
          <span className="text-muted-foreground text-xs">{t('settings.lockHint')}</span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void onLockConsole();
            }}
          >
            <LockIcon data-icon="inline-start" />
            {t('settings.lockConsole')}
          </Button>
        </CardFooter>
      </Card>
    </div>
  );
}
