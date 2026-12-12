import { expect, test } from '@playwright/test';

test.afterEach(async ({ request }) => {
  // Remove generated media and project manifests from the isolated E2E storage.
  const response = await request.get('http://127.0.0.1:8000/api/projects');
  if (!response.ok()) return;
  const projects = await response.json();
  await Promise.all(projects.map((project: { id: string }) =>
    request.delete(`http://127.0.0.1:8000/api/projects/${project.id}`),
  ));
});

const fixturePng = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAUUlEQVR42u3PMQ0AMAgAMJga5CAH+VPBQdI6aE5XXPbiOAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAYF9H34HAXBCzAX1AAAAAElFTkSuQmCC',
  'base64',
);

test('photo media import -> local reference analysis -> VIRALIZE render -> source preservation', async ({ request }) => {
  const created = await request.post('http://127.0.0.1:8000/api/projects', {
    data: { title: 'Playwright photo pipeline' },
  });
  expect(created.status()).toBe(201);
  const project = await created.json();

  const sourceUpload = await request.post(`http://127.0.0.1:8000/api/projects/${project.id}/assets`, {
    multipart: {
      file: { name: 'source.png', mimeType: 'image/png', buffer: fixturePng },
      media_kind: 'photo',
      category: 'media',
    },
  });
  expect(sourceUpload.status()).toBe(201);
  const sourceAsset = (await sourceUpload.json()).assets.find((asset: { category: string }) => asset.category === 'media');

  const referenceUpload = await request.post(`http://127.0.0.1:8000/api/projects/${project.id}/assets`, {
    multipart: {
      file: { name: 'reference.png', mimeType: 'image/png', buffer: fixturePng },
      media_kind: 'photo',
      category: 'reference',
    },
  });
  expect(referenceUpload.status()).toBe(201);
  const referenceAsset = (await referenceUpload.json()).assets.find((asset: { category: string }) => asset.category === 'reference');

  const analysis = await request.post(
    `http://127.0.0.1:8000/api/projects/${project.id}/references/${referenceAsset.id}/analyze`,
    { data: { remote_ai_consent: false } },
  );
  if (analysis.status() !== 200) throw new Error(`Reference analysis failed (${analysis.status()}): ${await analysis.text()}`);
  expect(await analysis.json()).toMatchObject({ status: 'ready', media_kind: 'photo' });

  const viralize = await request.post(`http://127.0.0.1:8000/api/projects/${project.id}/viralize/photo`, {
    data: {
      source_asset_id: sourceAsset.id,
      reference_asset_id: referenceAsset.id,
      remote_ai_consent: false,
    },
  });
  expect(viralize.status()).toBe(200);
  const result = await viralize.json();
  expect(result).toMatchObject({ status: 'ready', plan: { provider: 'local-planner' } });
  expect(result.quality_checks.output_decodes).toBe(true);
  expect(result.quality_checks.source_original_preserved).toBe(true);

  const output = await request.get(`http://127.0.0.1:8000/api/projects/${project.id}/renders/${result.run_id}`);
  expect(output.ok()).toBeTruthy();
  expect((await output.body()).byteLength).toBeGreaterThan(100);

  const original = await request.get(`http://127.0.0.1:8000/api/projects/${project.id}/assets/${sourceAsset.id}`);
  expect(original.ok()).toBeTruthy();
  expect(await original.body()).toEqual(fixturePng);

  const persisted = await request.get(`http://127.0.0.1:8000/api/projects/${project.id}`);
  expect((await persisted.json()).edit_state.mode).toBe('viralize');
});
