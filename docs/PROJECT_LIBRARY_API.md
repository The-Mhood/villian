# Project library API milestone

This backend-only milestone adds compact project-library metadata and safe project duplication for the redesigned Villian project library.

## Project library overview

`GET /api/projects/overview`

Returns a compact list suitable for project-library cards without exposing internal storage paths:

- `id`, `title`, `created_at`, `updated_at`
- `asset_count`: source media assets (not references)
- `photo_count` and `video_count`: source media counts
- `reference_count`: saved reference assets
- `stored_bytes`: total bytes represented by all asset records, including references
- `render_count`: durable files currently present in the project's renders directory
- `latest_media_asset_id`: most recently imported source-media asset ID, if any

Example:

```bash
curl -s http://127.0.0.1:8000/api/projects/overview
```

## Duplication endpoint

`POST /api/projects/{project_id}/duplicate`

The request body is optional.

Default copy:

```bash
curl -i -X POST http://127.0.0.1:8000/api/projects/PROJECT_ID/duplicate
```

Custom title:

```bash
curl -i -X POST http://127.0.0.1:8000/api/projects/PROJECT_ID/duplicate \
  -H 'Content-Type: application/json' \
  -d '{"title":"Campaign alternate"}'
```

A successful response returns HTTP 201 and a normal `LocalProject` response with a fresh project ID.

## Copy semantics

The duplicate receives independent copies of the project's durable files and keeps the existing asset IDs and relative storage paths so its edit state and asset relationships continue to work.

The operation preserves:
- Project title (prefixed with `Copy of`, unless a custom title is supplied).
- Asset records and original media bytes.
- Reference records and saved blueprints.
- Current edit state and render outputs.
- Recovery snapshots, with each snapshot's `project_id` rewritten to the new project ID.

The operation intentionally does not copy:
- The `cache/` directory.
- `generation_jobs.json`, because provider jobs belong to the original project and must not be polled or downloaded a second time.

The copied project directory is staged under the local projects root and only renamed into its final ID after the copy and snapshot ownership updates succeed. Symbolic links are rejected rather than followed.

## Error behaviour

| Status | Meaning |
|---|---|
| 201 | Project duplicated |
| 400 | Invalid project ID, empty custom title, or unsafe project contents |
| 404 | Original project does not exist |
| 422 | Request body fails schema validation |
| 500 | Local filesystem copy failed |

## Local verification

From the repository root:

```bash
cd backend
source .venv/bin/activate
pytest -q tests/test_api.py
pytest -q
```

The tests also verify that the overview reports source photo/video counts, reference counts, stored bytes, render count and a latest source-media identifier without exposing filesystem paths.

The duplication endpoint's detailed verification follows.

From the repository root:

The API tests verify media-file independence, preserved references and edit state, snapshot restoration under the new project ID, omitted transient cache/provider jobs, custom naming, and invalid/missing project handling.

No frontend method has been added in this branch because the UI redesign is being implemented separately. The frontend can call this endpoint through the existing API client once the design branch is ready to integrate it.
