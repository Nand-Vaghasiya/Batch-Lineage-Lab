import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { resolve } from "node:path";
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
const click = (p: Page, name: string) =>
  button(p, name).click({ timeout: 6000 });
const capture = async (p: Page, name: string) => {
  await p.evaluate(() => document.fonts.ready);
  if (process.env.EVIDENCE_DIR)
    await p.screenshot({
      path: resolve(process.env.EVIDENCE_DIR, name + ".png"),
    });
};
async function scan(p: Page) {
  const violations = (
    await new AxeBuilder({ page: p })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze()
  ).violations;
  expect
    .soft(violations.map((x) => [x.id, x.nodes.map((n) => n.target)]))
    .toEqual([]);
  expect
    .soft(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    )
    .toBe(true);
}
async function login(p: Page) {
  await p.goto("/");
  await click(p, "Sign in");
  await p.getByLabel("Demo password").fill(process.env.DEMO_PASSWORD!);
  await p.locator("dialog button[type=submit]").click();
  await expect(button(p, "Record stock")).toBeVisible();
}
test("real dataset, responsive reading, keyboard, zoom and optional audit", async ({
  page: p,
}) => {
  await login(p);
  for (const [width, height] of [
    [1440, 900],
    [1280, 800],
    [390, 844],
    [720, 450],
  ]) {
    await p.setViewportSize({ width, height });
    await p.reload();
    await expect(p.getByText("720 kg", { exact: true })).toBeVisible();
    await p.waitForTimeout(200);
    await capture(p, "lineage-" + width);
    await scan(p);
    if (width === 390) {
      await expect(button(p, "Table")).toHaveAttribute("aria-pressed", "true");
      await p
        .locator(".rows button")
        .filter({ hasText: "Twill blend" })
        .click();
      await expect(p.locator(".inspector")).toContainText("MX-201");
    }
  }
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.reload();
  const input = p.getByLabel("Find a lot");
  await input.fill("warp");
  await input.press("Enter");
  await expect(p.locator(".inspector h2")).toHaveText("DY-101");
  await click(p, "Zoom in");
  await click(p, "Fit diagram");
  await click(p, "Zoom out");
  await click(p, "Inspect YN-043 to MX-201 120 kg");
  await expect(p.locator(".hint")).toContainText("120 kg");
  await click(p, "Record stock");
  await p.keyboard.press("Escape");
  await expect(button(p, "Record stock")).toBeFocused();
  await click(p, "Ledger");
  await click(p, "Audit");
  await capture(p, "audit");
  await scan(p);
  await p.getByLabel("Search records").fill("no such record");
  await expect(p.getByText(/No matches/)).toBeVisible();
});
test("stale transfer, quarantine, rejected shipment, return and final disposal", async ({
  page: p,
  context,
}) => {
  await login(p);
  await click(p, "Start recall drill");
  await p.getByLabel("Reason for drill").fill("Indigo colour variance");
  await click(p, "Create draft");
  await click(p, "Preview impact");
  await expect(button(p, "Confirm quarantine")).toBeVisible();
  const other = await context.newPage();
  await other.goto("/");
  await click(other, "Record stock");
  await other.getByLabel("Operation").selectOption("Transfer");
  await other.locator("select[name=location]").selectOption("DEPOT");
  await other.getByLabel("Source lot").selectOption("RB-301");
  await other.getByLabel("Quantity").fill("1");
  await click(other, "Save operation");
  await expect(other.locator("dialog")).toHaveCount(0);
  await other.close();
  await click(p, "Confirm quarantine");
  await click(p, "Place hold");
  await expect(button(p, "Refresh preview")).toBeVisible();
  await expect(p.locator(".delta")).toHaveCount(2);
  await capture(p, "stale");
  await p.setViewportSize({ width: 390, height: 844 });
  await capture(p, "mobile-case");
  await scan(p);
  await p.setViewportSize({ width: 1440, height: 900 });
  await scan(p);
  await click(p, "Refresh preview");
  await click(p, "Confirm quarantine");
  await click(p, "Place hold");
  await expect(button(p, "Record disposition")).toBeVisible();
  await p.reload();
  await click(p, "Case desk");
  await expect(p.getByText(/560 kg held on site/)).toBeVisible();
  await click(p, "Record stock");
  await p.getByLabel("Operation").selectOption("Ship");
  await p.getByLabel("Source lot").selectOption("MX-201");
  await p.getByLabel("Quantity").fill("1");
  await click(p, "Save operation");
  await expect(p.getByRole("alert")).toContainText(
    /hold|quarant|recall|flagged|frozen/i,
  );
  await click(p, "Back");
  let release!: () => void;
  const pause = new Promise<void>((resolve) => {
    release = resolve;
  });
  await p.route(
    "**/api/state",
    async (route) => {
      await pause;
      await route.continue();
    },
    { times: 1 },
  );
  const trigger = button(p, "Record disposition");
  const box = await trigger.boundingBox();
  await click(p, "Refresh records");
  await expect(p.locator("main")).toHaveAttribute("inert", "");
  await p.mouse.click(box!.x + 10, box!.y + 10);
  await expect(p.locator("dialog")).toHaveCount(0);
  release();
  await expect(trigger).toBeEnabled();
  for (let i = 0; i < 5; i++) {
    await click(p, "Record disposition");
    const options = p.getByLabel("Held position");
    const label = await options.locator("option:checked").innerText();
    await p.getByLabel("Quantity").fill(label.split(" · ")[2].split(" ")[0]);
    await click(
      p,
      label.includes("Dispatch") ? "Return to mill" : "Dispose stock",
    );
    await expect(p.locator("dialog")).toHaveCount(0);
  }
  await click(p, "Close drill");
  await click(p, "Confirm closure");
  await expect(p.getByText(/All affected stock/)).toBeVisible();
  await p.reload();
  await expect(p.getByText("No stock remaining").first()).toBeVisible();
  await expect(p.getByText("Consumed · 0 kg")).toHaveCount(0);
  await click(p, "Ledger");
  await expect(p.getByText(/Balances match/)).toBeVisible();
  await click(p, "Audit");
  await expect(p.getByText("Close", { exact: true })).toBeVisible();
});
test("acknowledged transfer, lost read, repeat intent and private logout", async ({
  page: p,
}) => {
  await login(p);
  async function stock(mode: string) {
    await click(p, "Record stock");
    await p.getByLabel("Operation").selectOption(mode);
  }
  async function save() {
    await click(p, "Save operation");
    await expect(p.locator("dialog")).toHaveCount(0);
  }
  await stock("Receive");
  await p.getByLabel("Lot code").fill("ZZ-01");
  await p.getByLabel("Material").fill("Grey cotton");
  await p.getByLabel("Quantity").fill("362");
  await save();
  const keys: string[] = [];
  p.on("request", (r) => {
    if (r.url().endsWith("/api/movements"))
      keys.push(r.headers()["idempotency-key"]);
  });
  await p.route("**/api/state", (r) => r.abort(), { times: 1 });
  for (let n = 0; n < 2; n++) {
    await stock("Transfer");
    await p.getByLabel("Source lot").selectOption("ZZ-01");
    await p.getByLabel("Quantity").fill("1");
    await save();
    if (!n) {
      await expect(p.getByRole("alert")).toContainText("Saved");
      await click(p, "Refresh records");
      await expect(button(p, "Refresh records")).toBeEnabled();
    }
  }
  expect(new Set(keys).size).toBe(2);
  const status = await (await p.request.get("/api/state")).json();
  expect(status.balances).toContainEqual({
    lot: "ZZ-01",
    location: "MILL",
    available: 360,
    held: 0,
  });
  await click(p, "Inspect YN-043 to MX-201 120 kg");
  await expect(p.locator(".hint")).toBeVisible();
  await click(p, "controller");
  await p.route("**/api/state", (r) => r.abort(), { times: 1 });
  await click(p, "Sign out");
  await expect(button(p, "Retry")).toBeVisible();
  await expect(p.locator(".inspector")).toHaveCount(0);
  await click(p, "Retry");
  await expect(button(p, "Sign in")).toBeVisible();
  await expect(p.locator(".hint")).toHaveCount(0);
});
test("rejoined branches expose every edge without overlapping controls", async ({
  page: p,
}) => {
  await login(p);
  await click(p, "Record stock");
  await p.getByLabel("Lot code").fill("CROSS-01");
  await p.getByLabel("Material").fill("Cotton");
  await p.getByLabel("Quantity").fill("360");
  await click(p, "Save operation");
  await expect(p.locator("dialog")).toHaveCount(0);
  const transform = async (
    inputs: [string, number][],
    outputs: [string, number][],
  ) => {
    await click(p, "Record stock");
    await p
      .getByLabel("Operation")
      .selectOption(inputs.length > 1 ? "Merge" : "Split");
    for (const [i, [id, q]] of inputs.entries()) {
      await p.locator("[name=src" + i + "]").selectOption(id);
      await p.locator("[name=in" + i + "]").fill(String(q));
    }
    for (const [i, [id, q]] of outputs.entries()) {
      await p.locator("[name=lot" + i + "]").fill(id);
      await p.locator("[name=name" + i + "]").fill("Cotton " + id);
      await p.locator("[name=out" + i + "]").fill(String(q));
    }
    await click(p, "Save operation");
    await expect(p.locator("dialog")).toHaveCount(0);
  };
  await transform(
    [["CROSS-01", 360]],
    [
      ["AA", 180],
      ["BB", 180],
    ],
  );
  await transform(
    [
      ["AA", 50],
      ["BB", 60],
    ],
    [["CC", 110]],
  );
  await transform(
    [
      ["AA", 130],
      ["BB", 120],
    ],
    [["DD", 250]],
  );
  for (const [from, to, qty] of [
    ["AA", "DD", 130],
    ["BB", "CC", 60],
    ["AA", "CC", 50],
    ["BB", "DD", 120],
  ]) {
    const item = button(p, from + " → " + to + " · " + qty + " kg");
    await item.focus();
    await p.keyboard.press("Enter");
    await expect(p.locator(".hint")).toContainText(
      from + " contributed " + qty + " kg to " + to,
    );
  }
});

