import { ChevronDownIcon, EyeIcon, EyeOffIcon, KeyRoundIcon, ShieldCheckIcon } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CopyField } from '@/components/copy-field';
import { HeaderControls } from '@/components/header-controls';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from '@/components/ui/input-group';
import { Spinner } from '@/components/ui/spinner';

type UnlockScreenProps = {
  busy: boolean;
  error: string;
  onUnlock: (token: string) => Promise<void>;
};

export function UnlockScreen({ busy, error, onUnlock }: UnlockScreenProps) {
  const { t } = useTranslation();
  const [token, setToken] = useState('');
  const [revealed, setRevealed] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = token.trim();
    if (!trimmed) {
      return;
    }

    await onUnlock(trimmed);
    setToken('');
  }

  return (
    <div className="bg-background flex min-h-dvh flex-col">
      <header className="flex h-16 items-center justify-between px-4 sm:px-6">
        <div className="font-heading flex items-center gap-3 text-base font-semibold tracking-tight">
          <span className="bg-primary text-primary-foreground flex size-9 items-center justify-center rounded-xl">
            <ShieldCheckIcon className="size-5" />
          </span>
          <span>{t('brand')}</span>
        </div>

        <div className="flex items-center gap-1">
          <HeaderControls />
        </div>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 pb-20">
        <Card className="w-full max-w-md">
          <CardHeader className="gap-2">
            <CardTitle className="text-2xl font-semibold tracking-tight">
              {t('unlock.title')}
            </CardTitle>
            <CardDescription>{t('unlock.description')}</CardDescription>
          </CardHeader>

          <CardContent className="flex flex-col gap-5">
            {error && (
              <Alert variant="destructive">
                <AlertTitle>{t('unlock.errorTitle')}</AlertTitle>
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}

            <form
              id="unlock-form"
              onSubmit={(event) => {
                void handleSubmit(event);
              }}
            >
              <FieldGroup>
                <Field data-invalid={Boolean(error) || undefined}>
                  <FieldLabel htmlFor="console-token">{t('unlock.tokenLabel')}</FieldLabel>
                  <InputGroup>
                    <InputGroupInput
                      id="console-token"
                      name="token"
                      type={revealed ? 'text' : 'password'}
                      value={token}
                      onChange={(event) => {
                        setToken(event.target.value);
                      }}
                      placeholder={t('unlock.tokenPlaceholder')}
                      autoComplete="current-password"
                      spellCheck={false}
                      autoCapitalize="none"
                      aria-invalid={Boolean(error) || undefined}
                      required
                    />
                    <InputGroupAddon align="inline-end">
                      <InputGroupButton
                        size="icon-xs"
                        aria-label={revealed ? t('unlock.hideToken') : t('unlock.showToken')}
                        onClick={() => {
                          setRevealed((current) => !current);
                        }}
                      >
                        {revealed ? <EyeOffIcon /> : <EyeIcon />}
                      </InputGroupButton>
                    </InputGroupAddon>
                  </InputGroup>
                  <FieldDescription>{t('unlock.tokenHint')}</FieldDescription>
                </Field>
              </FieldGroup>
            </form>

            <Collapsible open={helpOpen} onOpenChange={setHelpOpen}>
              <CollapsibleTrigger
                render={
                  <Button variant="ghost" size="sm" className="w-full justify-between px-2" />
                }
              >
                <span>{t('unlock.helpTrigger')}</span>
                <ChevronDownIcon
                  data-icon="inline-end"
                  className={helpOpen ? 'rotate-180 transition-transform' : 'transition-transform'}
                />
              </CollapsibleTrigger>
              <CollapsibleContent className="pt-2">
                <div className="bg-muted/60 flex flex-col gap-2.5 rounded-xl p-3.5">
                  <p className="text-muted-foreground text-xs">{t('unlock.helpBody')}</p>
                  <CopyField
                    label={t('unlock.helpCommandLabel')}
                    value="docker compose exec console gateway access"
                  />
                </div>
              </CollapsibleContent>
            </Collapsible>
          </CardContent>

          <CardFooter>
            <Button type="submit" form="unlock-form" disabled={busy} className="w-full">
              {busy ? (
                <Spinner data-icon="inline-start" />
              ) : (
                <KeyRoundIcon data-icon="inline-start" />
              )}
              {busy ? t('unlock.submitting') : t('unlock.submit')}
            </Button>
          </CardFooter>
        </Card>
      </main>
    </div>
  );
}
