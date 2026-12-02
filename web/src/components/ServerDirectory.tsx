import { ArrowDownUp, Check, ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { useState } from 'react';
import type { Server } from '@/lib/gateway';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { countryName } from '@/lib/format';
import { LoadMeter } from './LoadMeter';

type Props = {
  country: string;
  rows: Server[];
  active: string;
  selected: string;
  loading: boolean;
  disabled: boolean;
  onPick: (name: string) => void;
};

const pageSize = 7;

export function ServerDirectory({
  country,
  rows,
  active,
  selected,
  loading,
  disabled,
  onPick,
}: Props) {
  const [search, setSearch] = useState('');
  const [desc, setDesc] = useState(false);
  const [page, setPage] = useState(0);
  const query = search.trim().toLowerCase();
  const filtered = rows
    .filter((s) => [s.name, s.city, s.endpoint].some((v) => v.toLowerCase().includes(query)))
    .sort(
      (a, b) =>
        (desc ? b.load - a.load : a.load - b.load) ||
        a.name.localeCompare(b.name, 'en', { numeric: true }),
    );
  const last = Math.max(0, Math.ceil(filtered.length / pageSize) - 1);
  const current = Math.min(last, page);
  const visible = filtered.slice(current * pageSize, (current + 1) * pageSize);
  return (
    <section className="panel directory">
      <header>
        <div>
          <h2>Server directory</h2>
          <p className="muted">
            {countryName(country)} ·{' '}
            {loading ? 'Loading servers…' : rows.length.toLocaleString() + ' eligible servers'}
          </p>
        </div>
        <label className="search">
          <Search size={15} />
          <Input
            type="search"
            aria-label="Search servers"
            placeholder="Find a server…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(0);
            }}
          />
        </label>
      </header>
      <div className="directory-table">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Server</TableHead>
              <TableHead>City</TableHead>
              <TableHead aria-sort={desc ? 'descending' : 'ascending'}>
                <button
                  className="sort"
                  onClick={() => {
                    setDesc(!desc);
                    setPage(0);
                  }}
                >
                  Load <ArrowDownUp size={12} />
                </button>
              </TableHead>
              <TableHead className="pick-col">
                <span className="sr-only">Selection</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visible.map((s) => (
              <TableRow key={s.name}>
                <TableCell data-city={s.city}>
                  <span className="node-name">
                    {s.name}
                    {active === s.name && <i aria-label="Active server" title="Active server" />}
                  </span>
                </TableCell>
                <TableCell>{s.city || '—'}</TableCell>
                <TableCell>
                  <LoadMeter compact value={s.load} />
                </TableCell>
                <TableCell>
                  <Button
                    size="sm"
                    variant={s.name === selected ? 'secondary' : 'ghost'}
                    disabled={disabled}
                    aria-label={'Select ' + s.name}
                    aria-pressed={s.name === selected}
                    onClick={() => onPick(s.name)}
                  >
                    {s.name === selected ? <Check /> : 'Select'}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {!visible.length && (
        <p className="empty" role="status">
          {loading
            ? 'Loading catalog…'
            : query
              ? 'No servers match your search.'
              : 'No eligible servers available.'}
        </p>
      )}
      <footer>
        <span>
          {filtered.length ? current * pageSize + 1 : 0}–
          {Math.min((current + 1) * pageSize, filtered.length)} of{' '}
          {filtered.length.toLocaleString()}
        </span>
        <div>
          <Button
            size="icon"
            variant="outline"
            aria-label="Previous page"
            disabled={current === 0}
            onClick={() => setPage(current - 1)}
          >
            <ChevronLeft />
          </Button>
          <Button
            size="icon"
            variant="outline"
            aria-label="Next page"
            disabled={current >= last}
            onClick={() => setPage(current + 1)}
          >
            <ChevronRight />
          </Button>
        </div>
      </footer>
    </section>
  );
}
