import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  FolderOpen,
  GitFork,
  LogIn,
  LogOut,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { active, read, type State, type Submit, type Open } from "./model";
import { Explorer } from "./Explorer";
import { Cases } from "./Cases";
import { Ledger } from "./Ledger";
import { Modal, type Form } from "./Forms";
import "@fontsource-variable/public-sans";
import "@fontsource/ibm-plex-mono/400.css";
import "./style.css";

const pages = ["Lineage", "Case desk", "Ledger"];
function App() {
  const [state, set] = useState<State>(),
    [page, go] = useState(0),
    [selected, pick] = useState("YN-042"),
    [id, select] = useState("");
  const [form, show] = useState<Form>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [notice, tell] = useState("");
  const retry = useRef({ payload: "", key: "" });
  async function refresh() {
    wait(true);
    fail("");
    tell("");
    try {
      set(await read());
    } catch {
      fail("Unable to reach the mill. Check your connection and retry.");
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(() => {
    if (!notice) return;
    const t = setTimeout(() => tell(""), 3000);
    return () => clearTimeout(t);
  }, [notice]);
  function nav(i: number) {
    go(i);
    tell("");
    fail("");
    window.scrollTo(0, 0);
  }
  const open: Open = (f) => {
    if (busy) return;
    fail("");
    tell("");
    show(f);
  };
  const submit: Submit = async (path, body, success, after) => {
    if (busy) return;
    wait(true);
    fail("");
    tell("");
    const data = JSON.stringify(body),
      payload = path + data;
    const key =
      retry.current.payload === payload
        ? retry.current.key
        : crypto.randomUUID();
    const business = !["/login", "/logout"].includes(path);
    if (business) retry.current = { payload, key };
    let saved = false;
    try {
      const res = await fetch("/api" + path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": state?.csrf ?? "",
          "Idempotency-Key": key,
        },
        body: data,
        signal: AbortSignal.timeout(15000),
      });
      if (!res.ok) {
        const detail = await res.json();
        if (
          (res.status === 401 && path !== "/login") ||
          res.status === 403 ||
          (res.status === 409 && path.endsWith("/confirm"))
        ) {
          show(undefined);
          if (res.status === 401 || res.status === 403) {
            set(undefined);
            select("");
            pick("YN-042");
            retry.current = { payload: "", key: "" };
          }
          set(await read());
        }
        if (detail.code !== "stale_preview")
          fail(detail.message || "Operation rejected. Check the entries.");
        return;
      }
      saved = true;
      // Acknowledged writes must never share a key with the next intention.
      retry.current = { payload: "", key: "" };
      if (!business) {
        set(undefined);
        show(undefined);
        select("");
        pick("YN-042");
      }
      const next = await read();
      set(next);
      show(undefined);
      after?.();
      tell(success);
      if (path === "/logout" || path === "/login") {
        select("");
        pick("YN-042");
      }
    } catch {
      if (saved) {
        show(undefined);
        fail(
          business
            ? "Saved. Refresh to read the latest stock."
            : "Session updated. Retry loading records.",
        );
      } else if (path === "/logout") {
        set(undefined);
        show(undefined);
        fail("Connection lost. Retry to check session status.");
      } else
        fail("Connection lost. Check the ledger or retry the same operation.");
    } finally {
      wait(false);
    }
  };
  if (!state)
    return (
      <main role="status">
        {error ? (
          <>
            {error} <button onClick={refresh}>Retry</button>
          </>
        ) : (
          "Loading mill records…"
        )}
      </main>
    );
  const s = state,
    lot = s.lots.find((l) => l.lot === selected)?.lot || s.lots[0]?.lot || "";
  const current = s.cases.find((c) => c.id === id) ?? active(s) ?? s.cases[0];
  return (
    <>
      <header inert={busy && !form}>
        <div className="bar">
          <div className="brand">
            <svg
              aria-hidden="true"
              width="32"
              height="32"
              viewBox="0 0 32 32"
              fill="none"
              stroke="currentColor"
              strokeWidth="4"
            >
              <path d="M3 9 16 2l13 7-13 7zM3 16l13 7 13-7M3 23l13 7 13-7" />
            </svg>
            Batch Lineage Lab
          </div>
          <nav>
            {pages.map((p, i) => {
              const Icon = [GitFork, FolderOpen, BookOpen][i];
              return (
                <button
                  key={p}
                  aria-current={page === i ? "page" : undefined}
                  onClick={() => nav(i)}
                >
                  <Icon />
                  {p}
                  {i === 1 && active(s) && (
                    <span className="dot" aria-hidden="true" />
                  )}
                </button>
              );
            })}
          </nav>
          <div className="account">
            <span>
              <ShieldCheck />
              Synthetic mill
            </span>
            <button onClick={() => open(s.user ? "logout" : "login")}>
              {s.user ? (
                <>
                  {s.user === "other" ? "Mill 2" : s.user}
                  <LogOut />
                </>
              ) : (
                <>
                  <LogIn />
                  Sign in
                </>
              )}
            </button>
          </div>
        </div>
      </header>
      <main inert={busy && !form} key={s.user ?? "guest"}>
        <div className="heading spread">
          <div>
            <div className="training">Synthetic mill · Training only</div>
            <h1>{["Lot lineage", "Case desk", "Movement ledger"][page]}</h1>
            <p>
              {
                [
                  "Select a lot to trace its inputs and downstream exposure.",
                  "Review affected stock, place holds and account for returns.",
                  "Review stock changes and the actions behind them.",
                ][page]
              }
            </p>
          </div>
          <div className="actions">
            <button
              aria-label="Refresh records"
              title="Refresh records"
              disabled={busy}
              onClick={refresh}
            >
              <RefreshCw />
            </button>
            {s.role === "controller" || s.role === "clerk" ? (
              <button className="primary" onClick={() => open("stock")}>
                <Plus />
                Record stock
              </button>
            ) : (
              <span className="mono">Read only</span>
            )}
          </div>
        </div>
        {!form && error && (
          <p role="alert" className="warning">
            {error}
          </p>
        )}
        <div role="status">{notice && <p className="ok">{notice}</p>}</div>
        {page === 0 ? (
          <>
            <Explorer
              s={s}
              lot={lot}
              pick={pick}
              open={open}
              cases={() => {
                select("");
                nav(1);
              }}
            />
            <Ledger s={s} more={() => nav(2)} />
          </>
        ) : page === 1 ? (
          <Cases
            s={s}
            current={current}
            select={select}
            open={open}
            explore={(code) => {
              if (code) pick(code);
              nav(0);
            }}
            submit={submit}
            busy={busy}
          />
        ) : (
          <Ledger s={s} />
        )}
        <footer>
          Training data only · Local rehearsal{" "}
          <span>
            Lineage v{s.lineage_version} / Stock v{s.stock_version}
          </span>
        </footer>
      </main>
      {form && (
        <Modal
          s={s}
          form={form}
          lot={lot}
          current={current}
          submit={submit}
          dismiss={() => {
            show(undefined);
            fail("");
          }}
          busy={busy}
          error={error}
          onNew={() => {
            select("");
            nav(1);
          }}
        />
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
