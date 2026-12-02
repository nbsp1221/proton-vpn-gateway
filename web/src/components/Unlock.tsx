import { KeyRound, ShieldCheck } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { post } from '@/lib/gateway';
import { Notice } from './Notice';
import { Button } from './ui/button';
import { Field, FieldLabel } from './ui/field';
import { Input } from './ui/input';

export function Unlock({ done }: { done: () => void }) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const value = new FormData(form).get('token');
    const token = typeof value === 'string' ? value.trim() : '';
    setBusy(true);
    setError('');
    try {
      await post('session/login', { token });
      form.reset();
      done();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not unlock console.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="unlock-screen">
      <section className="panel unlock-panel">
        <div className="brand">
          <span className="brand-icon">
            <ShieldCheck />
          </span>
          Proton VPN Gateway
        </div>
        <h1>Unlock console</h1>
        <p className="muted">Enter this gatewayâ€™s console access token.</p>
        <form onSubmit={(event) => void submit(event)}>
          <Field>
            <FieldLabel htmlFor="access-token">Console access token</FieldLabel>
            <Input
              id="access-token"
              name="token"
              type="password"
              required
              autoComplete="current-password"
              spellCheck={false}
              autoCapitalize="none"
            />
          </Field>
          {error && <Notice message={error} />}
          {!window.isSecureContext && <Notice message="Use HTTPS or an SSH tunnel to localhost." />}
          <Button disabled={busy || !window.isSecureContext}>
            <KeyRound />
            {busy ? 'Unlockingâ€¦' : 'Unlock console'}
          </Button>
        </form>
        <details>
          <summary>Where do I find my token?</summary>
          <p>Run this in the gatewayâ€™s Compose directory on the server.</p>
          <code>docker compose exec web gateway admin-token</code>
        </details>
      </section>
    </main>
  );
}
