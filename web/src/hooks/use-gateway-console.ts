import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ApiError,
  type GatewayStatus,
  type Phase,
  type Policy,
  type Server,
  type SessionResponse,
  type TailnetStatus,
  errorMessage,
  request,
} from '@/api';
import i18n, { translateBackendMessage } from '@/i18n';

const CONSOLE_LOCKED_DETAIL = 'Unlock the console first.';

function isConsoleLockedError(error: unknown): boolean {
  return (
    error instanceof ApiError && error.status === 401 && error.message === CONSOLE_LOCKED_DETAIL
  );
}

function translateError(
  error: unknown,
  fallbackKey: 'common.unknownError' | 'alerts.sessionLoadFailed',
): string {
  const t = i18n.t.bind(i18n);
  return translateBackendMessage(errorMessage(error, t(fallbackKey)), t);
}

export function useGatewayConsole() {
  const [phase, setPhase] = useState<Phase | null>(null);
  const [servers, setServers] = useState<Server[]>([]);
  const [gateway, setGateway] = useState<GatewayStatus>();
  const [tailnet, setTailnet] = useState<TailnetStatus>();
  const [busy, setBusy] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [tailnetBusy, setTailnetBusy] = useState(false);
  const [bannerError, setBannerError] = useState('');
  const [authError, setAuthError] = useState('');

  const resetLockedState = useCallback(() => {
    setPhase('locked');
    setServers([]);
    setGateway(undefined);
    setTailnet(undefined);
  }, []);

  const handleApiError = useCallback(
    (error: unknown, onError: (message: string) => void) => {
      if (isConsoleLockedError(error)) {
        resetLockedState();
        return;
      }

      onError(translateError(error, 'common.unknownError'));
    },
    [resetLockedState],
  );

  const loadSession = useCallback(async () => {
    try {
      const session = await request<SessionResponse>('session');
      setBannerError('');
      setPhase(session.phase);
      setServers(session.phase === 'authenticated' ? await request<Server[]>('servers') : []);
    } catch (error: unknown) {
      setBannerError(translateError(error, 'alerts.sessionLoadFailed'));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    const isAborted = () => controller.signal.aborted;

    void (async () => {
      try {
        const session = await request<SessionResponse>('session');
        if (isAborted()) {
          return;
        }

        setBannerError('');
        setPhase(session.phase);
        if (session.phase === 'authenticated') {
          const list = await request<Server[]>('servers');
          if (!isAborted()) {
            setServers(list);
          }
        } else {
          setServers([]);
        }
      } catch (error: unknown) {
        if (!isAborted()) {
          setBannerError(translateError(error, 'alerts.sessionLoadFailed'));
        }
      } finally {
        if (!isAborted()) {
          setBusy(false);
        }
      }
    })();

    return () => {
      controller.abort();
    };
  }, []);

  const refreshGateway = useCallback(async () => {
    try {
      const next = await request<GatewayStatus>('gateway');
      setGateway(next);
    } catch (error: unknown) {
      handleApiError(error, setBannerError);
    }
  }, [handleApiError]);

  const refreshTailnet = useCallback(async () => {
    try {
      const next = await request<TailnetStatus>('tailnet');
      setTailnet(next);
    } catch (error: unknown) {
      if (isConsoleLockedError(error)) {
        resetLockedState();
      } else {
        setTailnet(undefined);
      }
    }
  }, [resetLockedState]);

  useEffect(() => {
    if (!phase || phase === 'locked') {
      return undefined;
    }

    const controller = new AbortController();

    const isAborted = () => controller.signal.aborted;

    const pollGateway = async () => {
      try {
        const next = await request<GatewayStatus>('gateway');
        if (!isAborted()) {
          setGateway(next);
        }
      } catch (error: unknown) {
        if (!isAborted()) {
          handleApiError(error, setBannerError);
        }
      }
    };

    const pollTailnet = async () => {
      try {
        const next = await request<TailnetStatus>('tailnet');
        if (!isAborted()) {
          setTailnet(next);
        }
      } catch (error: unknown) {
        if (isAborted()) {
          return;
        }
        if (isConsoleLockedError(error)) {
          resetLockedState();
        } else {
          setTailnet(undefined);
        }
      }
    };

    void pollGateway();
    void pollTailnet();

    const gatewayTimer = window.setInterval(() => {
      void pollGateway();
    }, 10_000);
    const tailnetTimer = window.setInterval(() => {
      void pollTailnet();
    }, 5000);

    return () => {
      controller.abort();
      window.clearInterval(gatewayTimer);
      window.clearInterval(tailnetTimer);
    };
  }, [phase, handleApiError, resetLockedState]);

  const eligibleServerCount = useMemo(
    () => servers.filter((server) => server.routable).length,
    [servers],
  );

  const activeServerInfo = useMemo(
    () => servers.find((server) => server.name === gateway?.server),
    [gateway?.server, servers],
  );

  async function unlock(token: string) {
    setBusy(true);
    setAuthError('');
    try {
      await request('session/login', { token });
      await loadSession();
    } catch (error: unknown) {
      setAuthError(translateError(error, 'common.unknownError'));
      setBusy(false);
    }
  }

  async function lockConsole() {
    setBannerError('');
    try {
      await request('session/logout', {});
      resetLockedState();
      setAuthError('');
    } catch (error: unknown) {
      handleApiError(error, setBannerError);
    }
  }

  async function applyPolicy(next: Policy) {
    setVerifying(true);
    setBannerError('');
    try {
      const updated = await request<GatewayStatus>('gateway', next);
      setGateway(updated);
    } catch (error: unknown) {
      // The live gateway status owns this alert and clears it when the route recovers.
      if (!(error instanceof ApiError && error.source === 'gateway-status')) {
        handleApiError(error, setBannerError);
      }
      await refreshGateway();
    } finally {
      setVerifying(false);
    }
  }

  async function toggleProxy(enabled: boolean) {
    if (!gateway) {
      return;
    }

    await applyPolicy({ ...gateway.policy, proxy: enabled });
  }

  async function toggleExitNode(enabled: boolean) {
    setTailnetBusy(true);
    setBannerError('');
    try {
      await request('tailnet/advertise', { enabled });
      await refreshTailnet();
    } catch (error: unknown) {
      handleApiError(error, setBannerError);
    } finally {
      setTailnetBusy(false);
    }
  }

  async function protonLogin(username: string, password: string) {
    setBusy(true);
    setAuthError('');
    try {
      await request('login', { username, password });
      await loadSession();
    } catch (error: unknown) {
      handleApiError(error, setAuthError);
      setBusy(false);
    }
  }

  async function protonVerifyTwoFa(code: string): Promise<boolean> {
    setBusy(true);
    setAuthError('');
    try {
      await request('2fa', { code });
      await loadSession();
      return true;
    } catch (error: unknown) {
      handleApiError(error, setAuthError);
      setBusy(false);
      return false;
    }
  }

  async function protonSignOut() {
    setBusy(true);
    setAuthError('');
    try {
      await request('logout', {});
      await loadSession();
      await refreshGateway();
    } catch (error: unknown) {
      handleApiError(error, setAuthError);
      setBusy(false);
    }
  }

  async function refreshSession() {
    setBusy(true);
    await loadSession();
  }

  return {
    phase,
    servers,
    gateway,
    tailnet,
    busy,
    verifying,
    tailnetBusy,
    bannerError,
    authError,
    eligibleServerCount,
    activeServerInfo,
    unlock,
    lockConsole,
    applyPolicy,
    toggleProxy,
    toggleExitNode,
    protonLogin,
    protonVerifyTwoFa,
    protonSignOut,
    refreshSession,
  };
}
