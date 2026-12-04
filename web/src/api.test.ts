import { afterEach, describe, expect, it, vi } from 'vitest';
import { consolePortFromLocation, request } from './api';

describe('request', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('fetches GET endpoints with no-store cache', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ phase: 'locked' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const result = await request<{ phase: string }>('session');

    expect(result).toEqual({ phase: 'locked' });
    expect(fetchMock).toHaveBeenCalledWith('/api/session', { cache: 'no-store' });
  });

  it('refreshes CSRF cookie before POST requests', async () => {
    vi.stubGlobal('document', { cookie: 'other=1; gateway_csrf_abc=secret-token' });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrf_cookie: 'gateway_csrf_abc' }), { status: 200 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ unlocked: true }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    const result = await request<{ unlocked: boolean }>('session/login', { token: 'abc' });

    expect(result).toEqual({ unlocked: true });
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/session', { cache: 'no-store' });
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/session/login', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-csrftoken': 'secret-token',
      },
      body: JSON.stringify({ token: 'abc' }),
    });
  });

  it('throws server detail message on error responses', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Invalid token.' }), { status: 401 }),
      );
    vi.stubGlobal('fetch', fetchMock);

    await expect(request('session')).rejects.toThrow('Invalid token.');
  });
});

describe('consolePortFromLocation', () => {
  it('uses the active loopback port when configured', () => {
    expect(
      consolePortFromLocation({ hostname: '127.0.0.1', port: '19180', protocol: 'http:' }),
    ).toBe('19180');
    expect(consolePortFromLocation({ hostname: 'localhost', port: '', protocol: 'http:' })).toBe(
      '80',
    );
    expect(consolePortFromLocation({ hostname: '::1', port: '', protocol: 'https:' })).toBe('443');
  });

  it('falls back to 9180 for non-loopback or missing locations', () => {
    expect(
      consolePortFromLocation({ hostname: 'vpn.example.com', port: '8443', protocol: 'https:' }),
    ).toBe('9180');
    expect(consolePortFromLocation()).toBe('9180');
  });
});
