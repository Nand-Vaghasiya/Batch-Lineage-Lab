import { useState } from "react";
import { ArrowRight, CheckCircle2, AlertTriangle } from "lucide-react";
import { date, kg, place, pretty, type State } from "./model";
export function Ledger({ s, more }: { s: State; more?: () => void }) {
  const [query, set] = useState(""),
    [audit, toggle] = useState(false);
  const rows = audit
    ? s.audit.map((e) => [date(e.at), pretty(e.action), e.user, e.detail])
    : s.movements.map((e) => [
        date(e.at),
        pretty(e.action),
        e.lot,
        place(e.src) + " → " + place(e.dst),
        kg(e.qty),
      ]);
  const filtered = more
    ? rows.slice(0, 5)
    : rows.filter((r) =>
        r.join(" ").toLowerCase().includes(query.trim().toLowerCase()),
      );
  const headers = audit
    ? ["Time (UTC)", "Action", "Account", "Detail"]
    : ["Time (UTC)", "Movement", "Lot", "Route", "Quantity"];
  return (
    <section className="ledger paper">
      <div className="spread">
        {more ? (
          <>
            <h2>Recent movements</h2>
            <button className="plain" onClick={more}>
              View ledger <ArrowRight />
            </button>
          </>
        ) : (
          <>
            <div className="switch">
              <button aria-pressed={!audit} onClick={() => toggle(false)}>
                Movements
              </button>
              <button aria-pressed={audit} onClick={() => toggle(true)}>
                Audit
              </button>
            </div>
            <input
              type="search"
              value={query}
              placeholder="Search records"
              aria-label="Search records"
              onChange={(e) => set(e.target.value)}
            />
          </>
        )}
      </div>
      {!more && (
        <p className={s.reconciled ? "ok" : "warning"}>
          {s.reconciled ? (
            <>
              <CheckCircle2 />
              Balances match movement history · Latest 2,000 records per view
            </>
          ) : (
            <>
              <AlertTriangle />
              Balances differ from movement history
            </>
          )}
        </p>
      )}
      <table>
        <thead>
          <tr>
            {headers.map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {filtered.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j} data-label={headers[j]}>
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!filtered.length && (
        <p>{query ? "No matches. Clear your search." : "No records yet."}</p>
      )}
    </section>
  );
}
