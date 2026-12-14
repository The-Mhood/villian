import { expect, test } from '@playwright/test';

test.afterEach(async ({ request }) => {
  const response = await request.get('http://127.0.0.1:8000/api/projects');
  if (!response.ok()) return;
  const projects = await response.json();
  await Promise.all(projects.map((project: { id: string }) =>
    request.delete(`http://127.0.0.1:8000/api/projects/${project.id}`),
  ));
});

test('landing page enters workspace and UI-created project persists through API', async ({ page, request }) => {
  const health = await request.get('http://127.0.0.1:8000/api/health');
  expect(health.ok()).toBeTruthy();
  expect(await health.json()).toMatchObject({ status: 'ok', service: 'villian-local-api' });

  await page.goto('/');
  const enterStudio = page.getByRole('button', { name: /enter (the )?studio/i });
  if (await enterStudio.isVisible().catch(() => false)) await enterStudio.first().click();

  // Verify the actual workspace affordances instead of a stale status-label string.
  // The workspace is identified by its project-creation control; the heading can vary with layout.
  const newProjectButton = page.getByRole('button', { name: /New project/i });
  await expect(newProjectButton).toBeVisible();

  const beforeResponse = await request.get('http://127.0.0.1:8000/api/projects');
  expect(beforeResponse.ok()).toBeTruthy();
  const beforeProjects = await beforeResponse.json();
  const beforeIds = new Set(beforeProjects.map((item: { id: string }) => item.id));

  await page.getByRole('button', { name: /New project/i }).click();
  const projectsResponse = await request.get('http://127.0.0.1:8000/api/projects');
  expect(projectsResponse.ok()).toBeTruthy();
  const projects = await projectsResponse.json();
  const createdProject = projects.find((item: { id: string; title: string }) => item.title === 'Untitled project' && !beforeIds.has(item.id));
  expect(createdProject).toBeTruthy();
  const reopened = await request.get(`http://127.0.0.1:8000/api/projects/${createdProject.id}`);
  expect(reopened.ok()).toBeTruthy();
  expect(await reopened.json()).toMatchObject({ id: createdProject.id, title: 'Untitled project' });
  const deleted = await request.delete(`http://127.0.0.1:8000/api/projects/${createdProject.id}`);
  expect(deleted.status()).toBe(204);
});
