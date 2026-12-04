export type Phase = 'locked' | 'login' | 'twofa' | 'authenticated';
export type Mode = 'blocked' | 'vpn' | 'off';

export function tailnetProxyUrl(ipv4: string): string {
  return `http://${ipv4}:8888`;
}

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1', '[::1]']);

export function consolePortFromLocation(
  location?: Pick<Location, 'hostname' | 'port' | 'protocol'>,
): string {
  if (!location || !LOOPBACK_HOSTS.has(location.hostname.toLowerCase())) {
    return '9180';
  }

  if (location.port) {
    return location.port;
  }

  if (location.protocol === 'https:') {
    return '443';
  }

  if (location.protocol === 'http:') {
    return '80';
  }

  return '9180';
}

export type SessionResponse = {
  phase: Phase;
  csrf_cookie?: string;
};

export type Server = {
  name: string;
  country: string;
  features: string[];
  load: number | null;
  routable: boolean;
};

export type Policy = {
  mode: Mode;
  country: string;
  server: string;
  proxy: boolean;
  block_off: boolean;
};

export type GatewayStatus = {
  policy: Policy;
  configured: boolean;
  phase: 'vpn' | 'direct' | 'blocked';
  server: string;
  addresses: string[];
  port: number;
  message: string;
};

export type TailnetStatus = {
  state: string;
  addresses: string[];
  advertising: boolean;
  available: boolean;
  login_url: string;
};

export class ApiError extends Error {
  status: number;
  source?: string;

  constructor(message: string, status: number, source?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.source = source;
  }
}

export function errorMessage(error: unknown, fallback = 'Request failed. Try again.'): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

function readStringField(value: unknown, key: string): string | undefined {
  if (typeof value !== 'object' || value === null) {
    return undefined;
  }

  const entry = Object.entries(value).find(([entryKey]) => entryKey === key);
  return typeof entry?.[1] === 'string' ? entry[1] : undefined;
}

export async function request<T>(path: string, data?: object): Promise<T> {
  let token = '';
  if (data) {
    const session = await fetch('/api/session', { cache: 'no-store' });
    if (!session.ok) {
      throw new ApiError('Could not refresh the console session.', session.status);
    }

    const body: unknown = await session.json();
    const name = readStringField(body, 'csrf_cookie') ?? '';
    const prefix = `${name}=`;
    token =
      document.cookie
        .split('; ')
        .find((value) => value.startsWith(prefix))
        ?.slice(prefix.length) ?? '';
  }

  const response = await fetch(
    `/api/${path}`,
    data
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'x-csrftoken': token },
          body: JSON.stringify(data),
        }
      : { cache: 'no-store' },
  );
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => ({}));
    throw new ApiError(
      readStringField(body, 'detail') ?? 'Request failed. Try again.',
      response.status,
      typeof body === 'object' && body !== null && 'extra' in body
        ? readStringField(body.extra, 'source')
        : undefined,
    );
  }

  const result: unknown = await response.json();
  // oxlint-disable-next-line typescript/no-unsafe-type-assertion -- callers specify expected API response shape
  return result as T;
}
