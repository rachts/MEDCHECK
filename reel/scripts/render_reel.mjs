import { chromium } from 'playwright-core';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const CHROME_PATH = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const FFMPEG_PATH = '/Users/macbookair/Library/Application Support/OmniVoice/media_tools/ffbin-df95abcb0ce6/darwin_arm64/ffmpeg';
const REEL_ROOT = path.resolve(import.meta.dirname, '..');
const AUDIO_PATH = path.join(REEL_ROOT, 'audio', 'track.wav');
const OUT_MP4 = path.join(REEL_ROOT, 'medcheck-reel.mp4');
const OUT_POSTER = path.join(REEL_ROOT, 'poster.png');
const PREVIEW_DIR = path.join(REEL_ROOT, 'preview');

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.json': 'application/json',
};

function startStaticServer(rootDir) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const cleanUrl = (req.url || '/').split('?')[0];
      const relPath = cleanUrl === '/' ? '/scene/index.html' : cleanUrl;
      const fullPath = path.join(rootDir, relPath);
      if (!fullPath.startsWith(rootDir) || !fs.existsSync(fullPath)) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      const ext = path.extname(fullPath).toLowerCase();
      res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
      fs.createReadStream(fullPath).pipe(res);
    });
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, port: addr.port });
    });
  });
}

async function run() {
  const isPreview = process.argv.includes('--preview');
  const { server, port } = await startStaticServer(REEL_ROOT);
  const url = `http://127.0.0.1:${port}/scene/index.html`;

  const browser = await chromium.launch({
    executablePath: CHROME_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });

  try {
    const ctx = await browser.newContext({
      viewport: { width: 1080, height: 1920 },
      deviceScaleFactor: 1,
    });
    const page = await ctx.newPage();
    await page.goto(url, { waitUntil: 'networkidle' });

    // Wait for Google Fonts & all captured images to decode completely
    await page.evaluate(async () => {
      if (document.fonts && document.fonts.ready) {
        await document.fonts.ready;
      }
      const imgs = Array.from(document.querySelectorAll('img'));
      await Promise.all(
        imgs.map((img) => {
          if (img.complete && img.naturalWidth > 0) return Promise.resolve();
          return new Promise((res) => {
            img.addEventListener('load', res, { once: true });
            img.addEventListener('error', res, { once: true });
          });
        })
      );
    });

    const meta = await page.evaluate(() => window.__REEL_META);
    console.log('Reel meta:', meta);

    const cdp = await ctx.newCDPSession(page);

    if (isPreview) {
      fs.mkdirSync(PREVIEW_DIR, { recursive: true });
      const sampleTimes = [
        3.2, 6.6, 12.1, 16.5, 22.0, 28.0, 35.2, 42.2, 48.2, 53.0, 56.4, 59.5,
      ];
      for (const sec of sampleTimes) {
        const frameIdx = Math.round(sec * meta.fps);
        await page.evaluate((f) => window.__renderFrame(f), frameIdx);
        const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
        const outFile = path.join(PREVIEW_DIR, `frame_${sec.toFixed(1)}s.png`);
        fs.writeFileSync(outFile, Buffer.from(data, 'base64'));
        console.log(`Preview saved: ${outFile}`);
      }
      return;
    }

    // Full render piping lossless PNG frames to ffmpeg
    const ffArgs = [
      '-y',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-framerate', String(meta.fps),
      '-i', '-',
      '-i', AUDIO_PATH,
      '-c:v', 'libx264',
      '-pix_fmt', 'yuv420p',
      '-profile:v', 'high',
      '-level', '4.2',
      '-crf', '16',
      '-preset', 'medium',
      '-c:a', 'aac',
      '-b:a', '192k',
      '-shortest',
      '-movflags', '+faststart',
      OUT_MP4,
    ];

    console.log(`Rendering ${meta.totalFrames} frames -> ${OUT_MP4}`);
    const ff = spawn(FFMPEG_PATH, ffArgs, { stdio: ['pipe', 'inherit', 'pipe'] });
    let ffErr = '';
    ff.stderr.on('data', (chunk) => {
      ffErr += chunk.toString();
    });

    const posterFrame = Math.round(28.0 * meta.fps); // Hero CRITICAL pair + Network Web frame
    const startTs = Date.now();

    for (let f = 0; f < meta.totalFrames; f++) {
      await page.evaluate((idx) => window.__renderFrame(idx), f);
      const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
      const buf = Buffer.from(data, 'base64');

      if (f === posterFrame) {
        fs.writeFileSync(OUT_POSTER, buf);
        console.log(`Poster saved: ${OUT_POSTER}`);
      }

      if (!ff.stdin.write(buf)) {
        await new Promise((res) => ff.stdin.once('drain', res));
      }

      if (f > 0 && f % 150 === 0) {
        const elapsed = ((Date.now() - startTs) / 1000).toFixed(1);
        const pct = ((f / meta.totalFrames) * 100).toFixed(1);
        console.log(`Progress: ${f}/${meta.totalFrames} (${pct}%) in ${elapsed}s`);
      }
    }

    ff.stdin.end();
    const exitCode = await new Promise((resolve) => ff.on('close', resolve));
    if (exitCode !== 0) {
      console.error('ffmpeg stderr:', ffErr);
      process.exit(exitCode);
    }

    const totalElapsed = ((Date.now() - startTs) / 1000).toFixed(1);
    console.log(`Render complete in ${totalElapsed}s -> ${OUT_MP4}`);
  } finally {
    await browser.close();
    server.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
