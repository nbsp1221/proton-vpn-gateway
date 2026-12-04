import type { ParseKeys } from 'i18next';
import {
  ArrowDownIcon,
  ArrowUpDownIcon,
  ArrowUpIcon,
  CheckIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ChevronsLeftIcon,
  ChevronsRightIcon,
  LockIcon,
  SearchIcon,
  ServerIcon,
  SparklesIcon,
  XIcon,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { GatewayStatus, Policy, Server } from '@/api';
import { ServerLoadInline, ServerLoadLegend, getLoadTier } from '@/components/server-load';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from '@/components/ui/empty';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from '@/components/ui/input-group';
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Spinner } from '@/components/ui/spinner';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { countryLabel } from '@/i18n';

type ServersViewProps = {
  protonConnected: boolean;
  gateway: GatewayStatus | undefined;
  servers: Server[];
  verifying: boolean;
  onApplyPolicy: (next: Policy) => Promise<void>;
  onOpenSettings: () => void;
};

type ServerRowProps = {
  server: Server;
  lang: string;
  gateway: GatewayStatus | undefined;
  verifying: boolean;
  onApplyPolicy: (next: Policy) => Promise<void>;
};

type ServersToolbarProps = {
  countryItems: { value: string; label: string }[];
  countryFilter: string;
  search: string;
  loadFilter: LoadFilter;
  matchedCount: number;
  onCountryChange: (value: string) => void;
  onSearchChange: (value: string) => void;
  onLoadFilterChange: (value: LoadFilter) => void;
};

type ServersPaginationProps = {
  total: number;
  pageSize: number;
  currentPage: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (size: number) => void;
};

type SortField = 'load' | 'name' | 'country';
type LoadFilter = 'all' | 'low' | 'mid' | 'high';

type PageToken = { kind: 'page'; value: number } | { kind: 'ellipsis'; id: 'start' | 'end' };

const PAGE_SIZE_OPTIONS = [10, 25, 50, 100];
const DEFAULT_PAGE_SIZE = 25;

function buildPageTokens(current: number, total: number): PageToken[] {
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => ({ kind: 'page', value: index }));
  }

  const tokens: PageToken[] = [{ kind: 'page', value: 0 }];
  const start = Math.max(1, current - 1);
  const end = Math.min(total - 2, current + 1);

  if (start > 1) {
    tokens.push({ kind: 'ellipsis', id: 'start' });
  }

  for (let page = start; page <= end; page += 1) {
    tokens.push({ kind: 'page', value: page });
  }

  if (end < total - 2) {
    tokens.push({ kind: 'ellipsis', id: 'end' });
  }

  tokens.push({ kind: 'page', value: total - 1 });
  return tokens;
}

function compareServers(a: Server, b: Server, field: SortField, desc: boolean, lang: string) {
  const baseDiff =
    field === 'load'
      ? (a.load ?? 100) - (b.load ?? 100)
      : field === 'country'
        ? countryLabel(a.country, lang, a.country).localeCompare(
            countryLabel(b.country, lang, b.country),
            lang,
          )
        : a.name.localeCompare(b.name, 'en', { numeric: true });

  const directed = desc ? -baseDiff : baseDiff;
  return directed || a.name.localeCompare(b.name, 'en', { numeric: true });
}

const featureLabels = new Map<string, Extract<ParseKeys, `servers.feature${string}`>>([
  ['IPV6', 'servers.featureIpv6'],
  ['P2P', 'servers.featureP2p'],
  ['STREAMING', 'servers.featureStreaming'],
  ['SECURE_CORE', 'servers.featureSecureCore'],
  ['TOR', 'servers.featureTor'],
]);

