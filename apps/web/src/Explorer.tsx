import { useMemo, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Boxes,
  ChevronRight,
  Combine,
  Factory,
  GitFork,
  GitMerge,
  Grid2X2,
  Maximize,
  Minus,
  Network,
  Plus,
  ScanLine,
  Search,
  Truck,
  Warehouse,
} from "lucide-react";
import {
  active,
  kg,
  place,
  positions,
  sum,
  trace,
  type State,
  type Open,
  type Edge,
} from "./model";

function layout(s: State) {
  const rank = new Map<string, number>();
  function depth(id: string): number {
    const known = rank.get(id);
    if (known !== undefined) return known;
    const n = Math.max(
      0,
      ...s.edges.filter((e) => e.parent === id).map((e) => 1 + depth(e.child)),
    );
    rank.set(id, n);
    return n;
  }
  const cols = Math.max(...s.lots.map((l) => depth(l.lot)), 0) + 1;
  const groups = Array.from({ length: cols }, (_, i) =>
    s.lots
      .filter((l) => depth(l.lot) === cols - i - 1)
      .sort(
        (a, b) =>
          Number(!s.edges.some((e) => e.child === a.lot)) -
          Number(!s.edges.some((e) => e.child === b.lot)),
      ),
  );
  // Order each layer by the mean row of its parents to keep splits together.
  const order = new Map<string, number>();
  function centre(id: string) {
    const parents = s.edges
      .filter((e) => e.child === id)
      .map((e) => order.get(e.parent) ?? 0);
    return parents.length
      ? parents.reduce((a, b) => a + b, 0) / parents.length
      : Infinity;
  }
  for (const group of groups) {
    group.sort((a, b) => centre(a.lot) - centre(b.lot));
    group.forEach((l, i) => order.set(l.lot, i));
  }
  const rows = Math.max(...groups.map((g) => g.length), 1);
  const h = Math.max(380, rows * 124 + 20),
    w = cols * 272 - 48;
  const xy = new Map<string, { x: number; y: number }>();
  groups.forEach((col, i) =>
    col.forEach((l, k) =>
      xy.set(l.lot, {
        x: 24 + i * 272,
        y: h / 2 + (k - (col.length - 1) / 2) * 124,
      }),
    ),
  );
  // Crossed edges can share a midpoint. Use a separate inspectable list
  // when a label would cover another label or skip a whole column.
  const labels = new Set<string>();
  const crowded = s.edges.some((e) => {
    const a = xy.get(e.parent)!,
      b = xy.get(e.child)!;
    const key = a.x + "/" + (a.y + b.y);
    if (b.x - a.x !== 272 || labels.has(key)) return true;
    labels.add(key);
    return false;
  });
  return { xy, w, h, crowded };
}

