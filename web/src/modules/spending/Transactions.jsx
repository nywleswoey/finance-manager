import { useState } from "react";
import { useGet } from "@/lib/hooks.js";
import { sgd } from "@/lib/format.js";
import { Cards, RowCard, usePhone } from "@/cards.jsx";
import { Loading } from "@/status.jsx";

// One array for every failure: `body !== shown` below compares by identity, so a fresh `[]` per
// render would set state on every render.
const NONE = [];

export default function SpendTransactions() {
  // The ledger's own sources, each under its account label — from the server, so a source the
  // ingest adds (dbs-cc was the one a list here missed) is offered without an edit here.
  const [group, setGroup] = useState("");
  const [source, setSource] = useState("");
  const [excluded, setExcluded] = useState(false);
  // The last rows stay on screen while the next filter loads (`useGet` reads a changed url as
  // loading), and a late response for an earlier filter is dropped by `useGet`.
  const [shown, setShown] = useState(null);
  const phone = usePhone();

  const cats = useGet("/api/spending/categories", []) ?? [];
  const sources = useGet("/api/spending/window", {})?.sources || [];
  const q = new URLSearchParams();
  if (group) q.set("group", group);
  if (source) q.set("source", source);
  if (excluded) q.set("include_excluded", "true");
  q.set("limit", "1000");
  const body = useGet("/api/spending/transactions?" + q, NONE);
  if (body !== null && body !== shown) setShown(body);
  const rows = body ?? shown;

  const groups = [...new Set(cats.map((c) => c.category))];

  return (
    <div className="card">
      {/* The count moves into the title because the card list has no header to carry it —
          see `cards.jsx`. Written at every width: it is the same number either way, and one
          title beats a title that changes shape at 640. */}
      <h3>Transactions{rows ? ` (${rows.length})` : ""}
        <select value={group} onChange={(e) => setGroup(e.target.value)} style={{ marginLeft: 12 }}>
          <option value="">All categories</option>
          {groups.map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
        <select value={source} onChange={(e) => setSource(e.target.value)} style={{ marginLeft: 8 }}>
          <option value="">All sources</option>
          {sources.map((s) => <option key={s.source} value={s.source}>{s.label}</option>)}
        </select>
        {/* `taplabel` — 015 named this exact label when it wrote the rule: the label is the
            target and `<label>` is inline, so it needs the flex to have a box at all. The
            inline `fontSize: 13` stays out of reach of CSS and is left alone; nothing here
            is a claim about its type size. */}
        <label className="taplabel" style={{ marginLeft: 12, fontSize: 13, fontWeight: 400 }}>
          <input type="checkbox" checked={excluded} onChange={(e) => setExcluded(e.target.checked)} /> show excluded
        </label>
      </h3>
      {!rows ? <Loading /> : phone ? (
        /* Pattern B, and the shape it was measured on: six fields, one amount, two lines.
           Merchant is the identity and the SGD amount is the hero; date, source, category
           and the exclusion flag flow underneath as muted text. No key/value block — this
           row carries no second number, which is the whole test that assigned it here. */
        <Cards>
          {rows.map((r, i) => (
            <RowCard key={i} dim={!r.is_spend}
              name={r.merchant || r.description}
              hero={sgd(Number(r.amount_sgd))}
              heroClass={Number(r.amount_sgd) < 0 ? "neg" : "pos"}
              meta={[
                r.txn_date || "—",
                <span className="pill">{r.account_label}</span>,
                // Unclassified spend has a null category, and the table renders that cell
                // empty rather than inventing a word for it — so the card drops the item.
                ...(r.category ? [r.category + (r.subcategory ? ` · ${r.subcategory}` : "")] : []),
                ...(r.is_spend ? [] : [<span className="pill">{r.exclude_reason || "excluded"}</span>]),
              ]} />
          ))}
        </Cards>
      ) : (
        /* Pattern A above the card tier — the same reasoning as `portfolio/Transactions`, on
           a table that is 1196px natural against a 440px pane at 640.

           THE PIN IS `Date`, AND HERE THAT IS A CHOICE RATHER THAN THE DEFAULT. `Merchant` is
           the identity this row's card leads with, and pinning it was rejected on one
           measurement: the column is 561px, because the merchant string is unbounded free
           text out of the bank statements and the longest real one is what sets the width. A
           561px pin in a 440px window is a pinned column that covers the whole screen and
           never lets a number through — the pattern inverted. Bounding it would mean a second
           rule in a tier whose whole claim is that it holds exactly one, so the pin takes the
           column that was already first and `Merchant` stays one scroll-step to its right. */
        <div className="pinned">
        <table>
          <thead><tr>
            <th className="l">Date</th><th className="l">Source</th><th className="l">Merchant</th>
            <th className="l">Category</th><th>Amount</th><th className="l">Flag</th>
          </tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} style={r.is_spend ? null : { opacity: 0.55 }}>
                <td className="l mut">{r.txn_date || "—"}</td>
                <td className="l mut">{r.account_label}</td>
                <td className="l">{r.merchant || r.description}</td>
                <td className="l">{r.category}{r.subcategory ? <span className="mut"> · {r.subcategory}</span> : null}</td>
                <td className={Number(r.amount_sgd) < 0 ? "neg" : "pos"}>{sgd(Number(r.amount_sgd))}</td>
                <td className="l mut" style={{ fontSize: 11 }}>{r.is_spend ? "" : (r.exclude_reason || "excluded")}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </div>
  );
}
