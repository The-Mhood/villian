export type VideoGenerationCapabilities = {
  provider_id: string;
  display_name: string;
  configured: boolean;
  supports_text_to_video: boolean;
  supports_image_to_video: boolean;
  supports_video_to_video: boolean;
  supports_reference_guidance: boolean;
  supports_character_consistency: boolean;
  supports_camera_controls: boolean;
  supports_audio_generation: boolean;
  supports_async_jobs: boolean;
  notes: string[];
};

export type ImageGenerationRequest = {
  prompt: string;
  aspect_ratio: '9:16' | '16:9' | '1:1' | '4:3' | '3:4' | '21:9';
  resolution: '1k' | '2k';
  quality: 'low' | 'medium' | 'auto';
  remote_ai_consent: boolean;
};
export type ImageGenerationResult = {
  status: 'ready';
  provider_id: string;
  model: string;
  output_asset_id: string;
  message: string;
};

export type VideoGenerationJob = {
  project_id: string;
  provider_id: string;
  status: 'not_configured' | 'queued' | 'running' | 'succeeded' | 'failed';
  job_id: string | null;
  output_asset_id: string | null;
  message: string;
  is_placeholder: boolean;
  prompt?: string;
  duration_seconds?: number | null;
  shot_index?: number | null;
  created_at?: number | null;
};
export type VideoGenerationRequest = {
  prompt: string;
  duration_seconds: number;
  aspect_ratio: '9:16' | '16:9' | '1:1' | '4:3' | '3:4' | '21:9';
  resolution: '480p' | '720p' | '1080p';
  generate_audio: boolean;
  remote_ai_consent: boolean;
  shot_index?: number;
  reference_image_ids?: string[];
};

export type ReferenceRequirement = {
  key: string;
  tier: 'recommended' | 'helpful' | 'essential';
  title: string;
  expectation: string;
  rationale: string;
  source_status: string;
  villian_can: string[];
  user_may_need: string[];
  confidence: string;
  source_observation?: string | null;
};
export type SourceReferenceCompatibility = {
  compatibility: 'compatible' | 'adapt' | 'fundamental_mismatch' | 'uncertain';
  confidence: string;
  creative_objective_match: boolean | null;
  scene_setting_is_essential: boolean;
  scene_setting_match: boolean | null;
  content_beat_coverage: number | null;
  essential_action_match: boolean | null;
  missing_essential_elements: string[];
  adaptation_recommendations: string[];
  soft_stop_reason: string | null;
  summary: string;
};
export type VideoCompatibilityPreflight = {
  decision: string;
  confidence: string;
  assist_first: boolean;
  limitations: { key: string; severity: string; title: string; detail: string; remedy: string }[];
  adaptation_actions: string[];
  unknown_dimensions: { key: string; status: string; detail: string }[];
  semantic_review?: SourceReferenceCompatibility | null;
  notice: string;
};
export type ReferenceRequirements = {
  status: 'guidance';
  title: string;
  decision: 'not_evaluated';
  assist_first: boolean;
  requirements: ReferenceRequirement[];
  preflight?: VideoCompatibilityPreflight | null;
  notice: string;
};

