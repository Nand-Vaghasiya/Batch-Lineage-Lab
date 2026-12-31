import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { X } from "lucide-react";
import {
  place,
  positions,
  kg,
  type State,
  type Case,
  type Submit,
  type Open,
} from "./model";
export type Form = Parameters<Open>[0];
const titles = {
  login: "Sign in to the mill",
  logout: "Sign out",
  stock: "Record stock",
  recall: "Start recall drill",
  confirm: "Quarantine traced lots",
  dispose: "Record disposition",
  close: "Close drill",
  cancel: "Cancel drill",
};
function Qty({ name, max }: { name: string; max?: number }) {
  return (
    <label>
      Quantity (kg)
      <input
        name={name}
        required
        type="number"
        min={1}
        max={max || 1000000}
        step={1}
      />
    </label>
  );
}
function Output({ i }: { i: number }) {
  return (
    <fieldset>
      <legend>New lot {i + 1}</legend>
      <div className="fields">
        <label>
          Lot code
          <input
            required
            name={"lot" + i}
            minLength={2}
            maxLength={20}
            pattern="[a-zA-Z0-9][a-zA-Z0-9\-]{1,19}"
          />
        </label>
        <label>
          Material
          <input required name={"name" + i} maxLength={60} />
        </label>
        <Qty name={"out" + i} />
      </div>
    </fieldset>
  );
}
function Stock({
  s,
  lot,
  mode,
  change,
}: {
  s: State;
  lot: string;
  mode: string;
  change: (v: string) => void;
}) {
  const [loc, set] = useState("MILL"),
    [count, n] = useState(2);
  const choices = s.balances.filter((b) => b.location === loc);
  const opts = choices.map((b) => (
    <option key={b.lot} value={b.lot}>
      {b.lot} · {kg(b.available)} available{b.held ? " · held" : ""}
    </option>
  ));
  const transform = mode === "Split" || mode === "Merge";
  return (
    <>
      <div className="fields">
        <label>
          Operation
          <select
            value={mode}
            onChange={(e) => {
              change(e.target.value);
              n(2);
            }}
          >
            {["Receive", "Transfer", "Ship", "Split", "Merge"].map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
        <label>
          {mode === "Receive" || transform ? "Location" : "From"}
          <select
            name="location"
            value={loc}
            onChange={(e) => set(e.target.value)}
          >
            <option value="MILL">Mill</option>
            <option value="DEPOT">Depot</option>
          </select>
        </label>
        {transform && (
          <label>
            {mode === "Split" ? "Outputs" : "Inputs"}
            <select
              name="count"
              value={count}
              onChange={(e) => n(+e.target.value)}
            >
              {Array.from({ length: 11 }, (_, i) => (
                <option key={i}>{2 + i}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div key={mode + loc}>
        {mode !== "Receive" &&
          Array.from({ length: mode === "Merge" ? count : 1 }, (_, i) => (
            <div className="fields" key={i}>
              <label>
                Source lot {i + 1}
                <select
                  required
                  name={"src" + i}
                  defaultValue={
                    i === 0 && choices.some((b) => b.lot === lot) ? lot : ""
                  }
                >
                  <option disabled value="">
                    Select lot
                  </option>
                  {opts}
                </select>
              </label>
              <Qty name={"in" + i} />
            </div>
          ))}
        {mode !== "Receive" && !choices.length && (
          <p>No stock here. Choose another location or receive a lot.</p>
        )}
        {transform && (
          <p>
            Total input and output weights must match exactly. Use a unique code
            for each output.
          </p>
        )}
        {mode === "Receive" || transform ? (
          Array.from({ length: mode === "Split" ? count : 1 }, (_, i) => (
            <Output key={i} i={i} />
          ))
        ) : (
          <p>
            Destination ·{" "}
            {mode === "Ship"
              ? "Dispatch (external)"
              : loc === "MILL"
                ? "Depot"
                : "Mill"}
          </p>
        )}
      </div>
    </>
  );
}

export function Modal({
  s,
  form,
  lot,
  current,
  submit,
  dismiss,
  busy,
  error,
  onNew,
}: {
  s: State;
  form: Form;
  lot: string;
  current?: Case;
  submit: Submit;
  dismiss: () => void;
  busy: boolean;
  error: string;
  onNew: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [mode, change] = useState("Receive");
  const items = positions(s, new Set(current?.scope || []), true);
  const [index, set] = useState(0);
  const row = items[index],
    external = row?.location === "DISPATCH";
  useLayoutEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const data = new FormData(e.currentTarget);
    const get = (key: string) => String(data.get(key) ?? "");
    const location = get("location");
    const output = (i: number) => ({
      lot: get("lot" + i).toUpperCase(),
      name: get("name" + i),
      qty: +get("out" + i),
    });
    const input = (i: number) => ({ lot: get("src" + i), qty: +get("in" + i) });
    const path = "/recalls/" + current?.id;
    switch (form) {
      case "login":
        return submit(
          "/login",
          { user: get("user"), password: get("password") },
          "",
        );
      case "logout":
        return submit("/logout", {}, "Signed out");
      case "stock":
        if (mode === "Receive")
          return submit(
            "/receipts",
            { ...output(0), location },
            "Receipt recorded",
          );
        if (mode === "Split" || mode === "Merge")
          return submit(
            "/transformations",
            {
              location,
              inputs: Array.from(
                { length: mode === "Merge" ? +get("count") : 1 },
                (_, i) => input(i),
              ),
              outputs: Array.from(
                { length: mode === "Split" ? +get("count") : 1 },
                (_, i) => output(i),
              ),
            },
            mode + " recorded",
          );
        return submit(
          "/movements",
          {
            ...input(0),
            src: location,
            dst:
              mode === "Ship"
                ? "DISPATCH"
                : location === "MILL"
                  ? "DEPOT"
                  : "MILL",
          },
          mode === "Ship" ? "Shipment recorded" : "Transfer recorded",
        );
      case "recall":
        return submit(
          "/recalls",
          { lot, reason: get("reason") },
          "Draft created",
          onNew,
        );
      case "confirm":
        return submit(
          path + "/confirm",
          {
            lineage_version: current?.lineage_version,
            stock_version: current?.stock_version,
          },
          "Stock quarantined",
        );
      case "dispose":
        return submit(
          path + "/dispositions",
          {
            lot: row.lot,
            location: row.location,
            qty: +get("qty"),
            kind: external ? "RETURN" : "DISPOSE",
          },
          external ? "Returned into quarantine" : "Disposal recorded",
        );
      case "close":
      case "cancel":
        return submit(
          path + "/" + form,
          {},
          form === "close" ? "Drill closed" : "Draft cancelled",
        );
    }
  }
  return (
    <dialog
      ref={ref}
      aria-labelledby="title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) dismiss();
      }}
    >
      <form onSubmit={send}>
        <div className="spread">
          <h2 id="title">{titles[form]}</h2>
          <button
            disabled={busy}
            type="button"
            className="plain"
            onClick={dismiss}
            aria-label="Dismiss"
          >
            <X />
          </button>
        </div>
        {form === "login" && (
          <>
            <p>Local training workspace. Use the password set during setup.</p>
            <label>
              Demo account
              <select name="user">
                <option value="controller">Controller · all actions</option>
                <option value="clerk">Clerk · stock only</option>
                <option value="auditor">Auditor · read only</option>
                <option value="other">Controller · second mill</option>
              </select>
            </label>
            <label>
              Demo password
              <input
                required
                name="password"
                type="password"
                autoComplete="current-password"
              />
            </label>
          </>
        )}
        {form === "logout" && (
          <p>Return to the read-only view of the main mill?</p>
        )}
        {form === "stock" && (
          <Stock s={s} lot={lot} mode={mode} change={change} />
        )}
        {form === "recall" && (
          <>
            <p>
              Trace {lot} and every downstream lot. The next step previews
              affected stock before anything is held.
            </p>
            <label>
              Reason for drill
              <input
                name="reason"
                required
                maxLength={240}
                placeholder="e.g. Colour variance in indigo yarn"
              />
            </label>
          </>
        )}
        {form === "confirm" && (
          <p>
            Freeze all lots traced from {current?.lot}. Dispatched stock must be
            returned. Held material can only be disposed of in this drill.
          </p>
        )}
        {form === "dispose" && row && (
          <>
            <label>
              Held position
              <select value={index} onChange={(e) => set(+e.target.value)}>
                {items.map((b, i) => (
                  <option key={i} value={i}>
                    {b.lot} · {place(b.location)} · {kg(b.qty)}
                  </option>
                ))}
              </select>
            </label>
            <p>
              {external
                ? "Return into quarantine at the mill."
                : "Permanently dispose of held material."}
            </p>
            <Qty name="qty" max={row.qty} />
          </>
        )}
        {form === "close" && (
          <p>
            All positions have been accounted for. Closing the drill preserves
            its history and prevents further changes.
          </p>
        )}
        {form === "cancel" && (
          <p>
            End this drill without placing any holds? The cancelled case remains
            visible in history.
          </p>
        )}
        {error && (
          <p className="warning" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" disabled={busy} onClick={dismiss}>
            Back
          </button>
          <button
            type="submit"
            disabled={busy || (form === "dispose" && !row)}
            className="primary"
          >
            {busy
              ? "Saving…"
              : {
                  login: "Sign in",
                  logout: "Sign out",
                  stock: "Save operation",
                  recall: "Create draft",
                  confirm: "Place hold",
                  dispose: external ? "Return to mill" : "Dispose stock",
                  close: "Confirm closure",
                  cancel: "Confirm cancellation",
                }[form]}
          </button>
        </div>
      </form>
    </dialog>
  );
}
