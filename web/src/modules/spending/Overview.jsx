import { useGet } from "@/lib/hooks.js";
import {
  ResponsiveContainer, Tooltip,
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
} from "recharts";
import { sgd, fmt, catName } from "@/lib/format.js";
import { ChartKey, Donut, TOOLTIP } from "@/charts.jsx";
import { categoryColour } from "@/palette.js";
import { Cards, RowCard, Tile, usePhone } from "@/cards.jsx";
import SpendTrend from "./SpendTrend.jsx";
import { Loading, Unreachable } from "@/status.jsx";

export default function SpendOverview() {
  // THE SPEND TREND'S TWO PAYLOADS ARE FETCHED HERE, not inside the card that draws them: a
  // view owns its fetching in this app, and a child that reached for a payload of its own
  // would be the only one that did. The window is its own endpoint rather than a parameter on
  // the trends call because a windowed key would embed a date that drifts every month, so a
  // re-captured fixture would write a *different* key and the old one would go dead.
  //
  // `{ error: true }` ON FAILURE RATHER THAN A NULL, which is the shape `sum` already uses
  // above: null is "still in flight" and the card draws nothing, where a failed window has to
  // be *stated* — a card that vanishes because a request failed reads as a card nobody built.
  const phone = usePhone();
  const sum = useGet("/api/spending/summary", { error: true });
  const trend = useGet("/api/spending/trends", { error: true });
  const spendWindow = useGet("/api/spending/window", { error: true });
  const undated = useGet("/api/spending/undated", null);
  if (!sum) return <Loading />;
  if (sum.error) return <Unreachable />;

  // `catName` because a null category is unclassified spend, not a nameless one; the stacked
  // chart below names that group itself, so the donut and list must name it the same way.
  const groups = sum.by_group.map((g) => ({ name: catName(g.category), value: Number(g.v) }));
  const total = sum.total_sgd;
  const top = groups[0];
  const lines = sum.by_subcategory.slice(0, 14);

  return (
    <div>
      <div className="tiles">
        <Tile lbl="Total Spend" val={sgd(total)} />
        <Tile lbl="Avg / Month" val={sgd(sum.avg_month_sgd)} />
        <Tile lbl="Top Category" val={top ? top.name : "—"} sub={top ? sgd(top.value) : ""} />
        <Tile lbl="Months Tracked" val={sum.months} />
      </div>
      <div className="grid2">
        {/* THE TWO CHARTS ON THIS PAGE ARE THE REASON THE MAP EXISTS. This donut's data is
            `by_group`, sorted by spend descending; the stacked bar's series are `groups`,
            sorted alphabetically. Indexing one array by each chart's own position would
            make Personal blue here and green ~600px further down, in one viewport. */}
        <Donut title="Spending by Category" data={groups} colourOf={categoryColour} />
        <div className="card">
          {/* The count is in the title because the card list below 640 has no header to
              carry it — see `cards.jsx`. It is the number of rows rendered, which is the
              top 14 rather than every line item. */}
          <h3>Top Line Items ({lines.length})</h3>
          {phone ? (
            /* Four columns, so this table was in the "already fits" bucket until it was
               measured: 471px, because the line-item column is unbounded free text from the
               database and the longest real one is 30 characters. Pattern A was rejected on
               the same number — pinning a 232px identity column is 70% of a 330px pane. The
               line item is the identity, its spend is the hero, and the category and share
               ride underneath: a ranked list, which is what the donut beside it becomes too. */
            <Cards>
              {lines.map((r, i) => (
                <RowCard key={i}
                  name={r.subcategory || "—"}
                  hero={sgd(Number(r.v))}
                  // The table renders a null category as an empty cell rather than naming
                  // it, so the card drops the item instead of printing an empty span.
                  meta={[...(r.category ? [r.category] : []),
                         `${fmt((Number(r.v) / total) * 100, 1)}%`]} />
              ))}
            </Cards>
          ) : (
          /* Pattern A above the card tier: 443px natural against a 388px card at 640, and a
             `max-content` table in an `auto-fit` track fits wider cards (478px in a 478px card
             at 768 and wider).

             `Category` IS THE PIN, AND THE 390px REJECTION DOES NOT TRANSFER. Pattern A was
             turned down for this table on a phone because pinning `Line item` — unbounded
             free text, 232px measured — is 70% of a 330px pane. That is not what happens
             here: the column that is already first is `Category`, 82px, and `Line item` sits
             beside it inside the window at every width in the tier, so the pin costs 19% and
             hides nothing. */
          <div className="pinned">
          <table>
            <thead><tr><th className="l">Category</th><th className="l">Line item</th><th>Spend</th><th>%</th></tr></thead>
            <tbody>
              {lines.map((r, i) => (
                <tr key={i}>
                  <td className="l mut">{r.category}</td>
                  <td className="l">{r.subcategory || "—"}</td>
                  <td>{sgd(Number(r.v))}</td>
                  <td className="mut">{fmt((Number(r.v) / total) * 100, 1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          )}
        </div>
      </div>
      {/* TRAJECTORY BEFORE THE PER-MONTH DETAIL, and a SIBLING of the grid above rather than a
          third child of it: coarse-to-fine survives, `.grid2` keeps exactly two children, and
          the stacked bar below is untouched — it still answers "what did I spend in March" on
          this same page. `SpendTrend` slices the array already fetched here, so one payload
          feeds both charts and they cannot disagree about a shared month. */}
      <SpendTrend trend={trend} spendWindow={spendWindow} undated={undated} />
      {/* `?.` IS LOAD-BEARING AND NOT DEFENSIVE PADDING. The catch above writes
          `{ error: true }`, which has no `series` — so an unguarded `.length` here throws out
          of render into the whole-app `ErrorBoundary`, and a failed trends request takes the
          entire view down instead of one card. `SpendTrend` above reads the same state and states the failure;
          this chart has nothing honest to draw without a series, so it renders nothing. */}
      {trend?.series?.length > 0 && (
        <div className="card" style={{ marginTop: 16 }}>
          <h3>Monthly Spend by Category</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={trend.series} margin={{ top: 8, right: 16, left: 8, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#222a33" vertical={false} />
              <XAxis dataKey="ym" tick={{ fill: "#8b949e", fontSize: 11 }} />
              <YAxis tick={{ fill: "#8b949e", fontSize: 11 }} tickFormatter={(v) => (v >= 1000 ? v / 1000 + "k" : v)} />
              <Tooltip formatter={(v) => sgd(v)} {...TOOLTIP} />
              {trend.groups.map((g) => (
                <Bar key={g} dataKey={g} stackId="s" fill={categoryColour(g)} />
              ))}
            </BarChart>
          </ResponsiveContainer>
          {/* The `<Legend>` this replaces was inside the chart, so its ~75px came out of the
              300px plot. The key and the bars agree because both ask the map for the
              same *name*; agreeing by a shared index would say nothing about the donut above. */}
          <ChartKey items={trend.groups.map((g) => ({ name: g, colour: categoryColour(g) }))} />
        </div>
      )}
    </div>
  );
}