export type LocalAsset = {
  id: string;
  original_name: string;
  media_kind: 'video' | 'photo';
  category: 'media' | 'reference';
  storage_path: string;
  size_bytes: number;
};
export type PhotoViralizeResult = {
  status: 'ready' | 'failed';
  run_id: string;
  source_asset_id: string;
  reference_asset_id: string;
  snapshot_id: string;
  output_url: string;
  plan: { summary: string; operations: { operation: string; rationale: string; confidence?: string; stops?: number | null; factor?: number | null; left?: number | null; top?: number | null; right?: number | null; bottom?: number | null; degrees?: number | null; width?: number | null; height?: number | null }[]; provider: string; limitations: string[] };
  edit_state: Record<string, unknown>;
  quality_review?: { passed: boolean; identity_preserved: boolean | null; realism_score: number; plan_adherence_score: number; artifact_flags: string[]; summary: string; revision_instructions?: string | null } | null;
  quality_checks: Record<string, boolean | number | string>;
  message: string;
};
export type PlannedReferenceShotCoverage = {
  reference_shot_index: number;
  reference_time_seconds: number;
  coverage: 'source_match_possible' | 'adaptation_needed' | 'generation_needed' | 'uncertain';
  suggested_source_time_seconds?: number | null;
  generation_prompt?: string | null;
  rationale: string;
};
export type VideoViralizeResult = {
  status: 'ready' | 'failed';
  run_id: string;
  source_asset_id: string;
  reference_asset_id: string;
  snapshot_id: string;
  output_url: string;
  plan: { summary: string; operations: { operation: string; rationale: string; confidence?: string; start_seconds?: number | null; end_seconds?: number | null; left?: number | null; top?: number | null; right?: number | null; bottom?: number | null; width?: number | null; height?: number | null; stops?: number | null; factor?: number | null; fps?: number | null; volume_factor?: number | null; fade_in_seconds?: number | null; fade_out_seconds?: number | null }[]; shot_coverage: PlannedReferenceShotCoverage[]; provider: string; limitations: string[] };
  edit_state: Record<string, unknown>;
  quality_review?: { passed: boolean; visual_consistency_score: number; plan_adherence_score: number; motion_consistency: boolean | null; audio_stream_retained: boolean | null; artifact_flags: string[]; summary: string; revision_instructions?: string | null } | null;
  quality_checks: Record<string, boolean | number | string>;
  message: string;
};
export type AssetProfile = { asset_id: string; media_kind: 'photo' | 'video'; profile: Record<string, unknown> };
export type ManualEditResult = { status: 'ready' | 'failed'; run_id: string; snapshot_id: string; output_url: string; edit_state: Record<string, unknown>; quality_checks: Record<string, boolean | number | string>; message: string };
export type ManualEditOperation = Record<string, string | number>;
export type TimelineClip = { clip_id: string; asset_id: string; start_seconds: number; end_seconds: number; audio_volume_factor?: number; audio_fade_in_seconds?: number; audio_fade_out_seconds?: number; video_fade_out_seconds?: number; transition_out?: 'cut' | 'crossfade'; transition_duration_seconds?: number };
export type TimelineRenderJob = {
  job_id: string;
  status: 'queued' | 'running' | 'cancelling' | 'completed' | 'failed' | 'cancelled';
  progress: number;
  stage: string;
  message: string;
  result: ManualEditResult | null;
  error: string | null;
};

export type AgentChatResult = {
  status: 'ready' | 'failed';
  run_id: string;
  snapshot_id: string;
  output_url: string;
  edit_state: Record<string, unknown>;
  plan: { summary: string; operations: Record<string, unknown>[]; provider: string; limitations: string[] };
  quality_review?: Record<string, unknown> | null;
  quality_checks: Record<string, boolean | number | string>;
  agent_reply: string;
  message: string;
};