export function Explorer({
  s,
  lot,
  pick,
  open,
  cases,
}: {
  s: State;
  lot: string;
  pick: (id: string) => void;
  open: Open;
  cases: () => void;
}) {
  const [table, setTable] = useState(
    () => matchMedia("(max-width: 720px)").matches,
  );
  const [query, search] = useState(""),
    [choice, inspect] = useState<Edge | null>(null);
  const edge =
    choice?.child === lot
      ? s.edges.find(
          (e) =>
            e.parent === choice.parent &&
            e.child === choice.child &&
            e.qty === choice.qty,
        )
      : undefined;
  const [zoom, setZoom] = useState(1),
    [width, resize] = useState(0);
  const canvas = useRef<HTMLDivElement>(null);
  const scope = trace(s.edges, lot),
    up = trace(s.edges, lot, true);
  const affected = positions(s, scope),
    total = sum(affected);
  const selected = s.lots.find((l) => l.lot === lot);
  const { xy, w, h, crowded } = useMemo(() => layout(s), [s]);
  const scale = Math.min(1, Math.max(0.85, width / w)) * zoom;
  useEffect(() => {
    const el = canvas.current;
    if (!el) return;
    const ro = new ResizeObserver(() => resize(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, [table]);
  useEffect(() => {
    if (!table && canvas.current) {
      const p = xy.get(lot);
      if (p && width)
        canvas.current.scrollTo({
          left: (p.x + 88) * scale - width / 2,
          top: p.y * scale - canvas.current.clientHeight / 2,
        });
    }
  }, [lot, table, scale, width, xy]);
  const results = s.lots.filter((l) =>
    (l.lot + " " + l.name).toLowerCase().includes(query.trim().toLowerCase()),
  );
  function select(id: string) {
    pick(id);
    search("");
    inspect(null);
  }
  if (!selected) return <p>No lots yet. Record a receipt to begin.</p>;
  const parent = s.edges.filter((e) => e.child === lot);
  const children = s.edges.filter((e) => e.parent === lot);
  const available = positions(s, new Set([lot]));
  const mixed = [...scope].filter(
    (code) => s.edges.filter((e) => e.child === code).length > 1,
  );
  return (
    <div className="workbench">
      <section className="chart" aria-label="Lot explorer">
        <div className="tools">
          <div
            className="find"
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) search("");
            }}
          >
            <Search size={16} />
            <input
              aria-label="Find a lot"
              placeholder="Find lot or material"
              value={query}
              onChange={(e) => search(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && results.length) select(results[0].lot);
                if (e.key === "Escape") search("");
              }}
            />
            {query && (
              <div className="results">
                {results.map((l) => (
                  <button key={l.lot} onClick={() => select(l.lot)}>
                    {l.lot} · {l.name}
                  </button>
                ))}
                {!results.length && <p>No matching lots</p>}
              </div>
            )}
          </div>
          <div className="switch">
            <button aria-pressed={!table} onClick={() => setTable(false)}>
              <Network />
              Diagram
            </button>
            <button aria-pressed={table} onClick={() => setTable(true)}>
              <Grid2X2 />
              Table
            </button>
          </div>
        </div>
        {table ? (
          <div
            className="rows"
            role="group"
            aria-label="Lots and relationships"
          >
            {s.lots.map((l) => (
              <button
                key={l.lot}
                aria-pressed={lot === l.lot}
                onClick={() => select(l.lot)}
              >
                <span>
                  <b>{l.lot}</b> {l.name}
                  <small>
                    {s.edges
                      .filter((e) => e.child === l.lot)
                      .map((e) => e.parent + " · " + kg(e.qty))
                      .join(" + ") || "Original receipt"}{" "}
                    →{" "}
                    {s.edges
                      .filter((e) => e.parent === l.lot)
                      .map((e) => e.child + " · " + kg(e.qty))
                      .join(", ") || "No outputs"}
                  </small>
                </span>
                <ChevronRight />
              </button>
            ))}
          </div>
        ) : (
          <div
            className="canvas"
            ref={canvas}
            tabIndex={0}
            aria-label="Lineage diagram. Use Table for a text alternative."
          >
            <div
              style={{ width: w * scale, height: h * scale, margin: "auto" }}
            >
              <div
                className="map"
                style={{
                  width: w,
                  height: h,
                  transform: "scale(" + scale + ")",
                }}
              >
                <svg width={w} height={h} aria-hidden="true">
                  {s.edges.map((e) => {
                    const a = xy.get(e.parent)!,
                      b = xy.get(e.child)!,
                      x = a.x + 176,
                      mid = (x + b.x) / 2;
                    return (
                      <path
                        key={e.parent + "/" + e.child}
                        d={
                          "M" +
                          x +
                          " " +
                          a.y +
                          " C" +
                          mid +
                          " " +
                          a.y +
                          " " +
                          mid +
                          " " +
                          b.y +
                          " " +
                          b.x +
                          " " +
                          b.y
                        }
                        stroke={
                          scope.has(e.parent) || up.has(e.child)
                            ? "#21766a"
                            : "#94a29c"
                        }
                        strokeWidth={edge === e ? 4 : 1.8}
                        fill="none"
                        strokeDasharray={
                          scope.has(e.parent) || up.has(e.child)
                            ? "none"
                            : "4 4"
                        }
                      />
                    );
                  })}
                </svg>
                {!crowded &&
                  s.edges.map((e) => {
                    const a = xy.get(e.parent)!,
                      b = xy.get(e.child)!;
                    return (
                      <button
                        key={e.parent + "/" + e.child}
                        className="edge"
                        style={{
                          left: (a.x + 176 + b.x) / 2,
                          top: (a.y + b.y) / 2,
                        }}
                        aria-label={
                          "Inspect " +
                          e.parent +
                          " to " +
                          e.child +
                          " " +
                          kg(e.qty)
                        }
                        aria-pressed={edge === e}
                        onClick={() => {
                          pick(e.child);
                          inspect(e);
                        }}
                      >
                        {kg(e.qty)}
                      </button>
                    );
                  })}
                {s.lots.map((l) => {
                  const p = xy.get(l.lot)!,
                    items = positions(s, new Set([l.lot])),
                    incoming = s.edges.filter((e) => e.child === l.lot),
                    out = s.edges.filter((e) => e.parent === l.lot);
                  const Icon =
                    incoming.length > 1
                      ? GitMerge
                      : !incoming.length
                        ? ScanLine
                        : out.length > 1
                          ? GitFork
                          : Boxes;
                  return (
                    <button
                      className={
                        "node " +
                        (scope.has(l.lot) || up.has(l.lot) ? "linked" : "")
                      }
                      key={l.lot}
                      aria-pressed={lot === l.lot}
                      onClick={() => select(l.lot)}
                      style={{ left: p.x, top: p.y }}
                    >
                      <span>
                        <Icon size={16} />
                        {l.lot}
                      </span>
                      <strong>{l.name}</strong>
                      <small>
                        {items.length
                          ? kg(sum(items)) +
                            " · " +
                            (items.length === 1
                              ? place(items[0].location)
                              : items.length + " sites")
                          : out.length
                            ? "Processed · " + kg(sum(out))
                            : "No stock remaining"}
                      </small>
                      {incoming.length > 0 && <i />}
                      {out.length > 0 && <i className="out" />}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        )}
        {!table && crowded && (
          <div className="links">
            <strong>Inspect connections</strong>
            {s.edges.map((e) => (
              <button
                key={e.parent + "/" + e.child}
                aria-pressed={e === edge}
                onClick={() => {
                  pick(e.child);
                  inspect(e);
                }}
              >
                {e.parent} → {e.child} · {kg(e.qty)}
              </button>
            ))}
          </div>
        )}
        {table ? (
          <div className="legend">
            {s.lots.length} lots · Select a row to inspect its exposure
          </div>
        ) : (
          <div className="legend">
            <span>
              <i />
              Trace
            </span>
            <span>
              <i />
              Other inputs
            </span>
            {!table && (
              <div className="zoom">
                <button
                  aria-label="Zoom out"
                  disabled={zoom <= 0.35}
                  onClick={() => setZoom(Math.max(0.35, zoom - 0.25))}
                >
                  <Minus />
                </button>
                <button
                  aria-label="Fit diagram"
                  onClick={() =>
                    setZoom(
                      Math.min(
                        1,
                        width / w / Math.max(0.85, Math.min(1, width / w)),
                        400 / h / Math.max(0.85, Math.min(1, width / w)),
                      ),
                    )
                  }
                >
                  <Maximize />
                </button>
                <button
                  aria-label="Zoom in"
                  disabled={zoom >= 2}
                  onClick={() => setZoom(zoom + 0.25)}
                >
                  <Plus />
                </button>
              </div>
            )}
          </div>
        )}
      </section>
      <aside className="inspector" aria-live="polite">
        <div className="eyebrow">
          <ScanLine />
          Selected lot
        </div>
        <h2>{lot}</h2>
        <div>
          {selected.name} ·{" "}
          {parent.length > 1
            ? "Blend"
            : parent.length
              ? "Derived lot"
              : "Raw material"}
        </div>
        {edge && (
          <p className="hint">
            {edge.parent} contributed {kg(edge.qty)} to {edge.child} in a{" "}
            {parent.length > 1 ? "merge" : "split"}.
          </p>
        )}
        <div className="position">
          {available.length
            ? kg(sum(available)) + " in stock"
            : children.length
              ? "Fully consumed in processing"
              : "No stock remaining"}
        </div>
        <div className="scope">
          <div className="spread">
            <h3>Recall exposure</h3>
            <b>{kg(total)}</b>
          </div>
          <p className="muted">
            Across {scope.size} traced lot{scope.size === 1 ? "" : "s"},
            including this lot
          </p>
          {["MILL", "DEPOT", "DISPATCH"].map((loc, i) => {
            const q = sum(affected.filter((b) => b.location === loc)),
              Icon = [Factory, Warehouse, Truck][i];
            return (
              <div className="place" key={loc}>
                <Icon />
                {place(loc)}
                <progress
                  aria-label={place(loc) + " share"}
                  value={q}
                  max={total || 1}
                />
                <b>{kg(q)}</b>
              </div>
            );
          })}
        </div>
        {mixed.length > 0 && (
          <div className="blend">
            <Combine />
            {mixed.length === 1
              ? mixed[0] +
                " contains mixed inputs. The full blend counts toward exposure."
              : "Each blended lot counts in full, once."}
          </div>
        )}
        {active(s) ? (
          <button className="primary wide" onClick={cases}>
            View active case <ArrowRight />
          </button>
        ) : s.role === "controller" ? (
          <button
            className="primary wide"
            disabled={!total}
            onClick={() => open("recall")}
          >
            Start recall drill <ArrowRight />
          </button>
        ) : !s.user ? (
          <button className="primary wide" onClick={() => open("login")}>
            Sign in to run a drill <ArrowRight />
          </button>
        ) : (
          <p>Only a controller can start a drill.</p>
        )}
      </aside>
    </div>
  );
}
