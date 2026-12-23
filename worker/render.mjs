import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const [, , htmlPath, outMp4, widthArg, heightArg, fpsArg, durationArg] = process.argv;

if (!htmlPath || !outMp4) {
  console.error('Usage: node render.mjs <scene.html> <out.mp4> [width] [height] [fps] [durationSec]');
  process.exit(1);
}

const width = Number(widthArg || 1080);
const height = Number(heightArg || 1920);
const fps = Number(fpsArg || 24);
const duration = Number(durationArg || 6);
const totalFrames = Math.max(1, Math.round(duration * fps));
const frameDir = path.join(path.dirname(outMp4), 'frames_' + path.basename(outMp4, '.mp4'));

fs.mkdirSync(frameDir, { recursive: true });

function runFfmpeg(args) {
  return new Promise((resolve, reject) => {
    const proc = spawn('ffmpeg', args, { stdio: ['ignore', 'pipe', 'pipe'] });
    let stderr = '';
    proc.stderr.on('data', (d) => { stderr += d.toString(); });
    proc.on('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg exited ${code}: ${stderr.slice(-400)}`));
    });
  });
}

async function main() {
  const launchArgs = [
    '--no-sandbox',
    '--disable-setuid-sandbox',
    '--disable-dev-shm-usage',
    '--use-gl=angle',
    '--use-angle=swiftshader-webgl',
    '--enable-webgl',
    '--enable-unsafe-swiftshader',
    '--ignore-gpu-blocklist',
  ];

  const browser = await chromium.launch({ headless: true, args: launchArgs });
  try {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
    const fileUrl = 'file://' + path.resolve(htmlPath);
    await page.goto(fileUrl, { waitUntil: 'load', timeout: 30000 });
    await page.waitForFunction(() => typeof window.renderAt === 'function', { timeout: 15000 });

    for (let i = 0; i < totalFrames; i++) {
      const t = i / fps;
      await page.evaluate((time) => window.renderAt(time), t);
      const framePath = path.join(frameDir, `frame_${String(i).padStart(5, '0')}.png`);
      await page.screenshot({ path: framePath, type: 'png' });
    }
  } finally {
    await browser.close();
  }

  const inputPattern = path.join(frameDir, 'frame_%05d.png');
  const common = [
    '-y',
    '-framerate', String(fps),
    '-i', inputPattern,
    '-pix_fmt', 'yuv420p',
    '-movflags', '+faststart',
  ];

  try {
    await runFfmpeg([...common, '-c:v', 'h264_nvenc', '-preset', 'p4', '-cq', '23', outMp4]);
    console.log(JSON.stringify({ encoder: 'h264_nvenc', frames: totalFrames, out: outMp4 }));
  } catch (err) {
    console.warn('NVENC failed, falling back to libx264:', err.message);
    await runFfmpeg([...common, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', outMp4]);
    console.log(JSON.stringify({ encoder: 'libx264', frames: totalFrames, out: outMp4 }));
  }

  fs.rmSync(frameDir, { recursive: true, force: true });
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
