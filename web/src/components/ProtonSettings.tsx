import { useQuery } from '@tanstack/react-query';
import { ShieldCheck } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { accountSchema, get } from '@/lib/gateway';
import { Notice } from './Notice';
import { ProtonAccountForm } from './ProtonAccountForm';
import { Tailnet } from './Tailnet';

export function ProtonSettings({
  configured,
  refresh,
}: {
  configured: boolean;
  refresh: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const account = useQuery({
    queryKey: ['proton-account'],
    queryFn: ({ signal }) => get('proton', accountSchema, signal),
    retry: 1,
  });
  return (
    <main className="shell">
      <h1>Settings</h1>
      <Tailnet />
      <section className="panel provider-card">
        <div className="tile-icon">
          <ShieldCheck />
        </div>
        <h2>Proton VPN</h2>
        <p className="muted">VPN provider for the exit node and app proxy.</p>
        {account.isError ? (
          <Notice message={account.error.message} />
        ) : !account.data ? (
          <p role="status">Reading accountâ€¦</p>
        ) : (
          <>
            <dl className="provider-meta">
              <div>
                <dt>Session</dt>
                <dd>{account.data.signed_in ? 'Saved on this gateway' : 'Sign-in required'}</dd>
              </div>
              {account.data.account && (
                <div>
                  <dt>Account</dt>
                  <dd>{account.data.account}</dd>
                </div>
              )}
            </dl>
            {!editing && (
              <Button onClick={() => setEditing(true)}>
                {configured ? 'Reconnect account' : 'Connect account'}
              </Button>
            )}
            {editing && (
              <ProtonAccountForm
                configured={configured}
                account={account.data.account}
                cancel={() => setEditing(false)}
                onComplete={() => {
                  setEditing(false);
                  void account.refetch();
                  refresh();
                }}
              />
            )}
          </>
        )}
      </section>
    </main>
  );
}
