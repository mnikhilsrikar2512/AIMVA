// Customers' words opened on screen (a call's conversation, word for word) in the language the owner reads
// (backend: app/owner_lang.py). Translations are made in the background and kept, so the first look may show only
// the originals; this asks once more a few seconds later.
import { useEffect, useState } from "react";
import { post } from "./api";

export function useTranslations(texts, enabled) {
  const [map, setMap] = useState({});
  const key = enabled ? JSON.stringify(texts) : "";
  useEffect(() => {
    if (!key) return;
    let stop = false;
    let timer;
    const ask = (again) => post("/api/auth/translations", { texts: texts.slice(0, 60) })
      .then((d) => {
        if (stop) return;
        setMap(d.translations || {});
        if (again && d.pending) timer = setTimeout(() => ask(false), 6000);
      }).catch(() => {});
    ask(true);
    return () => { stop = true; clearTimeout(timer); };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return map;
}
