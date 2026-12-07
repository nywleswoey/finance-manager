import { useCallback, useEffect, useState } from "react";
import posthog from "posthog-js";
import { get } from "./api.js";

// The one file that calls `useEffect` (eslint.config.js bans it everywhere else), so a view
// states what it wants (a body, a session) and not how React runs it.

/**
 * GET `url` and return its body: `null` while loading, `onError` if the request fails.
 * The response is stored with the url it answers, so after `url` changes the old body reads as
 * loading on the same render and a late response for a url that has moved on is dropped. A null
 * `url` fetches nothing and reads as loading. Bumping `version` refetches the same url without
 * re-keying, so the body on screen stays until the new one lands.
 */
export function useGet(url, onError = {}, version = 0) {
  const [res, setRes] = useState({ key: null, data: null, failed: false });
  useEffect(() => {
    if (url == null) return undefined;
    let live = true;
    get(url)
      .then((data) => live && setRes({ key: url, data, failed: false }))
      .catch(() => live && setRes({ key: url, data: null, failed: true }));
    return () => { live = false; };
  }, [url, version]);
  if (res.key !== url) return null;
  return res.failed ? onError : res.data;
}

const SIGNED_OUT = { state: "out", user: null };

function readSession(setSession) {
  return fetch("/api/auth/me", { credentials: "include" })
    .then(async (r) => {
      if (!r.ok) { setSession(SIGNED_OUT); return; }
      const user = await r.json();
      setSession({ state: "in", user });
      if (user?.sub) posthog.identify(user.sub, { email: user.email });
    })
    .catch(() => setSession(SIGNED_OUT));
}

/**
 * The signed-in session: `state` is "loading" until `/api/auth/me` answers, then "in" or "out".
 * Any fetch that hits a 401 broadcasts `auth-expired`, which drops it back to "out". `check`
 * re-reads the session (after a sign-in); `signOut` clears it locally.
 */
export function useAuthSession() {
  const [session, setSession] = useState({ state: "loading", user: null });
  const check = useCallback(() => readSession(setSession), []);
  const signOut = useCallback(() => setSession(SIGNED_OUT), []);
  useEffect(() => {
    check();
    window.addEventListener("auth-expired", signOut);
    return () => window.removeEventListener("auth-expired", signOut);
  }, [check, signOut]);
  return { ...session, check, signOut };
}