export type LocalProject = {
  id: string;
  title: string;
  schema_version: number;
  created_at: string;
  updated_at: string;
  assets: LocalAsset[];
  edit_state: Record<string, unknown>;
  references: Record<string, unknown>[];
};
const API_BASE = process.env.NEXT_PUBLIC_VILLIAN_API ?? 'http://127.0.0.1:8000';
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(detail?.detail ?? `Local API request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
export const localProjects = {
  capabilities: () => request<{ remote_vision_configured: boolean; remote_vision_requires_consent: boolean; remote_ai_provider: 'openai' | 'xai'; image_edit_provider: 'openai' | 'xai'; xai_image_generation_configured: boolean }>('/api/capabilities'),
  videoGenerationCapabilities: () => request<VideoGenerationCapabilities>('/api/video-generation/capabilities'),
  submitVideoGeneration: (projectId: string, payload: VideoGenerationRequest) => request<VideoGenerationJob>(`/api/projects/${encodeURIComponent(projectId)}/video-generation/jobs`, { method: 'POST', body: JSON.stringify(payload) }),
  listVideoGenerationJobs: (projectId: string) => request<VideoGenerationJob[]>(`/api/projects/${encodeURIComponent(projectId)}/video-generation/jobs`),
  pollVideoGeneration: (projectId: string, jobId: string) => request<VideoGenerationJob>(`/api/projects/${encodeURIComponent(projectId)}/video-generation/jobs/${encodeURIComponent(jobId)}`),
  generateImage: (projectId: string, payload: ImageGenerationRequest) => request<ImageGenerationResult>(`/api/projects/${encodeURIComponent(projectId)}/image-generation`, { method: 'POST', body: JSON.stringify(payload) }),
  list: () => request<LocalProject[]>('/api/projects'),
  create: (title: string) => request<LocalProject>('/api/projects', { method: 'POST', body: JSON.stringify({ title }) }),
  get: (id: string) => request<LocalProject>(`/api/projects/${encodeURIComponent(id)}`),
  update: (id: string, patch: Partial<Pick<LocalProject, 'title' | 'assets' | 'edit_state' | 'references'>>) => request<LocalProject>(`/api/projects/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(patch) }),
  delete: (id: string) => request<void>(`/api/projects/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  importAsset: async (id: string, file: File, mediaKind: 'video' | 'photo', category: 'media' | 'reference' = 'media') => {
    const form = new FormData();
    form.append('file', file);
    form.append('media_kind', mediaKind);
    form.append('category', category);
    const response = await fetch(`${API_BASE}/api/projects/${encodeURIComponent(id)}/assets`, { method: 'POST', body: form });
    if (!response.ok) {
      const detail = await response.json().catch(() => null) as { detail?: string } | null;
      throw new Error(detail?.detail ?? `Media import failed (${response.status})`);
    }
    return response.json() as Promise<LocalProject>;
  },
  analyzeReference: (projectId: string, assetId: string, remoteAiConsent = false) => request<{ status: string; media_kind: 'video' | 'photo'; blueprint: Record<string, unknown> | null; message: string; provider?: string }>(`/api/projects/${encodeURIComponent(projectId)}/references/${encodeURIComponent(assetId)}/analyze`, { method: 'POST', body: JSON.stringify({ remote_ai_consent: remoteAiConsent }) }),
  referenceRequirements: (projectId: string, referenceAssetId: string, sourceAssetId?: string, remoteAiConsent = false) => request<ReferenceRequirements>(`/api/projects/${encodeURIComponent(projectId)}/references/${encodeURIComponent(referenceAssetId)}/requirements?${new URLSearchParams({ ...(sourceAssetId ? { source_asset_id: sourceAssetId } : {}), remote_ai_consent: String(remoteAiConsent) }).toString()}`),
  viralizePhoto: (projectId: string, sourceAssetId: string, referenceAssetId: string, remoteAiConsent = false) => request<PhotoViralizeResult>(`/api/projects/${encodeURIComponent(projectId)}/viralize/photo`, { method: 'POST', body: JSON.stringify({ source_asset_id: sourceAssetId, reference_asset_id: referenceAssetId, remote_ai_consent: remoteAiConsent }) }),
  viralizeVideo: (projectId: string, sourceAssetId: string, referenceAssetId: string, remoteAiConsent = false) => request<VideoViralizeResult>(`/api/projects/${encodeURIComponent(projectId)}/viralize/video`, { method: 'POST', body: JSON.stringify({ source_asset_id: sourceAssetId, reference_asset_id: referenceAssetId, remote_ai_consent: remoteAiConsent }) }),
  renderUrl: (projectId: string, renderId: string) => `${API_BASE}/api/projects/${encodeURIComponent(projectId)}/renders/${encodeURIComponent(renderId)}`,
  restoreSnapshot: (projectId: string, snapshotId: string) => request<LocalProject>(`/api/projects/${encodeURIComponent(projectId)}/snapshots/${encodeURIComponent(snapshotId)}/restore`, { method: 'POST' }),
  assetProfile: (projectId: string, assetId: string) => request<AssetProfile>(`/api/projects/${encodeURIComponent(projectId)}/assets/${encodeURIComponent(assetId)}/profile`),
  applyManualPhoto: (projectId: string, sourceAssetId: string, operations: ManualEditOperation[]) => request<ManualEditResult>(`/api/projects/${encodeURIComponent(projectId)}/manual/photo`, { method: 'POST', body: JSON.stringify({ source_asset_id: sourceAssetId, operations }) }),
  applyManualVideo: (projectId: string, sourceAssetId: string, operations: ManualEditOperation[]) => request<ManualEditResult>(`/api/projects/${encodeURIComponent(projectId)}/manual/video`, { method: 'POST', body: JSON.stringify({ source_asset_id: sourceAssetId, operations }) }),
  renderTimeline: (projectId: string, clips: TimelineClip[]) => request<TimelineRenderJob>(`/api/projects/${encodeURIComponent(projectId)}/timeline/render`, { method: 'POST', body: JSON.stringify({ clips }) }),
  timelineRenderJob: (projectId: string, jobId: string) => request<TimelineRenderJob>(`/api/projects/${encodeURIComponent(projectId)}/timeline/jobs/${encodeURIComponent(jobId)}`),
  cancelTimelineRender: (projectId: string, jobId: string) => request<TimelineRenderJob>(`/api/projects/${encodeURIComponent(projectId)}/timeline/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' }),
  agentChatPhoto: (projectId: string, sourceAssetId: string, message: string, remoteAiConsent: boolean) => request<AgentChatResult>(`/api/projects/${encodeURIComponent(projectId)}/agent-chat/photo`, { method: 'POST', body: JSON.stringify({ source_asset_id: sourceAssetId, message, remote_ai_consent: remoteAiConsent }) }),
  agentChatVideo: (projectId: string, sourceAssetId: string, message: string, remoteAiConsent: boolean) => request<AgentChatResult>(`/api/projects/${encodeURIComponent(projectId)}/agent-chat/video`, { method: 'POST', body: JSON.stringify({ source_asset_id: sourceAssetId, message, remote_ai_consent: remoteAiConsent }) }),
  assetUrl: (projectId: string, assetId: string) => `${API_BASE}/api/projects/${encodeURIComponent(projectId)}/assets/${encodeURIComponent(assetId)}`,
};
