import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, ListFilter, LoaderCircle, LockKeyhole, WandSparkles } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Field, FieldGroup, FieldLabel } from '@/components/ui/field';
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { countryName } from '@/lib/format';
import { type Status, catalogSchema, get, post } from '@/lib/gateway';
import { Notice } from './Notice';
import { ServerDirectory } from './ServerDirectory';

export function Routing({ status, vpnConnected }: { status: Status; vpnConnected: boolean }) {
  const [draft, setDraft] = useState<{
    country: string;
    mode: string;
    server: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState('');
  const client = useQueryClient();
  const choice = draft ?? {
    country: status.policy.country,
    mode: status.policy.server ? 'pin' : 'auto',
    server: status.policy.server,
  };
  const catalog = useQuery({
    queryKey: ['servers', choice.country, status.updated],
    queryFn: ({ signal }) =>
      get('servers?country=' + encodeURIComponent(choice.country), catalogSchema, signal),
    staleTime: 300000,
  });
  const rows = catalog.data?.servers ?? [];
  const countries = catalog.data?.countries ?? [choice.country];
  const dirty =
    choice.country !== status.policy.country ||
    (choice.mode === 'pin' ? choice.server : '') !== status.policy.server;

  function edit(next: typeof choice) {
    setDraft(next);
    setResult('');
    setError('');
  }

  async function apply() {
    setBusy(true);
    setError('');
    setResult('');
    try {
      await post('policy', {
        country: choice.country,
        server: choice.mode === 'pin' ? choice.server : '',
      });
      await client.invalidateQueries({ queryKey: ['status'] });
      setDraft(null);
      setResult('Route applied and verified on IPv4 and IPv6.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not apply route.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="control-grid">
      <section className="panel policy">
        <header>
          <div className="tile-icon">
            <ListFilter />
          </div>
          <h2>Routing policy</h2>
        </header>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void apply();
          }}
        >
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="country">Exit country</FieldLabel>
              <NativeSelect
                id="country"
                disabled={busy || catalog.isPending}
                value={choice.country}
                onChange={(e) => edit({ ...choice, country: e.target.value, server: '' })}
              >
                {countries.map((code) => (
                  <NativeSelectOption key={code} value={code}>
                    {countryName(code)} ({code})
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field>
              <FieldLabel id="mode-label">Server selection</FieldLabel>
              <ToggleGroup
                type="single"
                aria-labelledby="mode-label"
                value={choice.mode}
                disabled={busy}
                onValueChange={(mode) => {
                  if (mode) {
                    edit({ ...choice, mode });
                  }
                }}
              >
                <ToggleGroupItem value="auto">
                  <WandSparkles />
                  Automatic
                </ToggleGroupItem>
                <ToggleGroupItem value="pin">
                  <LockKeyhole />
                  Pinned
                </ToggleGroupItem>
              </ToggleGroup>
            </Field>
            {choice.mode === 'pin' ? (
              <Field>
                <FieldLabel htmlFor="server">Pinned server</FieldLabel>
                <NativeSelect
                  id="server"
                  value={choice.server}
                  disabled={busy}
                  onChange={(e) => edit({ ...choice, server: e.target.value })}
                >
                  <NativeSelectOption value="">Select a server</NativeSelectOption>
                  {rows.map((s) => (
                    <NativeSelectOption key={s.name} value={s.name}>
                      {s.name} Â· {s.load}%
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </Field>
            ) : (
              <p className="policy-note">
                Uses Protonâ€™s reported load to choose a server in the selected country.
              </p>
            )}
            {error && <Notice message={error} />}
            <Button
              type="submit"
              disabled={
                busy ||
                !dirty ||
                catalog.isError ||
                catalog.isPending ||
                (choice.mode === 'pin' && !rows.some((s) => s.name === choice.server))
              }
            >
              {busy ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}
              {busy ? 'Verifying routeâ€¦' : 'Apply route'}
            </Button>
            {result && (
              <p role="status" className="success-note">
                {result}
              </p>
            )}
          </FieldGroup>
        </form>
      </section>
      <div className="directory-wrap">
        {catalog.isError && <Notice message={catalog.error.message} />}
        <ServerDirectory
          key={choice.country}
          country={choice.country}
          rows={rows}
          active={vpnConnected ? status.active.name : ''}
          selected={choice.mode === 'pin' ? choice.server : ''}
          disabled={busy}
          loading={catalog.isPending}
          onPick={(server) => edit({ ...choice, mode: 'pin', server })}
        />
      </div>
    </div>
  );
}
