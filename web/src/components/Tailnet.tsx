import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { get, tailnetSchema } from '@/lib/gateway';
import { Notice } from './Notice';

export function Tailnet() {
  const query = useQuery({
    queryKey: ['tailnet'],
    queryFn: ({ signal }) => get('tailnet', tailnetSchema, signal),
    refetchInterval: 5000,
    retry: false,
  });
  const [copy, setCopy] = useState('');
  const node = query.data;
  return (
    <section className="panel provider-card">
      <h2>Tailscale</h2>
      {query.isError ? (
        <Notice message={query.error.message} />
      ) : (
        <p role="status">
          {node?.state === 'Running'
            ? 'Connected to your tailnet'
            : node?.state === 'NeedsLogin'
              ? 'Device sign-in required'
              : (node?.state ?? 'Checking device')}
        </p>
      )}
      {node?.login_url && (
        <a href={node.login_url} target="_blank" rel="noreferrer">
          Connect this device to Tailscale
        </a>
      )}
      {node?.state === 'Running' && (
        <>
          <p>
            {node.exit_available ? 'Exit node available.' : 'Check exit route approval.'} Manage
            access in the{' '}
            <a href="https://login.tailscale.com/admin/machines" target="_blank" rel="noreferrer">
              Tailscale admin console
            </a>
            .
          </p>
          {node.proxy && (
            <div className="address">
              <code>{node.proxy}</code>
              <Button
                variant="outline"
                onClick={() => {
                  void navigator.clipboard.writeText(node.proxy).then(
                    () => setCopy('Copied'),
                    () => setCopy('Select the address to copy'),
                  );
                }}
              >
                Copy proxy address
              </Button>
              <span role="status">{copy}</span>
            </div>
          )}
        </>
      )}
    </section>
  );
}
