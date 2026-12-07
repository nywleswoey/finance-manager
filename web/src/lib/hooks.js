import { useEffect, useState } from "react";
import { get } from "./api.js";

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
