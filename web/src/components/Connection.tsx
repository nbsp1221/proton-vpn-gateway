import { Activity, Check, Copy, Globe2, Radio, ShieldCheck, Waypoints } from 'lucide-react';
import { useState } from 'react';
import type { Status } from '@/lib/gateway';
import { Button } from '@/components/ui/button';
import { countryName, timestamp } from '@/lib/format';
import { LoadMeter } from './LoadMeter';

function Address({ label, value }: { label: string; value: string }) {
  const [feedback, setFeedback] = useState('');

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setFeedback('Copied');
    } catch {
      setFeedback('Select the address to copy');
    }
  }

  return (
    <div className="address">
      <span className="protocol">{label}</span>
      <code>{value || 'Awaiting verification'}</code>
      {value && (
        <Button
          type="button"
          size="icon"
          variant="ghost"
          aria-label={'Copy ' + label + ' address'}
          onClick={() => void copy()}
        >
          {feedback === 'Copied' ? <Check /> : <Copy />}
        </Button>
      )}
      {feedback && <small role="status">{feedback}</small>}
    </div>
  );
}

export function Connection({ status, stale }: { status: Status; stale: boolean }) {
  const { active } = status;
  return (
    <div className="overview-grid">
      {status.power.vpn && (
        <section className="route-hero" aria-labelledby="active-title">
          <div className="hero-label">
            <span>
              <Waypoints size={17} /> Active route
            </span>
            <span className="health" data-ok={status.healthy && !stale}>
              <i />
              {stale ? 'Status unavailable' : status.healthy ? 'Connected' : 'Unverified'}
            </span>
          </div>
          <div className="hero-main">
            <div>
              <h2 id="active-title">{countryName(active.country) || 'Connecting'}</h2>
              <div className="server-line">
                <code>{active.name || 'â€”'}</code>
                {active.city && (
                  <>
                    <i />
                    {active.city}
                  </>
                )}
                <i />
                <span>{status.policy.server ? 'Pinned' : 'Automatic'}</span>
              </div>
            </div>
            <LoadMeter value={status.active_load ?? undefined} />
          </div>
          <div className="path-line">
            <Radio /> Exit / proxy <span />
            <ShieldCheck /> WireGuard <span />
            <Globe2 /> Proton VPN
          </div>
        </section>
      )}
      <section className="panel addresses">
        <header>
          <div className="tile-icon">
            <Globe2 />
          </div>
          <h2>Public egress</h2>
        </header>
        <Address key={'4' + status.ipv4} label="IPv4" value={status.ipv4} />
        <Address key={'6' + status.ipv6} label="IPv6" value={status.ipv6} />
        <p className="last-check">
          <Activity size={14} /> Last verified <time>{timestamp(status.verified)}</time>
        </p>
      </section>
    </div>
  );
}
