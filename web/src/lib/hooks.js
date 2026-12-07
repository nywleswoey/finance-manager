import { useEffect, useEffectEvent, useState, useSyncExternalStore } from "react";
import { get } from "./api.js";

// The one file that calls `useEffect` (eslint.config.js bans it everywhere else), so a view
// states what it wants (a body, a mount hook, a timer, a media query) and not how React runs it.

/**
 * GET `url` and return its body: `null` while loading, `onError` if the request fails.
 * The response is stored with the url it answers, so after `url` changes the old body reads as
 * loading on the same render and a late response for a url that has moved on is dropped. A null
 * `url` fetches nothing and reads as loading.
 */
export function useGet(url, onError = {}) {
  const [res, setRes] = useState({ key: null, data: null, failed: false });
  useEffect(() => {
    if (url == null) return undefined;
    let live = true;
    get(url)
      .then((data) => live && setRes({ key: url, data, failed: false }))
      .catch(() => live && setRes({ key: url, data: null, failed: true }));
    return () => { live = false; };
  }, [url]);
  if (res.key !== url) return null;
  return res.failed ? onError : res.data;
}

/**
 * GET `url` and hand the body to `onData`, or call `onFail` if the request fails. For state a
 * view keeps itself and updates after a mutation; a body that is only read belongs in `useGet`.
 * A null `url` fetches nothing. It refetches when `url` or `refresh` changes, never when the
 * callbacks do, and does not drop a late response.
 */
export function useFetchInto(url, onData, onFail, refresh) {
  const data = useEffectEvent(onData);
  const fail = useEffectEvent(() => onFail?.());
  useEffect(() => {
    if (url == null) return;
    get(url).then((d) => data(d)).catch(() => fail());
  }, [url, refresh]);
}

/** Run `setup` once after the first render; what it returns runs when the view unmounts. */
export function useOnMount(setup) {
  const run = useEffectEvent(setup);
  useEffect(() => run(), []);
}

/** Call `expire` `ms` after `value` last became truthy; a new `value` restarts the wait. */
export function useExpiry(value, ms, expire) {
  const run = useEffectEvent(expire);
  useEffect(() => {
    if (!value) return undefined;
    const t = setTimeout(() => run(), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
}

/** Whether the CSS media `query` matches now, re-read on every change of the viewport. */
export function useMediaQuery(query) {
  return useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia(query);
      mq.addEventListener("change", notify);
      return () => mq.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
  );
}
