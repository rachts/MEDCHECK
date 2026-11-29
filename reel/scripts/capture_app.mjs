import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';

const CHROME_PATH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const APP_URL = 'http://localhost:5173';
const OUT_DIR = path.resolve(import.meta.dirname, '../captured');

fs.mkdirSync(OUT_DIR, { recursive: true });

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
  await page.waitForTimeout(100);
  const addBtn = page.locator('button[aria-label="Add medicine to basket"]');
  await addBtn.click();
  await page.waitForTimeout(160);
}

async function addBasketFromDropdown(page, medName) {
  const inp = page.locator('input[aria-label="Medicine search query"]');
  await inp.fill(medName);
  const item = page.locator(`div[role="button"]:has-text("${medName}")`).first();
  await item.waitFor({ state: 'visible', timeout: 8000 });
  await item.click();
  await page.waitForTimeout(160);
}

async function run() {
  const browser = await chromium.launch({
    executablePath: CHROME_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-gpu', '--font-render-hinting=none'],
  });

  const capturedData = {};

  try {
    const ctx = await browser.newContext({
      viewport: { width: 1440, height: 1000 },
      deviceScaleFactor: 2,
    });
    const page = await ctx.newPage();

    page.on('response', async (resp) => {
      if (resp.url().includes('/api/check') && resp.status() === 200) {
        try {
          const json = await resp.json();
          const key = `check_${(json.medicines || []).length}`;
          capturedData[key] = json;
        } catch {}
      }
      if (resp.url().includes('/api/chat') && resp.status() === 200) {
        try {
          const json = await resp.json();
          capturedData[`chat_${json.medicine}`] = json;
        } catch {}
      }
    });

    // 1. Landing Page captures
    console.log('1. Capturing Landing Page...');
    await page.goto(`${APP_URL}/`, { waitUntil: 'networkidle' });
    await waitForFonts(page);
    await page.waitForTimeout(400);
    await page.screenshot({ path: path.join(OUT_DIR, 'landing_desktop.png') });
    await page.locator('section.ed-hero').screenshot({ path: path.join(OUT_DIR, 'landing_hero_section.png') });

    await page.setViewportSize({ width: 820, height: 1200 });
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT_DIR, 'landing_portrait.png') });

    // 2. Safety Dashboard (/app)
    console.log('2. Opening Safety Dashboard (/app)...');
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto(`${APP_URL}/app`, { waitUntil: 'networkidle' });
    await waitForFonts(page);
    await page.waitForTimeout(300);

    const clearBtn = page.locator('button[aria-label="Clear all medicines from basket"]');
    if (await clearBtn.isVisible().catch(() => false)) {
      await clearBtn.click();
      await page.waitForTimeout(200);
    }

    const basketRegion = page.locator('[role="region"][aria-label="Medicine Basket"]');
    await basketRegion.screenshot({ path: path.join(OUT_DIR, 'basket_empty.png') });

    // Add 4 Indian medicines step-by-step
    const meds4 = ['Dolo 650', 'Ecosprin 75', 'Telma 40', 'Glycomet 500'];
    for (let i = 0; i < meds4.length; i++) {
      console.log(`Adding ${meds4[i]}...`);
      await addBasketExact(page, meds4[i]);
      await basketRegion.screenshot({ path: path.join(OUT_DIR, `basket_step_${i + 1}.png`) });
    }

    // Also capture each individual chip cleanly from narrow viewport
    console.log('Running 4-medicine safety check...');
    await page.locator('button[aria-label="Analyze Medicine Safety"]').click();
    await page.waitForSelector('h2:has-text("No known interactions")', { timeout: 20000 });
    await page.waitForTimeout(600);

    await page.screenshot({ path: path.join(OUT_DIR, 'app_4_desktop.png') });
    await basketRegion.screenshot({ path: path.join(OUT_DIR, 'basket_4_analyzed.png') });

    const summary4 = page.locator('h2:has-text("No known interactions")').locator('..').locator('..');
    await summary4.screenshot({ path: path.join(OUT_DIR, 'summary_4.png') });

    const networkWeb = page.locator('h3:has-text("Interaction Network Web")').locator('..').locator('..').locator('..');
    await networkWeb.screenshot({ path: path.join(OUT_DIR, 'network_4.png') });

    // Narrow portrait capture of 4-drug basket & results
    await page.setViewportSize({ width: 580, height: 1200 });
    await page.waitForTimeout(250);
    await basketRegion.screenshot({ path: path.join(OUT_DIR, 'basket_4_narrow.png') });
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.waitForTimeout(200);

    // 3. Add Warfarin (5th medicine via dropdown so it has authentic Rx tag) -> Run check
    console.log('Adding Warfarin via clinical search...');
    await addBasketFromDropdown(page, 'Warfarin');
    await basketRegion.screenshot({ path: path.join(OUT_DIR, 'basket_step_5_stale.png') });

    console.log('Running 5-medicine safety check...');
    await page.locator('button[aria-label="Analyze Medicine Safety"]').click();
    await page.waitForSelector('h2:has-text("Identified 2 potential interactions")', { timeout: 20000 });
    await page.waitForTimeout(600);

    await page.screenshot({ path: path.join(OUT_DIR, 'app_5_desktop.png') });
    await basketRegion.screenshot({ path: path.join(OUT_DIR, 'basket_5_analyzed.png') });

    const summary5 = page.locator('h2:has-text("Identified 2 potential interactions")').locator('..').locator('..');
    await summary5.screenshot({ path: path.join(OUT_DIR, 'summary_5.png') });
    await networkWeb.screenshot({ path: path.join(OUT_DIR, 'network_5.png') });

    // Capture the CRITICAL interaction card (case-insensitive aria-label)
    const critCard = page.locator('article[aria-label*="ecosprin 75" i][aria-label*="warfarin" i]').first();
    await critCard.scrollIntoViewIfNeeded();
    await page.waitForTimeout(200);
    await critCard.screenshot({ path: path.join(OUT_DIR, 'interaction_critical.png') });

    const modCard = page.locator('article[aria-label*="dolo 650" i][aria-label*="warfarin" i]').first();
    if (await modCard.isVisible().catch(() => false)) {
      await modCard.screenshot({ path: path.join(OUT_DIR, 'interaction_moderate.png') });
    }

    const radarCard = page.locator('h3:has-text("Side Effect Amplification Alert")').locator('..').locator('..').locator('..');
    if (await radarCard.isVisible().catch(() => false)) {
      await radarCard.scrollIntoViewIfNeeded();
      await page.waitForTimeout(150);
      await radarCard.screenshot({ path: path.join(OUT_DIR, 'side_effects_5.png') });
    }

    const timelineCard = page.locator('#food-timeline');
    await timelineCard.scrollIntoViewIfNeeded();
    await page.waitForTimeout(200);
    await timelineCard.screenshot({ path: path.join(OUT_DIR, 'timeline_5.png') });

    // Capture crisp narrow (620px) versions for vertical video
    await page.setViewportSize({ width: 620, height: 1400 });
    await page.waitForTimeout(250);
    await page.locator('button:has-text("Matrix")').click();
    await page.waitForTimeout(250);
    await timelineCard.scrollIntoViewIfNeeded();
    await timelineCard.screenshot({ path: path.join(OUT_DIR, 'timeline_5_narrow.png') });
    await critCard.scrollIntoViewIfNeeded();
    await critCard.screenshot({ path: path.join(OUT_DIR, 'interaction_critical_narrow.png') });
    await networkWeb.scrollIntoViewIfNeeded();
    await networkWeb.screenshot({ path: path.join(OUT_DIR, 'network_5_narrow.png') });

    // 4. Stomach Guardian Modal (tall viewport so entire workings ledger renders without scroll clipping)
    console.log('Opening Stomach Guardian Modal...');
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    await page.locator('[aria-label*="Stomach Guardian stomach risk score"]').click();
    const sgDialog = page.locator('[role="dialog"][aria-labelledby="stomach-modal-title"]');
    await sgDialog.waitFor({ state: 'visible', timeout: 5000 });
    await page.setViewportSize({ width: 740, height: 1750 });
    await page.waitForTimeout(400);
    await sgDialog.screenshot({ path: path.join(OUT_DIR, 'stomach_guardian_full.png') });

    // Also capture tightly focused on the Score Hero + How the Score Adds Up ledger
    await page.setViewportSize({ width: 740, height: 1200 });
    await page.waitForTimeout(200);
    await sgDialog.locator('h3:has-text("How the Score Adds Up")').scrollIntoViewIfNeeded();
    await page.waitForTimeout(200);
    await sgDialog.screenshot({ path: path.join(OUT_DIR, 'stomach_guardian_workings.png') });

    await page.locator('button[aria-label="Close Stomach Guardian score breakdown"]').click();
    await page.waitForTimeout(250);

    // 5. Doctor Report Modal
    console.log('Opening Doctor Report Modal...');
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.waitForTimeout(200);
    await page.locator('button:has-text("Doctor Report")').first().click();
    const drDialog = page.locator('[role="dialog"][aria-labelledby="doctor-report-title"]');
    await drDialog.waitFor({ state: 'visible', timeout: 5000 });
    await page.setViewportSize({ width: 760, height: 1380 });
    await page.waitForTimeout(350);
    await drDialog.screenshot({ path: path.join(OUT_DIR, 'doctor_report.png') });
    await page.locator('button[aria-label="Close Doctor Report Modal"]').click();
    await page.waitForTimeout(200);

    // 6. Made for India — Assistant (/assistant)
    console.log('Navigating to Assistant for Phenacetin...');
    await page.setViewportSize({ width: 760, height: 1200 });
    await page.goto(`${APP_URL}/assistant`, { waitUntil: 'networkidle' });
    await waitForFonts(page);
    await page.waitForTimeout(300);

    const aInput1 = page.locator('form input').first();
    await aInput1.fill('Phenacetin');
    await aInput1.press('Enter');
    await page.waitForSelector('text=/BANNED IN INDIA/i', { timeout: 15000 });
    await page.waitForTimeout(450);

    const phenArticle = page.locator('article[aria-label*="India regulatory notice"]').first();
    await phenArticle.scrollIntoViewIfNeeded();
    await page.waitForTimeout(200);
    await phenArticle.screenshot({ path: path.join(OUT_DIR, 'assistant_phenacetin.png') });
    await page.screenshot({ path: path.join(OUT_DIR, 'assistant_phenacetin_page.png') });

    // Fresh /assistant capture for Ascoril LS Syrup
    console.log('Navigating to Assistant for Ascoril LS Syrup...');
    await page.goto(`${APP_URL}/assistant`, { waitUntil: 'networkidle' });
    await waitForFonts(page);
    await page.waitForTimeout(300);

    const aInput2 = page.locator('form input').first();
    await aInput2.fill('Ascoril LS Syrup');
    await aInput2.press('Enter');
    await page.waitForSelector('text=/INDIAN MEDICINES CATALOGUE/i', { timeout: 15000 });
    await page.waitForTimeout(450);

    const ascArticle = page.locator('article[aria-label*="Catalogue reference"]').first();
    await ascArticle.scrollIntoViewIfNeeded();
    await page.waitForTimeout(200);
    await ascArticle.screenshot({ path: path.join(OUT_DIR, 'assistant_ascoril.png') });
    await page.screenshot({ path: path.join(OUT_DIR, 'assistant_ascoril_page.png') });

    fs.writeFileSync(path.join(OUT_DIR, 'data.json'), JSON.stringify(capturedData, null, 2));
    console.log('Capture completed successfully! Files written to:', OUT_DIR);
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
