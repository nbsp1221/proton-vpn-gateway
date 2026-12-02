import * as v from 'valibot';

const serverSchema = v.object({
  name: v.string(),
  country: v.string(),
  city: v.string(),
  load: v.number(),
  endpoint: v.string(),
});

export const tailnetSchema = v.object({
  state: v.string(),
  login_url: v.string(),
  proxy: v.string(),
  exit_available: v.boolean(),
});
const statusSchema = v.object({
  power: v.object({ vpn: v.boolean(), block_when_off: v.boolean() }),
  egress: v.picklist(['vpn', 'direct', 'blocked', 'unknown']),
  active: serverSchema,
  active_load: v.nullable(v.number()),
  policy: v.object({ country: v.string(), server: v.string() }),
  healthy: v.boolean(),
  message: v.string(),
  ipv4: v.string(),
  ipv6: v.string(),
  updated: v.string(),
  verified: v.string(),
});

export const sessionSchema = v.object({ unlocked: v.boolean() });
export const accountSchema = v.object({ account: v.string(), signed_in: v.boolean() });
export const catalogSchema = v.object({
  countries: v.array(v.string()),
  servers: v.array(serverSchema),
});

export type Server = v.InferOutput<typeof serverSchema>;
export type Status = v.InferOutput<typeof statusSchema>;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request(path: string, body?: object, signal?: AbortSignal): Promise<Response> {
  const response = await fetch('/api/' + path, {
    signal,
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json', 'X-Gateway-Request': '1' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401 && path !== 'session/login') {
    window.dispatchEvent(new Event('console-locked'));
  }
  if (!response.ok) {
    throw new ApiError(response.status, (await response.text()).trim() || response.statusText);
  }
  return response;
}

export async function get<T extends v.GenericSchema>(
  path: string,
  schema: T,
  signal?: AbortSignal,
) {
  const response = await request(path, undefined, signal);
  const data: unknown = await response.json();
  return v.parse(schema, data);
}

export async function post(path: string, body: object) {
  await request(path, body);
}

export async function getStatus(signal: AbortSignal) {
  try {
    return await get('status', statusSchema, signal);
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      return null;
    }
    throw error;
  }
}
