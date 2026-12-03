import { useMutation, useQueryClient } from '@tanstack/react-query';
import type { Status } from '@/lib/gateway';
import { Button } from '@/components/ui/button';
import { post } from '@/lib/gateway';
import { Notice } from './Notice';

export function PowerControl({ status, stale }: { status: Status; stale: boolean }) {
  const client = useQueryClient();
  const { power, egress } = status;
  const change = useMutation({
    mutationFn: (next: Partial<Status['power']> & { expected_block_when_off?: boolean }) =>
      post('power', next),
    onSettled: () => client.invalidateQueries({ queryKey: ['status'] }),
  });
  const label = {
    direct: 'Server internet connection',
    vpn: status.healthy ? 'Proton VPN' : 'Proton route unverified',
    blocked: 'Internet blocked',
    unknown: 'Egress unavailable',
  }[egress];
  return (
    <section className="panel provider-card">
      <h2>Internet connection</h2>
      <p role="status">{stale ? 'Current internet route unavailable' : label}</p>
      <label>
        <input
          type="checkbox"
          checked={power.block_when_off}
          disabled={change.isPending}
          onChange={(e) => change.mutate({ block_when_off: e.target.checked })}
        />{' '}
        Block internet when VPN is off
      </label>
      <p>
        {power.block_when_off
          ? 'Turning off the VPN blocks exit node and proxy traffic.'
          : 'Turning off the VPN sends exit node and proxy traffic through the server’s internet connection.'}
      </p>
      <Button
        disabled={change.isPending}
        onClick={() =>
          change.mutate(
            power.vpn
              ? { vpn: false, expected_block_when_off: power.block_when_off }
              : { vpn: true },
          )
        }
      >
        {power.vpn ? 'Turn VPN off' : 'Turn VPN on'}
      </Button>
      {change.isError && <Notice message={change.error.message} />}
    </section>
  );
}
