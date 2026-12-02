import { ArrowRight, Eye, EyeOff, LoaderCircle } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { ApiError, post } from '@/lib/gateway';
import { Notice } from './Notice';

export function ProtonAccountForm({
  onComplete,
  configured,
  account,
  cancel,
}: {
  onComplete: () => void;
  configured: boolean;
  account: string;
  cancel: () => void;
}) {
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [codeError, setCodeError] = useState('');
  const [issues, setIssues] = useState<Record<string, string>>({});

  function validate(input: HTMLInputElement) {
    if (input.name === 'country' && !/^[A-Za-z]{2}$/.test(input.value)) {
      return 'Enter a two-letter country code.';
    }
    if (input.name === 'username' && !input.value.trim()) {
      return 'Enter your Proton username or email.';
    }
    if (input.name === 'password' && !input.value) {
      return 'Enter your Proton password.';
    }
    return '';
  }

  function checkField(input: HTMLInputElement) {
    setIssues((previous) => ({ ...previous, [input.name]: validate(input) }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const inputs = Array.from(form.querySelectorAll('input'));
    const firstInvalid = inputs.find((input) => validate(input));
    if (firstInvalid) {
      setIssues(Object.fromEntries(inputs.map((input) => [input.name, validate(input)])));
      firstInvalid.focus();
      return;
    }
    const fields = Object.fromEntries(new FormData(form));
    setPending(true);
    setError('');
    setCodeError('');
    try {
      await post(configured ? 'proton/reconnect' : 'setup', fields);
      form.reset();
      onComplete();
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Setup failed. Please try again.';
      if (e instanceof ApiError && e.status === 422 && /authenticator/i.test(message)) {
        setCodeError(message);
        const code = form.elements.namedItem('code');
        if (code instanceof HTMLInputElement) {
          code.value = '';
          code.focus();
        }
      } else {
        setError(message);
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="provider-form">
      <form
        noValidate
        onSubmit={(event) => void submit(event)}
        onBlur={(e) => {
          if (e.target instanceof HTMLInputElement) {
            checkField(e.target);
          }
        }}
        onChange={(e) => {
          if (e.target instanceof HTMLInputElement && issues[e.target.name]) {
            checkField(e.target);
          }
        }}
      >
        <FieldGroup>
          <Field data-invalid={Boolean(issues.username)}>
            <FieldLabel htmlFor="username">Username or email</FieldLabel>
            <Input
              id="username"
              defaultValue={account}
              readOnly={configured && Boolean(account)}
              aria-invalid={Boolean(issues.username)}
              aria-errormessage={issues.username ? 'username-error' : undefined}
              name="username"
              autoComplete="username"
              required
            />
            {issues.username && (
              <span className="field-error" id="username-error">
                {issues.username}
              </span>
            )}
          </Field>
          <Field data-invalid={Boolean(issues.password)}>
            <FieldLabel htmlFor="password">Password</FieldLabel>
            <div className="input-action">
              <Input
                id="password"
                aria-invalid={Boolean(issues.password)}
                aria-errormessage={issues.password ? 'password-error' : undefined}
                name="password"
                autoComplete="current-password"
                type={visible ? 'text' : 'password'}
                required
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={visible ? 'Hide password' : 'Show password'}
                aria-pressed={visible}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </Button>
            </div>
            {issues.password && (
              <span className="field-error" id="password-error">
                {issues.password}
              </span>
            )}
          </Field>
          <Field data-invalid={Boolean(codeError)}>
            <FieldLabel htmlFor="code">
              Authenticator code <small>If enabled</small>
            </FieldLabel>
            <Input
              id="code"
              name="code"
              autoComplete="one-time-code"
              inputMode="numeric"
              aria-invalid={Boolean(codeError)}
              aria-describedby={codeError ? 'code-error' : undefined}
            />
            {codeError && (
              <span id="code-error" role="alert">
                {codeError}
              </span>
            )}
          </Field>
          {!configured && (
            <Field data-invalid={Boolean(issues.country)}>
              <FieldLabel htmlFor="initial-country">Initial country</FieldLabel>
              <Input
                id="initial-country"
                aria-invalid={Boolean(issues.country)}
                aria-errormessage={issues.country ? 'country-error' : undefined}
                name="country"
                defaultValue="KR"
                minLength={2}
                maxLength={2}
                pattern="[a-zA-Z]{2}"
                aria-describedby="country-hint"
                required
              />
              <FieldDescription id="country-hint">
                Two-letter country code, for example KR, JP or US.
              </FieldDescription>
              {issues.country && (
                <span className="field-error" id="country-error">
                  {issues.country}
                </span>
              )}
            </Field>
          )}
          {error && <Notice message={error} />}
          {!window.isSecureContext && (
            <Notice message="Open setup over HTTPS or an SSH tunnel to localhost." />
          )}
          <Button type="submit" disabled={pending || !window.isSecureContext}>
            {pending ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}
            {pending ? 'Signing inâ€¦' : configured ? 'Reconnect account' : 'Connect account'}
          </Button>
          <Button type="button" variant="ghost" disabled={pending} onClick={cancel}>
            Cancel
          </Button>
        </FieldGroup>
      </form>
    </div>
  );
}
