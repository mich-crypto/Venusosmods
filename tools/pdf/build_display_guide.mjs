// Builds docs/android-dashboard/Van-Display-Setup-Guide.pdf from docs/android-dashboard/display-guide.html (with the QR code next to it).
//   node tools/pdf/build_display_guide.mjs
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const DOCS = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'docs');

const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto(pathToFileURL(join(DOCS, 'android-dashboard', 'display-guide.html')).href);
await page.pdf({ path: join(DOCS, 'android-dashboard', 'Van-Display-Setup-Guide.pdf'), format: 'A4', printBackground: true, preferCSSPageSize: true });
await browser.close();
console.log('docs/android-dashboard/Van-Display-Setup-Guide.pdf');