function ServerRow({ server, lang, gateway, verifying, onApplyPolicy }: ServerRowProps) {
  const { t } = useTranslation();
  const isActive = gateway?.phase === 'vpn' && gateway.server === server.name;
  const isPinned = gateway?.policy.server === server.name;

  return (
    <TableRow data-state={isActive ? 'selected' : undefined}>
      <TableCell>
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium tabular-nums">{server.name}</span>
          {isActive && (
            <Badge variant="secondary" className="bg-primary/12 text-primary">
              {t('servers.connectedBadge')}
            </Badge>
          )}
        </div>
      </TableCell>

      <TableCell className="text-muted-foreground">
        {countryLabel(server.country, lang, server.country)}
      </TableCell>

      <TableCell className="text-muted-foreground text-xs">
        {server.features
          .map((feature) => {
            const key = featureLabels.get(feature);
            return key ? t(key) : feature;
          })
          .join(' · ') || '—'}
      </TableCell>

      <TableCell>
        <ServerLoadInline load={server.load} />
      </TableCell>

      <TableCell className="text-right">
        {server.routable ? (
          isActive && isPinned ? (
            <Badge variant="outline" className="border-primary/30 text-primary">
              <CheckIcon data-icon="inline-start" />
              {t('servers.pinnedBadge')}
            </Badge>
          ) : (
            <Button
              size="sm"
              variant={isActive ? 'secondary' : 'outline'}
              disabled={verifying || !gateway}
              onClick={() => {
                if (!gateway) {
                  return;
                }

                void onApplyPolicy({
                  ...gateway.policy,
                  mode: 'vpn',
                  country: server.country,
                  server: server.name,
                });
              }}
            >
              {verifying && isActive ? <Spinner data-icon="inline-start" /> : null}
              {isActive ? t('servers.pinButton') : t('servers.connectButton')}
            </Button>
          )
        ) : (
          <Tooltip>
            <TooltipTrigger
              render={
                <span className="text-muted-foreground inline-block text-xs">
                  {t('servers.unsupported')}
                </span>
              }
            />
            <TooltipContent>{t('servers.unsupportedTooltip')}</TooltipContent>
          </Tooltip>
        )}
      </TableCell>
    </TableRow>
  );
}

