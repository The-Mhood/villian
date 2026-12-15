import { expect, test } from '@playwright/test';

test.afterEach(async ({ request }) => {
  const response = await request.get('http://127.0.0.1:8010/api/projects');
  if (!response.ok()) return;
  const projects = await response.json();
  await Promise.all(projects.map((project: { id: string }) =>
    request.delete(`http://127.0.0.1:8010/api/projects/${project.id}`),
  ));
});

test('landing page enters workspace and UI-created project persists through API', async ({ page, request }) => {
  const health = await request.get('http://127.0.0.1:8010/api/health');
  expect(health.ok()).toBeTruthy();
  expect(await health.json()).toMatchObject({ status: 'ok', service: 'villian-local-api' });

  await page.goto('/');
  const enterStudio = page.locator('button.landing-enter');
  await expect(enterStudio).toBeVisible({ timeout: 10_000 });
  // Next.js can render the landing shell before its client handlers hydrate.
  // Give hydration a moment, then verify the actual landing-to-studio transition.
  await page.waitForTimeout(750);
  await enterStudio.click();
  await expect(page.locator('main.studio-shell')).toBeVisible({ timeout: 10_000 });

  // Wait for the workspace transition and target its stable CSS affordance.
  const newProjectButton = page.locator('button.new-project');
  await expect(newProjectButton).toBeVisible({ timeout: 10_000 });

  const beforeResponse = await request.get('http://127.0.0.1:8010/api/projects');
  expect(beforeResponse.ok()).toBeTruthy();
  const beforeProjects = await beforeResponse.json();
  const beforeIds = new Set(beforeProjects.map((item: { id: string }) => item.id));

  // The click handler performs an async API create. Await that network response
  // rather than racing the immediate list request against React's handler.
  const createResponsePromise = page.waitForResponse((response) =>
    response.url() === 'http://127.0.0.1:8010/api/projects' &&
    response.request().method() === 'POST',
  );
  await page.getByRole('button', { name: /New project/i }).click();
  const createResponse = await createResponsePromise;
  expect(createResponse.ok()).toBeTruthy();
  const createdFromResponse = await createResponse.json();
  expect(createdFromResponse).toMatchObject({ title: 'Untitled project' });

  const projectsResponse = await request.get('http://127.0.0.1:8010/api/projects');
  expect(projectsResponse.ok()).toBeTruthy();
  const projects = await projectsResponse.json();
  const createdProject = projects.find((item: { id: string; title: string }) => item.id === createdFromResponse.id && item.title === 'Untitled project' && !beforeIds.has(item.id));
  expect(createdProject).toBeTruthy();
  const reopened = await request.get(`http://127.0.0.1:8010/api/projects/${createdProject.id}`);
  expect(reopened.ok()).toBeTruthy();
  expect(await reopened.json()).toMatchObject({ id: createdProject.id, title: 'Untitled project' });
  const deleted = await request.delete(`http://127.0.0.1:8010/api/projects/${createdProject.id}`);
  expect(deleted.status()).toBe(204);
});
