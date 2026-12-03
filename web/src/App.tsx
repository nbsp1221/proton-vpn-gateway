import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, LogOut, RefreshCw, Settings2, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Connection } from '@/components/Connection';
import { Notice } from '@/components/Notice';
import { PowerControl } from '@/components/PowerControl';
import { ProtonSettings } from '@/components/ProtonSettings';
import { Routing } from '@/components/Routing';
import { Tailnet } from '@/components/Tailnet';
import { Unlock } from '@/components/Unlock';
import { Button } from '@/components/ui/button';
import { timestamp } from '@/lib/format';
import { get, getStatus, post, sessionSchema } from '@/lib/gateway';

export default function App() {
  const client = useQueryClient();
  const session = useQuery({
    queryKey: ['console-session'],
    queryFn: ({ signal }) => get('session', sessionSchema, signal),
    retry: 1,
  });
  useEffect(() => {
    function lock() {
      void client.cancelQueries();
      client.setQueryData(['console-session'], { unlocked: false });
      client.removeQueries({
        predicate: (q) => q.queryKey[0] !== 'console-session',
      });
    }

    window.addEventListener('console-locked', lock);
    return () => window.removeEventListener('console-locked', lock);
  }, [client]);
  if (session.isError) {
    return (
      <main className="shell">
        <Notice message={session.error.message} />
        <Button onClick={() => void session.refetch()}>Retry</Button>
      </main>
    );
  }
  if (!session.data) {
    return (
      <main className="shell" role="status">
        Opening consoleâ€¦
      </main>
    );
  }
  if (!session.data.unlocked) {
    return <Unlock done={() => void session.refetch()} />;
  }
  return <Console />;
}

function Console() {
  const [settings, setSettings] = useState(location.hash === '#settings');
  useEffect(() => {
    const changed = () => setSettings(location.hash === '#settings');

    window.addEventListener('hashchange', changed);
    return () => window.removeEventListener('hashchange', changed);
  }, []);
  const [error, setError] = useState('');

  async function logout() {
    try {
      await post('session/logout', {});
      location.hash = '';
      window.dispatchEvent(new Event('console-locked'));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sign out failed.');
    }
  }

  const query = useQuery({
    queryKey: ['status'],
    queryFn: ({ signal }) => getStatus(signal),
    refetchInterval: 10000,
    retry: 1,
  });
  const status = query.data;
  return (
    <>
      <header className="mast">
        <div className="mast-inner">
          <div className="brand">
            <span className="brand-icon">
              <ShieldCheck />
            </span>
            Proton VPN Gateway
          </div>
          <nav className="console-nav" aria-label="Console">
            {status && !settings && (
              <Button
                size="sm"
                variant="outline"
                disabled={query.isFetching}
                onClick={() => void query.refetch()}
              >
                <RefreshCw className={query.isFetching ? 'animate-spin' : ''} />
                Refresh
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                location.hash = settings ? '' : 'settings';
              }}
            >
              {settings ? <ArrowLeft /> : <Settings2 />}
              {settings ? 'Overview' : 'Settings'}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => void logout()}>
              <LogOut />
              Sign out
            </Button>
          </nav>
        </div>
      </header>
      {error && (
        <div className="shell">
          <Notice message={error} />
        </div>
      )}
      {query.isError && (
        <div className="shell error-wrap">
          <Notice message={'Gateway status unavailable. ' + query.error.message} />
        </div>
      )}
      {status === undefined ? (
        <main className="shell">
          <p role="status">{query.isPending ? 'Opening gatewayâ€¦' : 'Waiting to reconnectâ€¦'}</p>
        </main>
      ) : settings ? (
        <ProtonSettings configured={status !== null} refresh={() => void query.refetch()} />
      ) : status === null ? (
        <main className="shell">
          <h1>Gateway overview</h1>
          <Tailnet />
          <section className="panel provider-card">
            <ShieldCheck />
            <h2>Connect Proton VPN</h2>
            <p>Link your VPN account in Settings to choose the first exit route.</p>
            <Button
              onClick={() => {
                location.hash = 'settings';
              }}
            >
              <Settings2 />
              Open Settings
            </Button>
          </section>
        </main>
      ) : (
        <main className="shell">
          <div className="page-heading">
            <h1>Gateway overview</h1>
            <p>
              Catalog updated <time>{timestamp(status.updated)}</time>
            </p>
          </div>
          <PowerControl status={status} />
          <Tailnet />
          <Connection status={status} stale={query.isError} />
          {status.power.vpn &&
            !status.healthy &&
            !status.verified.startsWith('0001') &&
            !status.message && (
              <Notice message="The last route check failed. Waiting for a verified connection." />
            )}
          {status.power.vpn && !status.healthy && status.verified.startsWith('0001') && (
            <p className="bootstrap-note" role="status">
              Verifying the Proton connection over IPv4 and IPv6.
            </p>
          )}
          {status.message && (
            <p className="bootstrap-note" role="status">
              {status.message}
            </p>
          )}
          {status.power.vpn && <Routing status={status} />}
        </main>
      )}
    </>
  );
}
