import { beforeEach, describe, expect, it, vi } from "vitest";

const TOKENS = (n: number) => ({
  access_token: `access-${n}`,
  refresh_token: `refresh-${n}`,
  user: { id: 1, username: "staffer", role: "staff" as const },
});

const reply = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

// api.ts reads localStorage when it is imported, so load a fresh copy for every test.
async function load(stored?: ReturnType<typeof TOKENS>) {
  vi.resetModules();
  localStorage.clear();
  if (stored) localStorage.setItem("bf_auth", JSON.stringify(stored));
  return import("./api");
}

beforeEach(() => vi.unstubAllGlobals());

describe("login / logout", () => {
  it("stores the session and notifies listeners", async () => {
    const { api, getUser, onAuth } = await load();
    const fetchMock = vi.fn().mockResolvedValue(reply(200, TOKENS(1)));
    vi.stubGlobal("fetch", fetchMock);
    const seen = vi.fn();
    onAuth(seen);

    await api.login("staffer", "pw");

    expect(getUser()?.username).toBe("staffer");
    expect(JSON.parse(localStorage.getItem("bf_auth")!).refresh_token).toBe("refresh-1");
    expect(seen).toHaveBeenCalled();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/auth/login");
  });

  it("clears the session immediately on logout, even if the server call fails", async () => {
    const { api, getUser } = await load(TOKENS(1));
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    await api.logout();
    expect(getUser()).toBeNull();
    expect(localStorage.getItem("bf_auth")).toBeNull();
  });
});

describe("requests", () => {
  it("sends the bearer token and encodes query strings", async () => {
    const { api } = await load(TOKENS(1));
    const fetchMock = vi.fn().mockResolvedValue(reply(200, []));
    vi.stubGlobal("fetch", fetchMock);
    await api.customers("a b&c");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/customers?q=a%20b%26c");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer access-1");
  });

  it("sends the idempotency key when creating an invoice", async () => {
    const { api } = await load(TOKENS(1));
    const fetchMock = vi.fn().mockResolvedValue(reply(200, { id: 5 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.createInvoice({ partner_id: 1, lines: [], confirm: false }, "key-123");
    expect(new Headers(fetchMock.mock.calls[0][1].headers).get("Idempotency-Key")).toBe("key-123");
  });

  it("turns server errors into ApiError with the server's code and message", async () => {
    const { api, ApiError } = await load(TOKENS(1));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply(409, { error: { code: "username_taken", message: "Taken" } })));
    const err = await api.product("X").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: "username_taken", message: "Taken" });
  });

  it("reports an unreachable server as a network error", async () => {
    const { api } = await load(TOKENS(1));
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.invoices("")).rejects.toMatchObject({ status: 0, code: "network" });
  });

  it("falls back to a generic message when the error body is not JSON", async () => {
    const { api } = await load(TOKENS(1));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>", { status: 500 })));
    await expect(api.invoice(1)).rejects.toMatchObject({ status: 500, message: "Something went wrong" });
  });
});

describe("token refresh", () => {
  it("refreshes once on 401 and retries the original request with the new token", async () => {
    const { api } = await load(TOKENS(1));
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/auth/refresh") return reply(200, TOKENS(2));
      const auth = new Headers(init?.headers).get("Authorization");
      return auth === "Bearer access-2" ? reply(200, []) : reply(401, { error: { code: "token_expired", message: "x" } });
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.customers("ra")).resolves.toEqual([]);
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual(["/api/customers?q=ra", "/api/auth/refresh", "/api/customers?q=ra"]);
    expect(JSON.parse(localStorage.getItem("bf_auth")!).refresh_token).toBe("refresh-2");
  });

  it("shares one refresh between parallel requests (refresh tokens rotate)", async () => {
    const { api } = await load(TOKENS(1));
    let refreshCalls = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/auth/refresh") { refreshCalls++; return reply(200, TOKENS(2)); }
      return new Headers(init?.headers).get("Authorization") === "Bearer access-2"
        ? reply(200, []) : reply(401, { error: { code: "token_expired", message: "x" } });
    }));

    await Promise.all([api.customers("a"), api.customers("b"), api.invoices("")]);
    expect(refreshCalls).toBe(1);
  });

  it("signs the user out when the refresh is rejected", async () => {
    const { api, getUser } = await load(TOKENS(1));
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url === "/api/auth/refresh" ? reply(401, { error: { code: "refresh_token_reused", message: "x" } })
        : reply(401, { error: { code: "token_expired", message: "Expired" } })));
    await expect(api.customers("a")).rejects.toMatchObject({ status: 401 });
    expect(getUser()).toBeNull();
  });

  it("does not try to refresh a failed login", async () => {
    const { api } = await load(TOKENS(1));
    const fetchMock = vi.fn().mockResolvedValue(reply(401, { error: { code: "invalid_credentials", message: "Wrong" } }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(api.login("a", "b")).rejects.toMatchObject({ code: "invalid_credentials" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
