import {
  ArrowRight,
  ArrowRightLeft,
  ShieldAlert,
  ShieldCheck,
  RefreshCw,
} from "lucide-react";
import {
  terminal,
  kg,
  place,
  positions,
  pretty,
  sum,
  trace,
  type Case,
  type State,
  type Open,
  type Submit,
} from "./model";

export function Cases({
  s,
  current,
  select,
  open,
  explore,
  submit,
  busy,
}: {
  s: State;
  current?: Case;
  select: (id: string) => void;
  open: Open;
  explore: (id?: string) => void;
  submit: Submit;
  busy: boolean;
}) {
  if (!current)
    return (
      <section className="paper empty">
        <ShieldCheck size={32} />
        <h2>No drills recorded</h2>
        <p>
          Pick a source lot in the lineage diagram to see its exposure and start
          a drill.
        </p>
        <button className="primary" onClick={() => explore()}>
          Explore lots <ArrowRight />
        </button>
      </section>
    );
  const c = current,
    preview = c.status === "PREVIEWED",
    draft = c.status === "DRAFT",
    ended = terminal(c);
  const stale =
    preview &&
    (c.lineage_version !== s.lineage_version ||
      c.stock_version !== s.stock_version);
  const scope = draft || preview ? trace(s.edges, c.lot) : new Set(c.scope);
  const now = positions(s, scope, !draft && !preview);
  const keys = [
    ...new Set(
      [...c.targets, ...(ended ? [] : now)].map(
        (t) => t.lot + "@" + t.location,
      ),
    ),
  ];
  const can = s.role === "controller" && !ended;
  const pending = sum(now.filter((b) => b.location === "DISPATCH"));
  return (
    <div className="caseGrid">
      <aside className="paper queue">
        <h3>Case history</h3>
        {s.cases.map((k) => (
          <button
            aria-pressed={k.id === c.id}
            key={k.id}
            onClick={() => select(k.id)}
          >
            <span>
              <b>{k.lot}</b> · {pretty(k.status)}
              <small>{k.reason}</small>
            </span>
          </button>
        ))}
      </aside>
      <section className="paper detail">
        <div className="spread">
          <div className="eyebrow">
            <ShieldAlert />
            {pretty(c.status)}
          </div>
          <button className="plain" onClick={() => explore(c.lot)}>
            Trace {c.lot} <ArrowRight />
          </button>
        </div>
        <h2>{c.reason}</h2>
        <small className="mono">Case {c.id}</small>
        {stale && (
          <p role="alert" className="warning">
            Stock or lineage changed. Compare the positions below and refresh
            the preview before confirming.
          </p>
        )}
        {ended ? (
          <p>
            {c.status === "CLOSED"
              ? "All affected stock was accounted for."
              : "Drill cancelled before quarantine."}
          </p>
        ) : (
          <p>
            {scope.size} traced lots · {kg(sum(now) - pending)}{" "}
            {draft || preview ? "on site" : "held on site"} · {kg(pending)}{" "}
            awaiting return
          </p>
        )}
        <p className="muted">
          A blend counts in full even when only one input is affected. Each
          position counts once.
        </p>
        <div className="pList" role="table" aria-label="Recall positions">
          <div role="row">
            <strong role="columnheader">Lot / site</strong>
            <strong role="columnheader">Preview</strong>
            <strong role="columnheader">
              {ended ? "Final hold" : draft || preview ? "Now" : "Held / due"}
            </strong>
          </div>
          {keys.map((key) => {
            const [id, loc] = key.split("@");
            const was = sum(
                c.targets.filter((t) => t.lot === id && t.location === loc),
              ),
              qty = ended
                ? 0
                : sum(now.filter((t) => t.lot === id && t.location === loc));
            return (
              <div
                role="row"
                key={key}
                className={stale && was !== qty ? "delta" : ""}
              >
                <span role="rowheader">
                  {id} · {place(loc)}
                </span>
                <span role="cell">{draft ? "—" : kg(was)}</span>
                <b role="cell">{kg(qty)}</b>
              </div>
            );
          })}
        </div>
        <p className="muted">
          {draft
            ? "No stock has been reserved."
            : preview
              ? "The preview is a snapshot. Confirm to freeze all traced lots."
              : !ended && pending
                ? "Return dispatch stock to the mill before disposal."
                : ""}
        </p>
        {can ? (
          <div className="actions">
            {(draft || preview) && (
              <button disabled={busy} onClick={() => open("cancel")}>
                Cancel drill
              </button>
            )}
            {(draft || stale) && (
              <button
                disabled={busy}
                className="primary"
                onClick={() =>
                  submit("/recalls/" + c.id + "/preview", {}, "Preview saved")
                }
              >
                <RefreshCw />
                {draft ? "Preview impact" : "Refresh preview"}
              </button>
            )}
            {preview && !stale && (
              <button
                className="primary"
                disabled={!sum(now)}
                onClick={() => open("confirm")}
              >
                Confirm quarantine
              </button>
            )}
            {!draft &&
              !preview &&
              (sum(now) > 0 ? (
                <button className="primary" onClick={() => open("dispose")}>
                  <ArrowRightLeft />
                  Record disposition
                </button>
              ) : (
                <button
                  className="primary"
                  disabled={!s.reconciled}
                  onClick={() => open("close")}
                >
                  Close drill
                </button>
              ))}
          </div>
        ) : (
          !ended && <p>A controller can manage this case.</p>
        )}
      </section>
    </div>
  );
}
