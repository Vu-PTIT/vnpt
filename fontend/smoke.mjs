import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  channel: process.env.BROWSER || "chrome",
});
try {
  const page = await browser.newPage({
    viewport: { width: 1366, height: 850 },
  });
  await page.goto("http://127.0.0.1:8765");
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
  await page.locator(".submission summary").click()
  await page.getByLabel("Mã batch").fill("../invalid")
  await page.getByText("Đóng gói ZIP",{exact:true}).click()
  await page.locator(".submission [role=alert]").waitFor()
  await page.locator(".submission summary").click()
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

