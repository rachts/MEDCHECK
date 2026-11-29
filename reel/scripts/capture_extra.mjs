import { chromium } from 'playwright-core';
import path from 'node:path';

const CHROME_PATH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const APP_URL = 'http://localhost:5173';
const OUT_DIR = path.resolve(import.meta.dirname, '../captured');

async function waitForFonts(page) {
  await page.evaluate(async () => {
    if (document.fonts && document.fonts.ready) {
      await document.fonts.ready;
    }
  });
}

async function addBasketExact(page, medName) {
  const inp = page.locator('input[aria-label="Medicine search query"]');
  await inp.fill(medName);
  await page.waitForTimeout(80);
  await page.locator('button[aria-label="Add medicine to basket"]').click();
  await page.waitForTimeout(140);
}

async function addBasketFromDropdown(page, medName) {
  const inp = page.locator('input[aria-label="Medicine search query"]');
  await inp.fill(medName);
  const item = page.locator(`div[role="button"]:has-text("${medName}")`).first();
  await item.waitFor({ state: 'visible', timeout: 8000 });
  await item.click();
  await page.waitForTimeout(140);
}

async function run() {
  const browser = await chromium.launch({
    executablePath: CHROME_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-gpu', '--font-render-hinting=none'],
  });

  try {
    const ctx = await browser.newContext({
      viewport: { width: 1440, height: 1000 },
      deviceScaleFactor: 2,
    });
    const page = await ctx.newPage();

    await page.goto(`${APP_URL}/app`, { waitUntil: 'networkidle' });
    await waitForFonts(page);
    await page.waitForTimeout(300);

    const clearBtn = page.locator('button[aria-label="Clear all medicines from basket"]');
    if (await clearBtn.isVisible().catch(() => false)) {
      await clearBtn.click();
      await page.waitForTimeout(150);
    }

    for (const m of ['Dolo 650', 'Ecosprin 75', 'Telma 40', 'Glycomet 500']) {
      await addBasketExact(page, m);
    }

    await page.locator('button[aria-label="Analyze Medicine Safety"]').click();
    await page.waitForSelector('h2:has-text("No known interactions")', { timeout: 20000 });
    await page.waitForTimeout(500);

    // 1. Full 4-drug InteractionNetworkGraph
    const net4 = page.locator('div.ed-sheet:has(h3:has-text("Interaction Network Web"))').first();
    await net4.screenshot({ path: path.join(OUT_DIR, 'network_4_full.png') });

    // Narrow 4-drug summary & network & individual chips
    await page.setViewportSize({ width: 620, height: 1400 });
    await page.waitForTimeout(200);
    const sum4 = page.locator('div.ed-sheet-safe:has(h2:has-text("No known interactions"))').first();
    await sum4.screenshot({ path: path.join(OUT_DIR, 'summary_4_narrow.png') });
    await page.locator('button:has-text("Matrix")').click();
    await page.waitForTimeout(200);
    await net4.screenshot({ path: path.join(OUT_DIR, 'network_4_full_narrow.png') });

    // Switch to Basket tab to capture crisp individual chip plates
    await page.locator('button:has-text("Basket")').click();
    await page.waitForTimeout(200);
    const chipNames = [
      ['Dolo 650', 'chip_dolo.png'],
      ['Ecosprin 75', 'chip_ecosprin.png'],
      ['Telma 40', 'chip_telma.png'],
      ['Glycomet 500', 'chip_glycomet.png'],
    ];
    for (const [name, fname] of chipNames) {
      const chip = page.locator(`[role="region"][aria-label="Medicine Basket"] div:has(> button[aria-label="View clinical profile for ${name}"])`).first();
      await chip.screenshot({ path: path.join(OUT_DIR, fname) });
    }

    // 2. Add Warfarin via dropdown (Rx tag) & analyze
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.waitForTimeout(200);
    await addBasketFromDropdown(page, 'Warfarin');
    await page.locator('button[aria-label="Analyze Medicine Safety"]').click();
    await page.waitForSelector('h2:has-text("Identified 2 potential interactions")', { timeout: 20000 });
    await page.waitForTimeout(500);

    const net5 = page.locator('div.ed-sheet:has(h3:has-text("Interaction Network Web"))').first();
    await net5.screenshot({ path: path.join(OUT_DIR, 'network_5_full.png') });

    // Capture Warfarin chip & Warfarin Food & Alcohol tab
    const chipWarf = page.locator(`[role="region"][aria-label="Medicine Basket"] div:has(> button[aria-label="View clinical profile for Warfarin"])`).first();
    await chipWarf.screenshot({ path: path.join(OUT_DIR, 'chip_warfarin.png') });

    // Click Food & Alcohol tab in right panel (Warfarin is currently selected)
    const foodTab = page.locator('[role="tab"]:has-text("Food")').first();
    if (await foodTab.isVisible().catch(() => false)) {
      await foodTab.click();
      await page.waitForTimeout(250);
      const profileSheet = page.locator('div.ed-sheet:has([role="tab"]:has-text("Food"))').first();
      await profileSheet.screenshot({ path: path.join(OUT_DIR, 'warfarin_food_panel.png') });
    }

    // Narrow 5-drug summary & network
    await page.setViewportSize({ width: 620, height: 1400 });
    await page.waitForTimeout(200);
    const sum5 = page.locator('div.ed-sheet-crit:has(h2:has-text("Identified 2 potential interactions"))').first();
    await sum5.screenshot({ path: path.join(OUT_DIR, 'summary_5_narrow.png') });
    await page.locator('button:has-text("Matrix")').click();
    await page.waitForTimeout(200);
    await net5.screenshot({ path: path.join(OUT_DIR, 'network_5_full_narrow.png') });

    // 3. Full unclipped Doctor Report modal
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.waitForTimeout(150);
    await page.locator('button:has-text("Doctor Report")').first().click();
    const drDialog = page.locator('[role="dialog"][aria-labelledby="doctor-report-title"]');
    await drDialog.waitFor({ state: 'visible', timeout: 5000 });
    await page.setViewportSize({ width: 760, height: 1850 });
    await page.waitForTimeout(350);
    await drDialog.screenshot({ path: path.join(OUT_DIR, 'doctor_report_full.png') });

    console.log('Extra captures done!');
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
