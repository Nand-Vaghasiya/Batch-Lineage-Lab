export type Lot = { lot: string; name: string };
export type Position = { lot: string; location: string; qty: number };
export type Edge = { parent: string; child: string; qty: number };
export type Case = {
  id: string;
  lot: string;
  reason: string;
  status:
    | "DRAFT"
    | "PREVIEWED"
    | "CANCELLED"
    | "QUARANTINED"
    | "RECONCILING"
    | "CLOSED";
  scope: string[];
  targets: Position[];
  lineage_version: number;
  stock_version: number;
};
export type State = {
  user: string | null;
  role: "controller" | "clerk" | "auditor" | null;
  csrf: string | null;
  lineage_version: number;
  stock_version: number;
  locations: string[];
  lots: Lot[];
  edges: Edge[];
  balances: {
    lot: string;
    location: string;
    available: number;
    held: number;
  }[];
  cases: Case[];
  movements: {
    action: string;
    lot: string;
    src: string | null;
    dst: string | null;
    qty: number;
    at: string;
  }[];
  audit: { action: string; user: string; detail: string; at: string }[];
  reconciled: boolean;
};
export function trace(edges: Edge[], root: string, reverse = false) {
  const seen = new Set([root]);
  for (const code of seen)
    for (const e of edges)
      if ((reverse ? e.child : e.parent) === code)
        seen.add(reverse ? e.parent : e.child);
  return seen;
}
export const terminal = (c: Case) => ["CLOSED", "CANCELLED"].includes(c.status);
export const active = (s: State) => s.cases.find((c) => !terminal(c));
export const positions = (s: State, scope: Set<string>, held = false) =>
  s.balances
    .filter((b) => scope.has(b.lot))
    .map((b) => ({
      lot: b.lot,
      location: b.location,
      qty: b.held + (held ? 0 : b.available),
    }))
    .filter((b) => b.qty);
export const sum = (rows: { qty: number }[]) =>
  rows.reduce((a, b) => a + b.qty, 0);
export const kg = (n: number) => n.toLocaleString("en-IN") + " kg";
export const place = (v: string | null) =>
  v
    ? ((
        { MILL: "Mill", DEPOT: "Depot", DISPATCH: "Dispatch" } as Record<
          string,
          string
        >
      )[v] ?? v)
    : "—";
export const pretty = (s: string) =>
  s.charAt(0).toUpperCase() + s.slice(1).toLowerCase().replaceAll("_", " ");
export const date = (s: string) =>
  new Date(s).toISOString().slice(0, 19).replace("T", " ");
export type Submit = (
  path: string,
  body: object,
  success: string,
  after?: () => void,
) => Promise<void>;
export type Open = (
  form:
    | "login"
    | "stock"
    | "recall"
    | "confirm"
    | "dispose"
    | "close"
    | "cancel"
    | "logout",
) => void;
export async function read(): Promise<State> {
  const response = await fetch("/api/state", {
    cache: "no-store",
    signal: AbortSignal.timeout(12000),
  });
  if (!response.ok) throw Error("Could not load the mill.");
  const s = await response.json();
  if (
    !Array.isArray(s.lots) ||
    !Array.isArray(s.balances) ||
    !Array.isArray(s.cases) ||
    typeof s.reconciled !== "boolean"
  )
    throw Error("Unexpected response.");
  return s;
}
