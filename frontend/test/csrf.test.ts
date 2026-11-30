/**
 * Unit tests for CSRF token handling: cookie reading, minting via the
 * explicit endpoint, transparent retry of state-changing requests
 * after a rejected token, and the mint-race contract between
 * concurrent requests sharing one token
 * @module test/csrf
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';
import { useAuthStore } from '../src/stores/auth';
import { getCsrfToken } from '../src/js/csrfToken';
import { recalculateStatistics, updateTransaction } from '../src/js/api';
import { AppError } from '../src/types';

type FetchResponse = {
  ok: boolean;
  status: number;
  statusText: string;
  json: () => Promise<unknown>;
};

const makeResponse = (data: unknown, ok = true, status = 200): FetchResponse => ({
  ok,
  status,
  statusText: ok ? 'OK' : 'Error',
  json: async () => data,
});

const fetchCalls = (fetchMock: ReturnType<typeof vi.fn>): Array<{ url: string; init: RequestInit }> =>
  fetchMock.mock.calls.map(([url, init]) => ({ url: String(url), init: (init ?? {}) as RequestInit }));

const setCookie = (value: string | undefined): void => {
  document.cookie = 'csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
  if (value) {
    document.cookie = `csrf_token=${value}`;
  }
};

const user = {
  id: 1,
  username: 'testuser',
  created_at: null,
  last_login_at: null,
  is_active: true,
  opt_in_sharing: false
};

beforeEach(() => {
  vi.clearAllMocks();
  setCookie(undefined);
  setActivePinia(createPinia());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('csrf cookie reader', () => {
  it('reads the token from the csrf_token cookie', () => {
    setCookie('cookie-token');
    expect(getCsrfToken()).toBe('cookie-token');
  });

  it('returns undefined when the cookie is absent', () => {
    expect(getCsrfToken()).toBeUndefined();
  });

  it('finds the token among other cookies', () => {
    document.cookie = 'other=value';
    document.cookie = 'csrf_token=the-token';
    expect(getCsrfToken()).toBe('the-token');
  });
});

describe('auth store CSRF token handling', () => {
  it('login uses the token from the cookie, not localStorage', async () => {
    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> => {
      // The login response carries Set-Cookie: csrf_token=login-token;
      // emulate the browser storing it
      setCookie('login-token');
      return makeResponse({ user, session_expires_at: '2026-01-01T00:00:00Z' });
    });
    vi.stubGlobal('fetch', fetchMock);

    const authStore = useAuthStore();
    await authStore.login('testuser', 'password', false);

    expect(authStore.isAuthenticated).toBe(true);
    expect(getCsrfToken()).toBe('login-token');
    expect(localStorage.getItem('csrfToken')).toBeNull();
  });

  it('refreshCsrfToken mints via /auth/csrf-token and reads the cookie', async () => {
    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> => {
      setCookie('minted-token');
      return makeResponse({});
    });
    vi.stubGlobal('fetch', fetchMock);

    const authStore = useAuthStore();
    await authStore.refreshCsrfToken();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain('/api/v2/auth/csrf-token');
    expect(getCsrfToken()).toBe('minted-token');
  });

  it('initialize keeps the cookie token when one is present', async () => {
    setCookie('persisted-token');
    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> => makeResponse({ user }));
    vi.stubGlobal('fetch', fetchMock);

    const authStore = useAuthStore();
    await authStore.initialize();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain('/api/v2/auth/me');
    expect(getCsrfToken()).toBe('persisted-token');
  });

  it('initialize mints a token when the browser has no cookie', async () => {
    const fetchMock = vi.fn(async (url?: unknown): Promise<FetchResponse> => {
      const urlStr = String(url);
      if (urlStr.includes('/auth/csrf-token')) {
        setCookie('minted-token');
        return makeResponse({});
      }
      return makeResponse({ user });
    });
    vi.stubGlobal('fetch', fetchMock);

    const authStore = useAuthStore();
    await authStore.initialize();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(String(fetchMock.mock.calls[1][0])).toContain('/api/v2/auth/csrf-token');
    expect(getCsrfToken()).toBe('minted-token');
  });

  it('initialize stays authenticated when the mint fails', async () => {
    const fetchMock = vi.fn(async (url?: unknown): Promise<FetchResponse> => {
      const urlStr = String(url);
      if (urlStr.includes('/auth/csrf-token')) {
        return makeResponse({ error: 'No session found' }, false, 401);
      }
      return makeResponse({ user });
    });
    vi.stubGlobal('fetch', fetchMock);

    const authStore = useAuthStore();
    await authStore.initialize();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(authStore.isAuthenticated).toBe(true);
  });
});

describe('stale CSRF token retry', () => {
  it('retries a request once with a fresh cookie token after a rejected one', async () => {
    setCookie('stale-token');

    const responses: FetchResponse[] = [
      makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403),
      makeResponse({}),
      makeResponse({ result_id: null, highlights: {}, algorithms: ['iqr'], direction: 'columns' })
    ];
    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> => {
      const response = responses.shift() ?? makeResponse({});
      // The mint response carries Set-Cookie: csrf_token=fresh-token;
      // emulate the browser storing it
      if (responses.length === 1) {
        setCookie('fresh-token');
      }
      return response;
    });
    vi.stubGlobal('fetch', fetchMock);

    const result = await recalculateStatistics(undefined, ['iqr'], 'columns');

    expect(fetchMock).toHaveBeenCalledTimes(3);

    const calls = fetchCalls(fetchMock);
    expect(calls[0].url).toContain('/api/v2/recalculate-statistics');
    const firstHeaders = calls[0].init.headers as Record<string, string>;
    expect(firstHeaders['X-CSRF-Token']).toBe('stale-token');

    expect(calls[1].url).toContain('/api/v2/auth/csrf-token');

    expect(calls[2].url).toContain('/api/v2/recalculate-statistics');
    const retryHeaders = calls[2].init.headers as Record<string, string>;
    expect(retryHeaders['X-CSRF-Token']).toBe('fresh-token');

    expect(result.highlights).toEqual({});
    expect(getCsrfToken()).toBe('fresh-token');
  });

  it('does not retry twice on repeated rejection', async () => {
    setCookie('stale-token');

    const responses: FetchResponse[] = [
      makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403),
      makeResponse({}),
      makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403)
    ];
    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> => {
      const response = responses.shift() ?? makeResponse({});
      if (responses.length === 1) {
        setCookie('fresh-token');
      }
      return response;
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      recalculateStatistics(undefined, ['iqr'], 'columns')
    ).rejects.toThrow('Invalid CSRF token');

    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('does not retry unrelated 403 errors', async () => {
    setCookie('valid-token');

    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> =>
      makeResponse({ error: 'Session has no CSRF token', code: 'CSRF_TOKEN_NOT_SET' }, false, 403)
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      recalculateStatistics(undefined, ['iqr'], 'columns')
    ).rejects.toThrow('Session has no CSRF token');

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('does not retry a 403 without the CSRF_TOKEN_INVALID code', async () => {
    setCookie('valid-token');

    const fetchMock = vi.fn(async (_url?: unknown): Promise<FetchResponse> =>
      makeResponse({ error: 'Invalid CSRF token' }, false, 403)
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      recalculateStatistics(undefined, ['iqr'], 'columns')
    ).rejects.toThrow('Invalid CSRF token');

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe('mint race (two features, one shared token)', () => {
  it('a mid-flight rotation invalidates the other request\'s fresh token; each request mints and retries exactly once', async () => {
    // AD-4: every mint rotates the token — a new mint invalidates the
    // previously issued one. Two concurrent state-changing features
    // sharing one cookie token can therefore race: when one feature's
    // retry is already on the wire, the other feature's mint rotates
    // the token under it, and the retry is rejected for good. This
    // test pins that bounded outcome: one mint and one retry per
    // request, no retry loop, one feature failing permanently with
    // the raw error instead of minting again.
    setCookie('shared-token');

    // Deferred sequencing controls. The fetch mock resolves them in
    // an order that reproduces the real-world race deterministically:
    // feature A's retry is sent carrying its freshly minted token
    // while feature B's mint is still in flight; B's mint lands (and
    // rotates the token) before the backend validates A's retry.
    let signalRetrySent!: () => void;
    const retrySent = new Promise<void>((resolve) => { signalRetrySent = resolve; });
    let landMintB!: () => void;
    const mintBLanded = new Promise<void>((resolve) => { landMintB = resolve; });
    let answerRetryA!: (response: FetchResponse) => void;
    const retryAAnswer = new Promise<FetchResponse>((resolve) => { answerRetryA = resolve; });

    let mintCalls = 0;
    let recalcCalls = 0;
    let updateCalls = 0;
    const fetchMock = vi.fn(async (url?: unknown): Promise<FetchResponse> => {
      const urlStr = String(url);
      if (urlStr.includes('/auth/csrf-token')) {
        mintCalls += 1;
        if (mintCalls === 1) {
          // Feature A mints first; the fresh token replaces the shared one
          setCookie('token-a');
          return makeResponse({});
        }
        // Feature B's mint is held until A's retry is on the wire;
        // landing it rotates the cookie and invalidates token-a
        return mintBLanded.then(() => {
          setCookie('token-b');
          return makeResponse({});
        });
      }
      if (urlStr.includes('/recalculate-statistics')) {
        recalcCalls += 1;
        if (recalcCalls === 1) {
          return makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403);
        }
        // Feature A's single retry, carrying token-a; answered only
        // after B's mint landed and invalidated it
        signalRetrySent();
        return retryAAnswer;
      }
      if (urlStr.includes('/transactions/')) {
        // Feature B: PUT /transactions/1
        updateCalls += 1;
        if (updateCalls === 1) {
          return makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403);
        }
        // Feature B's single retry carries the post-rotation token
        return makeResponse({ id: 1 });
      }
      throw new Error(`Unexpected fetch URL in test: ${urlStr}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const recalcPromise = recalculateStatistics(undefined, ['iqr'], 'columns');
    const updatePromise = updateTransaction(1, { category_id: 'groceries' });

    // FIFO microtask contract: A's chain (403 parse -> mint) resumes one
    // tick ahead of B's, so the first mint call is A's and the second is
    // B's; A's retry is invoked while B's mint is still held. If this
    // await hangs, that interleaving broke — inspect request.ts's await
    // chain before debugging the mock.
    await retrySent;   // A's retry sent with the pre-rotation token-a
    landMintB();      // B's mint lands: cookie rotates, token-a invalidated
    answerRetryA(makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403));

    const recalcOutcome = await recalcPromise.then(
      () => 'unexpectedly fulfilled',
      (error: AppError) => error
    );
    expect(recalcOutcome).toBeInstanceOf(AppError);
    const recalcError = recalcOutcome as AppError;
    expect(recalcError.message).toBe('Invalid CSRF token');
    const recalcContext = (recalcError.context ?? {}) as { status?: number; url?: string };
    expect(recalcContext.status).toBe(403);
    expect(recalcContext.url).toContain('/recalculate-statistics');
    expect(await updatePromise).toEqual({ id: 1 });

    // Single-retry contract: exactly one mint and one retry per request,
    // and no further call after A's final rejection
    expect(recalcCalls).toBe(2);
    expect(updateCalls).toBe(2);
    expect(mintCalls).toBe(2);
    expect(fetchMock).toHaveBeenCalledTimes(6);

    const calls = fetchCalls(fetchMock);
    // The premise: both features sent the same shared cookie token
    expect(calls[0].url).toContain('/recalculate-statistics');
    expect((calls[0].init.headers as Record<string, string>)['X-CSRF-Token']).toBe('shared-token');
    expect(calls[1].url).toContain('/transactions/1');
    expect((calls[1].init.headers as Record<string, string>)['X-CSRF-Token']).toBe('shared-token');
    // Ordering guards so the header assertions below fail loudly at the
    // violated assumption instead of reading the wrong call's headers
    expect(calls[4].url).toContain('/recalculate-statistics');
    const retryAHeaders = calls[4].init.headers as Record<string, string>;
    expect(retryAHeaders['X-CSRF-Token']).toBe('token-a');
    expect(calls[5].url).toContain('/transactions/1');
    const retryBHeaders = calls[5].init.headers as Record<string, string>;
    expect(retryBHeaders['X-CSRF-Token']).toBe('token-b');
    expect(getCsrfToken()).toBe('token-b');
  });

  it('both requests succeed when both mints land before either retry is sent', async () => {
    // The benign half of the race: both rotations complete while the
    // requests are still waiting, so both retries re-read the cookie
    // and send the final post-rotation token — no request is lost
    setCookie('shared-token');

    let mintCalls = 0;
    let recalcCalls = 0;
    let updateCalls = 0;
    const fetchMock = vi.fn(async (url?: unknown): Promise<FetchResponse> => {
      const urlStr = String(url);
      if (urlStr.includes('/auth/csrf-token')) {
        mintCalls += 1;
        setCookie(`token-${mintCalls}`); // each mint rotates the cookie
        return makeResponse({});
      }
      if (urlStr.includes('/recalculate-statistics')) {
        recalcCalls += 1;
        if (recalcCalls === 1) {
          return makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403);
        }
        return makeResponse({ result_id: null, highlights: {}, algorithms: ['iqr'], direction: 'columns' });
      }
      if (urlStr.includes('/transactions/')) {
        updateCalls += 1;
        if (updateCalls === 1) {
          return makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403);
        }
        return makeResponse({ id: 1 });
      }
      throw new Error(`Unexpected fetch URL in test: ${urlStr}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const [recalcResult, updateResult] = await Promise.all([
      recalculateStatistics(undefined, ['iqr'], 'columns'),
      updateTransaction(1, { category_id: 'groceries' })
    ]);

    expect(recalcResult.highlights).toEqual({});
    expect(updateResult).toEqual({ id: 1 });
    expect(recalcCalls).toBe(2);
    expect(updateCalls).toBe(2);
    expect(mintCalls).toBe(2);

    const calls = fetchCalls(fetchMock);
    // Both mints landed before either retry re-read the cookie, so both
    // retries carry the final post-rotation token
    expect(calls[4].url).toContain('/recalculate-statistics');
    expect((calls[4].init.headers as Record<string, string>)['X-CSRF-Token']).toBe('token-2');
    expect(calls[5].url).toContain('/transactions/1');
    expect((calls[5].init.headers as Record<string, string>)['X-CSRF-Token']).toBe('token-2');
    expect(getCsrfToken()).toBe('token-2');
  });

  it('does not retry when the mint itself fails; the original rejection propagates', async () => {
    // The other half of the single-retry contract: when the mint
    // request fails, no retry is attempted and the caller sees the
    // original 403 rejection, not the mint's failure
    setCookie('stale-token');

    const fetchMock = vi.fn(async (url?: unknown): Promise<FetchResponse> => {
      const urlStr = String(url);
      if (urlStr.includes('/auth/csrf-token')) {
        return makeResponse({ error: 'Server error' }, false, 500);
      }
      return makeResponse({ error: 'Invalid CSRF token', code: 'CSRF_TOKEN_INVALID' }, false, 403);
    });
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      recalculateStatistics(undefined, ['iqr'], 'columns')
    ).rejects.toThrow('Invalid CSRF token');

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(String(fetchMock.mock.calls[1][0])).toContain('/api/v2/auth/csrf-token');
  });
});
