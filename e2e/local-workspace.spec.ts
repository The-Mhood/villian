import { expect, test } from '@playwright/test';

test('local workspace boots against the FastAPI service and project lifecycle is connected', async ({ page, request }) => {
  const health = await request.get('http://127.0.0.1:8000/api/health');
  expect(health.ok()).toBeTruthy();
  expect(await health.json()).toMatchObject({ status: 'ok', service: 'villian-local-api' });

  await page.goto('/');
  await expect(page.getByText('A CREATIVE WORLD IN MOTION')).toBeVisible();
  await page.getByRole('button', { name: /ENTER STUDIO/i }).first().click();

  await expect(page.getByText('Local storage enabled')).toBeVisible();
  await expect(page.getByRole('heading', { name: /Make the style/i })).toBeVisible();
  await expect(page.getByRole('button', { name: /New project/i })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);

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