function ServersToolbar({
  countryItems,
  countryFilter,
  search,
  loadFilter,
  matchedCount,
  onCountryChange,
  onSearchChange,
  onLoadFilterChange,
}: ServersToolbarProps) {
  const { t } = useTranslation();

  return (
    <>
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <Select
          items={countryItems}
          value={countryFilter}
          onValueChange={(value) => {
            onCountryChange(value ?? '');
          }}
        >
          <SelectTrigger aria-label={t('servers.filterCountryLabel')} className="w-full lg:w-52">
            <SelectValue />
          </SelectTrigger>
          <SelectContent alignItemWithTrigger={false}>
            <SelectGroup>
              {countryItems.map((item) => (
                <SelectItem key={item.value || 'all'} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>

        <InputGroup className="flex-1">
          <InputGroupAddon align="inline-start">
            <SearchIcon />
          </InputGroupAddon>
          <InputGroupInput
            type="search"
            aria-label={t('servers.searchLabel')}
            placeholder={t('servers.searchPlaceholder')}
            value={search}
            onChange={(event) => {
              onSearchChange(event.target.value);
            }}
          />
          {search && (
            <InputGroupAddon align="inline-end">
              <InputGroupButton
                size="icon-xs"
                aria-label={t('servers.clearSearch')}
                onClick={() => {
                  onSearchChange('');
                }}
              >
                <XIcon />
              </InputGroupButton>
            </InputGroupAddon>
          )}
        </InputGroup>

        <ToggleGroup
          className="max-w-full flex-wrap"
          variant="outline"
          size="sm"
          spacing={0}
          value={[loadFilter]}
          onValueChange={(values) => {
            const next = values[0];
            if (next === 'all' || next === 'low' || next === 'mid' || next === 'high') {
              onLoadFilterChange(next);
            }
          }}
        >
          <ToggleGroupItem value="all">{t('servers.loadAll')}</ToggleGroupItem>
          <ToggleGroupItem value="low">
            <span className="bg-load-low mr-1.5 size-2 rounded-full" />
            {t('servers.loadLow')}
          </ToggleGroupItem>
          <ToggleGroupItem value="mid">
            <span className="bg-load-mid mr-1.5 size-2 rounded-full" />
            {t('servers.loadMid')}
          </ToggleGroupItem>
          <ToggleGroupItem value="high">
            <span className="bg-load-high mr-1.5 size-2 rounded-full" />
            {t('servers.loadHigh')}
          </ToggleGroupItem>
        </ToggleGroup>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <ServerLoadLegend />
        <span className="text-muted-foreground text-xs tabular-nums">
          {t('servers.matchedCount', { count: matchedCount })}
        </span>
      </div>
    </>
  );
}

function ServersPagination({
  total,
  pageSize,
  currentPage,
  totalPages,
  onPageChange,
  onPageSizeChange,
}: ServersPaginationProps) {
  const { t } = useTranslation();
  const pageTokens = buildPageTokens(currentPage, totalPages);
  const pageSizeItems = PAGE_SIZE_OPTIONS.map((size) => ({
    value: String(size),
    label: t('servers.rowsOption', { count: size }),
  }));

  const start = currentPage * pageSize + 1;
  const end = Math.min((currentPage + 1) * pageSize, total);

  return (
    <CardFooter className="flex flex-col gap-3 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-muted-foreground text-xs tabular-nums">
          {t('servers.showingCount', {
            start: start.toLocaleString(),
            end: end.toLocaleString(),
            total: total.toLocaleString(),
          })}
        </span>

        <div className="flex items-center gap-2">
          <span className="text-muted-foreground text-xs">{t('servers.rowsPerPage')}</span>
          <Select
            items={pageSizeItems}
            value={String(pageSize)}
            onValueChange={(value) => {
              if (value) {
                onPageSizeChange(Number(value));
              }
            }}
          >
            <SelectTrigger aria-label={t('servers.rowsPerPage')} className="h-8 w-24 text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent alignItemWithTrigger={false}>
              <SelectGroup>
                {pageSizeItems.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1">
        <Button
          size="icon-sm"
          variant="outline"
          disabled={currentPage === 0}
          aria-label={t('common.firstPage')}
          onClick={() => {
            onPageChange(0);
          }}
        >
          <ChevronsLeftIcon />
        </Button>

        <Button
          size="icon-sm"
          variant="outline"
          disabled={currentPage === 0}
          aria-label={t('common.previous')}
          onClick={() => {
            onPageChange(Math.max(0, currentPage - 1));
          }}
        >
          <ChevronLeftIcon />
        </Button>

        {pageTokens.map((token) =>
          token.kind === 'ellipsis' ? (
            <span key={token.id} className="text-muted-foreground px-1.5 text-xs">
              …
            </span>
          ) : (
            <Button
              key={token.value}
              size="sm"
              variant={token.value === currentPage ? 'default' : 'ghost'}
              className="min-w-8 px-2 text-xs tabular-nums"
              aria-current={token.value === currentPage ? 'page' : undefined}
              onClick={() => {
                onPageChange(token.value);
              }}
            >
              {token.value + 1}
            </Button>
          ),
        )}

        <Button
          size="icon-sm"
          variant="outline"
          disabled={currentPage >= totalPages - 1}
          aria-label={t('common.next')}
          onClick={() => {
            onPageChange(Math.min(totalPages - 1, currentPage + 1));
          }}
        >
          <ChevronRightIcon />
        </Button>

        <Button
          size="icon-sm"
          variant="outline"
          disabled={currentPage >= totalPages - 1}
          aria-label={t('common.lastPage')}
          onClick={() => {
            onPageChange(totalPages - 1);
          }}
        >
          <ChevronsRightIcon />
        </Button>
      </div>
    </CardFooter>
  );
}

export function ServersView({
  protonConnected,
  gateway,
  servers,
  verifying,
  onApplyPolicy,
  onOpenSettings,
}: ServersViewProps) {
  const { t, i18n } = useTranslation();
  const lang = i18n.resolvedLanguage ?? i18n.language;
  const [countryFilter, setCountryFilter] = useState(gateway?.policy.country ?? '');
  const [search, setSearch] = useState('');
  const [loadFilter, setLoadFilter] = useState<LoadFilter>('all');
  const [sortField, setSortField] = useState<SortField>('load');
  const [sortDesc, setSortDesc] = useState(false);
  const [scope, setScope] = useState<'eligible' | 'all'>('eligible');
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [page, setPage] = useState(0);

  const eligibleServers = useMemo(() => servers.filter((server) => server.routable), [servers]);
  const scopedServers = scope === 'eligible' ? eligibleServers : servers;

  const countryItems = useMemo(() => {
    const counts = new Map<string, number>();
    for (const server of scopedServers) {
      counts.set(server.country, (counts.get(server.country) ?? 0) + 1);
    }

    const sorted = [...counts.entries()].sort((a, b) =>
      countryLabel(a[0], lang, a[0]).localeCompare(countryLabel(b[0], lang, b[0]), lang),
    );
    return [
      { value: '', label: t('servers.allCountries', { count: scopedServers.length }) },
      ...sorted.map(([code, count]) => ({
        value: code,
        label: t('servers.countryOption', {
          country: countryLabel(code, lang, code),
          count,
        }),
      })),
    ];
  }, [scopedServers, lang, t]);

  const rows = useMemo(() => {
    const byCountry = countryFilter
      ? scopedServers.filter((server) => server.country === countryFilter)
      : scopedServers;
    const byTier =
      loadFilter === 'all'
        ? byCountry
        : byCountry.filter((server) => getLoadTier(server.load) === loadFilter);
    const query = search.trim().toLowerCase();
    const matchingFeatures = new Set(
      [...featureLabels]
        .filter(([, key]) => t(key).toLowerCase().includes(query))
        .map(([feature]) => feature),
    );
    const matched = query
      ? byTier.filter(
          (server) =>
            [
              server.name,
              server.country,
              countryLabel(server.country, lang, server.country),
              ...server.features,
            ]
              .join(' ')
              .toLowerCase()
              .includes(query) || server.features.some((feature) => matchingFeatures.has(feature)),
        )
      : byTier;

    return [...matched].sort((a, b) => compareServers(a, b, sortField, sortDesc, lang));
  }, [countryFilter, lang, loadFilter, scopedServers, search, sortDesc, sortField, t]);

  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const currentPage = Math.min(page, totalPages - 1);
  const pageRows = rows.slice(currentPage * pageSize, (currentPage + 1) * pageSize);

  function toggleSort(field: SortField) {
    if (sortField === field) {
      setSortDesc((prev) => !prev);
    } else {
      setSortField(field);
      setSortDesc(false);
    }

    setPage(0);
  }

  function renderSortIcon(field: SortField) {
    if (sortField !== field) {
      return <ArrowUpDownIcon className="text-muted-foreground/60 size-3.5" />;
    }

    return sortDesc ? (
      <ArrowDownIcon className="text-foreground size-3.5" />
    ) : (
      <ArrowUpIcon className="text-foreground size-3.5" />
    );
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex flex-col gap-1">
          <CardTitle className="text-xl font-semibold tracking-tight">
            {t('servers.title')}
          </CardTitle>
          <CardDescription>
            {protonConnected
              ? t('servers.descriptionConnected')
              : t('servers.descriptionSignedOut')}
          </CardDescription>
        </div>

        {protonConnected && (
          <div className="flex flex-wrap items-center gap-2">
            {gateway?.policy.server && (
              <Button
                size="sm"
                variant="outline"
                disabled={verifying}
                onClick={() => {
                  void onApplyPolicy({
                    ...gateway.policy,
                    mode: 'vpn',
                    server: '',
                  });
                }}
              >
                <SparklesIcon data-icon="inline-start" />
                {t('servers.useAutomatic')}
              </Button>
            )}
            <ToggleGroup
              variant="outline"
              size="sm"
              spacing={0}
              value={[scope]}
              onValueChange={(values) => {
                const next = values[0];
                if (next === 'eligible' || next === 'all') {
                  setScope(next);
                  setPage(0);
                }
              }}
            >
              <ToggleGroupItem value="eligible">{t('servers.scopeEligible')}</ToggleGroupItem>
              <ToggleGroupItem value="all">{t('servers.scopeAll')}</ToggleGroupItem>
            </ToggleGroup>
          </div>
        )}
      </CardHeader>

      <CardContent className="flex flex-col gap-4">
        {!protonConnected ? (
          <Empty className="border py-12">
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <LockIcon />
              </EmptyMedia>
              <EmptyTitle>{t('servers.protonRequiredTitle')}</EmptyTitle>
              <EmptyDescription>{t('servers.protonRequiredDesc')}</EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <Button onClick={onOpenSettings}>{t('servers.goToSettings')}</Button>
            </EmptyContent>
          </Empty>
        ) : (
          <>
            <ServersToolbar
              countryItems={countryItems}
              countryFilter={countryFilter}
              search={search}
              loadFilter={loadFilter}
              matchedCount={rows.length}
              onCountryChange={(next) => {
                setCountryFilter(next);
                setPage(0);
              }}
              onSearchChange={(next) => {
                setSearch(next);
                setPage(0);
              }}
              onLoadFilterChange={(next) => {
                setLoadFilter(next);
                setPage(0);
              }}
            />

            {pageRows.length === 0 ? (
              <Empty className="border py-12">
                <EmptyHeader>
                  <EmptyMedia variant="icon">
                    <ServerIcon />
                  </EmptyMedia>
                  <EmptyTitle>{t('servers.emptyTitle')}</EmptyTitle>
                  <EmptyDescription>{t('servers.emptyDesc')}</EmptyDescription>
                </EmptyHeader>
                <EmptyContent>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setSearch('');
                      setCountryFilter('');
                      setLoadFilter('all');
                      setPage(0);
                    }}
                  >
                    {t('servers.resetFilters')}
                  </Button>
                </EmptyContent>
              </Empty>
            ) : (
              <div className="overflow-x-auto rounded-xl border">
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead>
                        <button
                          type="button"
                          className="hover:text-foreground inline-flex items-center gap-1.5 font-medium"
                          onClick={() => {
                            toggleSort('name');
                          }}
                        >
                          {t('servers.colServer')}
                          {renderSortIcon('name')}
                        </button>
                      </TableHead>
                      <TableHead>
                        <button
                          type="button"
                          className="hover:text-foreground inline-flex items-center gap-1.5 font-medium"
                          onClick={() => {
                            toggleSort('country');
                          }}
                        >
                          {t('servers.colCountry')}
                          {renderSortIcon('country')}
                        </button>
                      </TableHead>
                      <TableHead>{t('servers.colCapabilities')}</TableHead>
                      <TableHead className="w-40">
                        <button
                          type="button"
                          className="hover:text-foreground inline-flex items-center gap-1.5 font-medium"
                          onClick={() => {
                            toggleSort('load');
                          }}
                        >
                          {t('servers.colLoad')}
                          {renderSortIcon('load')}
                        </button>
                      </TableHead>
                      <TableHead className="w-28 text-right">{t('servers.colAction')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {pageRows.map((server) => (
                      <ServerRow
                        key={server.name}
                        server={server}
                        lang={lang}
                        gateway={gateway}
                        verifying={verifying}
                        onApplyPolicy={onApplyPolicy}
                      />
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </>
        )}
      </CardContent>

      {protonConnected && rows.length > 0 && (
        <ServersPagination
          total={rows.length}
          pageSize={pageSize}
          currentPage={currentPage}
          totalPages={totalPages}
          onPageChange={setPage}
          onPageSizeChange={(nextSize) => {
            setPageSize(nextSize);
            setPage(0);
          }}
        />
      )}
    </Card>
  );
}
