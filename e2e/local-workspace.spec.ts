import { expect, test } from '@playwright/test';

test('workspace is connected to FastAPI and local project CRUD persists end to end', async ({ page, request }) => {
  const health = await request.get('http://127.0.0.1:8000/api/health');
  expect(health.ok()).toBeTruthy();
  expect(await health.json()).toMatchObject({ status: 'ok', service: 'villian-local-api' });

  await page.goto('/');
  await expect(page.getByText('Local storage enabled')).toBeVisible();
  await expect(page.getByRole('heading', { name: /Make the style/i })).toBeVisible();
  const startupAlert = page.getByRole('alert');
  if (await startupAlert.count()) {
    throw new Error(`Studio API startup alert: ${await startupAlert.first().innerText()}`);
  }

  const created = await request.post('http://127.0.0.1:8000/api/projects', {
    data: { title: 'Playwright integration project' },
  });
  expect(created.status()).toBe(201);
  const project = await created.json();

  await page.getByRole('button', { name: /^Projects/i }).click();
  await expect(page.getByRole('button', { name: /Playwright integration project/i })).toBeVisible();

  const reopened = await request.get(`http://127.0.0.1:8000/api/projects/${project.id}`);
  expect(reopened.ok()).toBeTruthy();
  expect(await reopened.json()).toMatchObject({ id: project.id, title: 'Playwright integration project' });

  const deleted = await request.delete(`http://127.0.0.1:8000/api/projects/${project.id}`);
  expect(deleted.status()).toBe(204);
});
