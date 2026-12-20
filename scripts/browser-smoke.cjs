const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const origin = process.env.FRONTEND_ORIGIN || 'http://localhost:3000';
const demoOnly = process.env.DEMO_ONLY === '1';
const dateOffset = days => new Date(Date.now() + days * 86400000).toISOString().slice(0, 10);
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_EXECUTABLE });
  try {
    const page = await browser.newPage({ acceptDownloads: true });
    const errors = [];
    const failures = [];
    page.on('response', response => {
      if (response.status() >= 500 && response.headers()['x-smoke-injected'] !== 'true') failures.push(`${response.status()} ${response.url()}`);
    });
    page.on('pageerror', error => errors.push(error.message));
    let readinessProbes = 0;
    let registrationPosts = 0;
    if (!demoOnly) {
      await page.route('**/ready', async route => {
        readinessProbes++;
        if (readinessProbes === 1) return route.fulfill({ status: 502, headers: { 'access-control-allow-origin': origin, 'x-smoke-injected': 'true' }, body: '' });
        if (readinessProbes === 2) return route.fulfill({ status: 503, headers: { 'access-control-allow-origin': origin, 'x-smoke-injected': 'true' }, json: { detail: { code: 'storage_starting' } } });
        return route.continue();
      });
      await page.route('**/api/v1/auth/register', route => {
        if (route.request().method() === 'POST') { registrationPosts++; assert.ok(readinessProbes >= 3); }
        return route.continue();
      });
    }
    await page.goto(`${origin}/signup`);
    await page.waitForLoadState('networkidle');
    await page.getByLabel('Your name').fill('Test Owner');
    await page.getByLabel('Business name').fill('Test Workspace');
    await page.getByLabel('Work email').fill(`owner-${Date.now()}@example.com`);
    await page.getByLabel('Password', { exact: true }).fill('test-only-password');
    await page.getByRole('button', { name: 'Create workspace' }).click();
    await page.waitForURL('**/dashboard');
    if (!demoOnly) { assert.equal(registrationPosts, 1); await page.unroute('**/ready'); await page.unroute('**/api/v1/auth/register'); }
    let caseURL;
    if (!demoOnly) {
      await page.getByRole('link', { name: 'Invoices', exact: true }).click();
      await page.getByRole('button', { name: 'New invoice' }).click();
      await page.getByLabel('Invoice number').fill('BROWSER-001');
      await page.getByLabel('Buyer name').fill('Browser Buyer');
      await page.getByLabel('Amount (INR)').fill('120000');
      await page.getByLabel('Issue date').fill(dateOffset(-90));
      await page.getByLabel('Due date').fill(dateOffset(-60));
      await page.getByRole('button', { name: 'Create invoice' }).click();
      await page.getByRole('link', { name: 'BROWSER-001' }).click();
      await page.waitForURL(url => /^\/cases\/[^/]+$/.test(url.pathname));
      caseURL = new URL(page.url()).pathname;
      await page.getByRole('button', { name: 'Run recovery' }).click();
      await page.getByText('Reminder recorded on the simulated channel.', { exact: false }).waitFor();
      await page.getByRole('button', { name: 'Run recovery' }).click();
      await page.getByText('An initial reminder is already on record.', { exact: false }).waitFor();
      await page.getByRole('tab', { name: /Communications/ }).click();
      await page.getByLabel('Simulate a buyer reply').fill('The goods arrived damaged, so we dispute this invoice.');
      await page.getByRole('button', { name: 'Process reply' }).click();
      await page.getByText('dispute opened plan adapted', { exact: false }).waitFor();
      await page.getByRole('button', { name: 'Send reminder' }).click();
      await page.getByText('dispute_hold', { exact: false }).waitFor();
      await page.getByRole('button', { name: 'Propose payment plan' }).click();
      await page.getByLabel('Installment 1 due date').fill(dateOffset(2));
      await page.getByLabel('Installment 1 amount (INR)').fill('42000');
      await page.getByLabel('Installment 2 due date').fill(dateOffset(32));
      await page.getByLabel('Installment 2 amount (INR)').fill('42000');
      await page.getByRole('button', { name: 'Request approval' }).click();
      await page.getByText('Payment plan submitted for owner approval.', { exact: true }).waitFor();
      await page.getByRole('list', { name: 'Proposed installments' }).waitFor();
      await page.getByRole('button', { name: 'Approve settlement' }).click();
      await page.getByText('Settlement agreed:', { exact: false }).waitFor();
      await page.getByRole('list', { name: 'Agreed installments' }).waitFor();
      await page.getByRole('link', { name: 'Reconciliation', exact: true }).click();
      for (const ref of ['SETTLE-1', 'SETTLE-2']) {
        const invoice = page.getByLabel('Invoice', { exact: true });
        const option = invoice.locator('option').filter({ hasText: 'BROWSER-001' });
        await option.waitFor({ state: 'attached' });
        await invoice.selectOption(await option.getAttribute('value'));
        await page.getByLabel('Amount (INR)').fill('42000');
        await page.getByLabel('Bank reference (UTR)').fill(ref);
        const paymentResponse = page.waitForResponse(response =>
          response.url().endsWith('/api/v1/payments') && response.request().method() === 'POST');
        await page.getByRole('button', { name: 'Reconcile payment' }).click();
        const payment = await paymentResponse;
        assert.equal(payment.status(), 201, await payment.text());
        const result = await payment.json();
        const remaining = ref === 'SETTLE-1' ? '78000.00' : '0.00';
        assert.equal(result.outstanding, remaining, `Outstanding after ${ref}`);
        await page.getByText(`Payment matched. Outstanding balance is now ${ref === 'SETTLE-1' ? '₹78,000.00' : '₹0.00'}`, { exact: false }).waitFor();
      }
      await page.goto(new URL(caseURL, origin).href);
      await page.getByText('Settlement payment remaining: ₹0.00', { exact: false }).waitFor();
      await page.getByText('₹36,000.00', { exact: true }).waitFor();
      const download = page.waitForEvent('download');
      await page.getByRole('button', { name: 'Evidence report' }).click();
      if (!(await download).suggestedFilename().endsWith('.pdf')) throw Error('Expected an evidence PDF');
      await page.getByRole('link', { name: 'Settings', exact: true }).click();
      await page.getByLabel('Run scheduled reviews for overdue invoices').check();
      await page.getByRole('button', { name: 'Save settings' }).click();
      await page.getByText('Policy and workspace settings saved.').waitFor();
      await page.reload();
      await page.getByLabel('Run scheduled reviews for overdue invoices').waitFor();
      if (!(await page.getByLabel('Run scheduled reviews for overdue invoices').isChecked())) throw Error('Expected saved scheduler setting');
    }
    await page.goto(`${origin}/demo`);
    assert.equal(await page.getByLabel('Execution mode').inputValue(), 'synthetic');
    let submissions = 0;
    page.on('request', request => {
      if (request.url().endsWith('/api/v1/demo/run') && request.method() === 'POST') submissions++;
    });
    let failuresToInject = 2;
    await page.route('**/api/v1/recovery/jobs/*', async route => {
      if (route.request().method() !== 'GET' || failuresToInject === 0) return route.continue();
      failuresToInject--;
      await route.fulfill({ status: 502, headers: {
        'access-control-allow-origin': origin,
        'x-smoke-injected': 'true',
      } });
    });
    const demoAccepted = page.waitForResponse(response =>
      response.url().endsWith('/api/v1/demo/run') && response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Run autonomous recovery' }).click();
    assert.equal((await demoAccepted).status(), 202);
    await page.getByText('HTTP 502 while checking job status.', { exact: false }).waitFor();
    await page.reload();
    await page.getByText('All checks passed against stored state').waitFor({ timeout: 180_000 });
    assert.equal(failuresToInject, 0);
    assert.equal(submissions, 1);
    await page.getByText('Synthetic mode skipped Crustdata and Olostep.').waitFor();
    const demoDownload = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Download evidence report' }).click();
    assert.match((await demoDownload).suggestedFilename(), /\.pdf$/);
    if (demoOnly) {
      assert.deepEqual(errors, []);
      assert.deepEqual(failures, []);
      console.log('Passed hosted synthetic signup, demo HTTP 202, 502 recovery, refresh, and PDF download.');
      return;
    }
    const routes = ['/', '/signup', '/login', '/dashboard', '/demo', '/receivables', '/documents',
      '/reconciliation', '/cases', '/evidence', '/activity', '/buyers', '/simulator',
      '/approvals', '/automations', '/reports', '/evaluations', '/settings', caseURL];
    const screenshotDir = process.env.SCREENSHOT_DIR;
    if (screenshotDir) fs.mkdirSync(screenshotDir, { recursive: true });
    const overflows = [];
    for (const route of routes) {
      await page.setViewportSize({ width: 1440, height: 900 });
      assert.equal((await page.goto(new URL(route, origin).href)).ok(), true, route);
      await page.waitForLoadState('networkidle');
      if (screenshotDir && ['/dashboard', '/activity', caseURL].includes(route)) {
        const name = route === caseURL ? 'case' : route.slice(1);
        await page.screenshot({ path: path.join(screenshotDir, `${name}.png`) });
      }
      await page.setViewportSize({ width: 390, height: 844 });
      await page.reload();
      await page.waitForLoadState('networkidle');
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      if (overflow > 1) overflows.push(`${route}: ${overflow}px`);
      if (route === '/dashboard') {
        await page.getByRole('button', { name: 'Open menu' }).click();
        await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Invoices' }).waitFor();
        await page.getByRole('button', { name: 'Close menu' }).click();
      }
    }
    assert.deepEqual(overflows, [], "Mobile route overflow");
    assert.deepEqual(errors, []);
    assert.deepEqual(failures, []);
    console.log(`Passed signup, queued case recovery and demo, dispute holds, installment approval, PDF download, scheduler settings, and ${routes.length} route checks.`);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
