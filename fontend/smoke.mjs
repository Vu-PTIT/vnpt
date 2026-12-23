import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  channel: process.env.BROWSER || "chrome",
});
try {
  const page = await browser.newPage({
    viewport: { width: 1366, height: 850 },
  });
  const origin = "http://127.0.0.1:" + (process.env.LAB_PORT || "8765");
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (
      url.origin !== origin ||
      (route.request().method() === "POST" && url.pathname !== "/api/run")
    ) {
      return route.abort();
    }
    return route.continue();
  });
  await page.goto(origin);
  await page.waitForSelector(".item");
  assert.equal(await page.locator(".item").count(), 106);
  await page.getByRole("button", { name: "Public", exact: true }).click();
  assert.equal(await page.locator(".item").count(), 100);
  await page.getByRole("button", { name: "Tất cả", exact: true }).click();
  await page.route("**/api/vnpt", (route) => {
    const data = route.request().postDataJSON();
    assert.equal(data.model, "v-swift");
    return route.fulfill({
      json: {
        kind: data.task ? "sample" : "ping",
        answer: "OK",
        tokens: 10,
        model: data.model,
        ms: 8,
        id: "mock",
        evaluation: data.task ? { wrong: [], extra: [], total: 7 } : null,
      },
    });
  });
  await page.getByText("Thử kết nối", { exact: true }).click();
  await page.getByText(/Đã kết nối/).waitFor();
  await page.locator(".item").nth(1).click();
  await page.getByText("Giải thử với AI").click();
  await page.getByText(/7 \/ 7 trường đúng/).waitFor();
  await page.keyboard.press("Escape");
  await page.locator(".item").first().click();
  await page.getByText("Lập kế hoạch", { exact: true }).waitFor();
  await page.locator("aside .primary").click();
  await page.waitForSelector("aside .passed,aside .failed");
  await page.keyboard.press("Escape");
  await page.locator(".submission > summary").click();
  if (process.env.LAB_JOB) {
    const job = process.env.LAB_JOB;
    await page.getByRole("tab").filter({ hasText: job }).first().click();
    await page.locator(".batch-signals").waitFor();
    const signals = page.locator(".signals-list button");
    if (await signals.count()) {
      const btn = signals.first();
      const count = Number(await btn.locator("b").textContent());
      await btn.click();
      await page.waitForFunction(
        (n) => document.querySelectorAll(".trial-table tbody tr").length === n,
        count,
      );
      await page.locator(".step-trace summary").first().click();
      const actions = page.locator(".step-trace[open] .step-track button");
      await actions.first().click();
      assert.equal(await actions.first().getAttribute("aria-pressed"), "true");
      await page.setViewportSize({ width: 390, height: 844 });
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await page.setViewportSize({ width: 1366, height: 850 });
      await page
        .locator(".batch-signals")
        .screenshot({ path: process.env.TEMP + "/vnpt-signals.png" });
      await btn.click();
    }
  }
  await page.getByLabel("Mã batch").fill("../invalid");
  await page.getByText("Đóng gói ZIP", { exact: true }).click();
  await page.locator(".submission [role=alert]").waitFor();
  await page.locator(".submission > summary").click();
  await page.locator("main .primary").click();
  await page.getByText("106 / 106 đã kiểm tra").waitFor({ timeout: 90000 });
  console.log(await page.locator(".legend").innerText());
  await page.screenshot({ path: process.env.TEMP + "/vnpt-lab.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert.equal(await page.locator(".item .failed").count(), 0);
} finally {
  await browser.close();
}