test("annex-only lot and edge vanish even if logout read fails", async ({
  page,
}) => {
  const click = async (name: string) =>
    page.getByRole("button", { name, exact: true }).click({ timeout: 6000 });
  await page.goto("/");
  await click("Sign in");
  await page.getByLabel("Demo account").selectOption("other");
  await page.getByLabel("Demo password").fill(process.env.DEMO_PASSWORD!);
  await page.locator("dialog button[type=submit]").click();
  await click("Record stock");
  await page.getByLabel("Lot code").fill("PRIVATE-01");
  await page.getByLabel("Material").fill("Annex-only marker");
  await page.getByLabel("Quantity").fill("17");
  await click("Save operation");
  await expect(page.locator("dialog")).toHaveCount(0);
  await click("Record stock");
  await page.getByLabel("Operation").selectOption("Split");
  await page.locator("[name=src0]").selectOption("PRIVATE-01");
  await page.locator("[name=in0]").fill("17");
  for (let i = 0; i < 2; i++) {
    await page.locator("[name=lot" + i + "]").fill("PRIVATE-0" + (i + 2));
    await page.locator("[name=name" + i + "]").fill("Private annex");
    await page.locator("[name=out" + i + "]").fill(String(i + 8));
  }
  await click("Save operation");
  await expect(page.locator("dialog")).toHaveCount(0);
  await click("Inspect PRIVATE-01 to PRIVATE-02 8 kg");
  await expect(page.locator(".hint")).toContainText("PRIVATE-01");
  await click("Mill 2");
  await page.route("**/api/state", (r) => r.abort(), { times: 1 });
  await click("Sign out");
  await expect(page.getByRole("button", { name: "Retry" })).toBeVisible();
  await expect(page.locator("body")).not.toContainText("PRIVATE-");
  await click("Retry");
  await expect(
    page.getByRole("button", { name: "Sign in", exact: true }),
  ).toBeVisible();
  await expect(page.locator("body")).not.toContainText("PRIVATE-");
  await expect(page.locator(".hint")).toHaveCount(0);
});
