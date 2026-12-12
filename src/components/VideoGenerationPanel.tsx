'use client';

import { useEffect, useState } from 'react';
import { Sparkles, Video, LoaderCircle } from 'lucide-react';
import {
  localProjects,
  type LocalProject,
  type LocalAsset,
  type VideoGenerationCapabilities,
  type VideoGenerationJob,
  type PlannedReferenceShotCoverage,
} from '@/lib/local-api';

type Props = {
  project: LocalProject;
  photoAssets: LocalAsset[];
  capabilities: VideoGenerationCapabilities;
  referenceBlueprint: BlueprintData | null;
  plannedMissingShots: PlannedReferenceShotCoverage[];
  onProjectUpdated: (project: LocalProject) => void;
};
type BlueprintData = Record<string, unknown>;

function buildBlueprintPrompt(blueprint: BlueprintData | null, plannedShot: PlannedReferenceShotCoverage | null = null): string {
  if (plannedShot?.generation_prompt?.trim()) return plannedShot.generation_prompt.trim().slice(0, 10000);
  if (!blueprint) return '';
  const details: string[] = [];
  const fields: [string, string][] = [
    ['creative_objective', 'Creative objective'],
    ['scene_setting', 'Scene setting'],
    ['framing', 'Framing'],
    ['lens_look', 'Lens look'],
    ['focus_style', 'Focus style'],
    ['depth_of_field', 'Depth of field'],
    ['lighting', 'Lighting'],
    ['color_grade', 'Color grade'],
    ['audio_profile', 'Audio profile'],
    ['transition_style', 'Transition style'],
  ];
  for (const [key, label] of fields) {
    const value = blueprint[key];
    if (typeof value === 'string' && value.trim()) details.push(`${label}: ${value.trim()}`);
  }
  for (const [key, label] of [['subject_actions', 'Subject actions'], ['camera_angles', 'Camera angles'], ['camera_movements', 'Camera movements'], ['content_beats', 'Content beats'], ['visual_realism_notes', 'Realism notes']] as const) {
    const value = blueprint[key];
    if (Array.isArray(value) && value.some((item) => typeof item === 'string' && item.trim())) {
      details.push(`${label}: ${value.filter((item): item is string => typeof item === 'string' && Boolean(item.trim())).join('; ')}`);
    }
  }
  const shots = blueprint.shot_sequence;
  if (Array.isArray(shots) && shots.length && shots[0] && typeof shots[0] === 'object') {
    const shot = shots[0] as Record<string, unknown>;
    for (const [key, label] of [['shot_scale', 'Shot scale'], ['camera_angle', 'Shot camera angle'], ['camera_movement', 'Shot camera movement'], ['subject_action', 'Shot action'], ['scene_setting', 'Shot setting'], ['lighting_character', 'Shot lighting'], ['composition_notes', 'Shot composition'], ['continuity_notes', 'Continuity']] as const) {
      const value = shot[key];
      if (typeof value === 'string' && value.trim()) details.push(`${label}: ${value.trim()}`);
    }
  }
  if (plannedShot) details.unshift(`Planned missing shot #${plannedShot.reference_shot_index} at reference time ${plannedShot.reference_time_seconds.toFixed(2)}s. Planner rationale: ${plannedShot.rationale}`);
  if (!details.length) return '';
  return ('Create an original, photorealistic video shot guided by this analyzed creative blueprint. Translate its visual grammar into new footage rather than copying exact source frames. Favor natural motion, believable camera behavior, and coherent continuity. When filling a planned gap, address the specific shot and rationale above.\n\n' + details.join('\n')).slice(0, 10000);
}

const wait = (milliseconds: number) => new Promise((resolve) => setTimeout(resolve, milliseconds));

export default function VideoGenerationPanel({ project, photoAssets, capabilities, referenceBlueprint, plannedMissingShots, onProjectUpdated }: Props) {
  const [prompt, setPrompt] = useState('');
  const [duration, setDuration] = useState(5);
  const [aspectRatio, setAspectRatio] = useState<'9:16' | '16:9' | '1:1' | '4:3' | '3:4' | '3:2' | '2:3'>('9:16');
  const [resolution, setResolution] = useState<'480p' | '720p' | '1080p'>('480p');
  const [generateAudio, setGenerateAudio] = useState(true);
  const [referenceImageId, setReferenceImageId] = useState('');
  const [remoteGenerationConsent, setRemoteGenerationConsent] = useState(false);
  const [job, setJob] = useState<VideoGenerationJob | null>(null);
  const [recentJobs, setRecentJobs] = useState<VideoGenerationJob[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [generatedAssetUrl, setGeneratedAssetUrl] = useState('');
  const [plannedShotCursor, setPlannedShotCursor] = useState(0);
  const [draftedPlannedShotIndex, setDraftedPlannedShotIndex] = useState<number | null>(null);
  const [batchProgress, setBatchProgress] = useState({ completed: 0, total: 0 });
  const nextPlannedShot = plannedMissingShots[plannedShotCursor] ?? plannedMissingShots[0] ?? null;
  const estimatedRate = resolution === '480p' ? 0.02 : resolution === '720p' ? 0.03 : 0.14;
  const estimatedCost = duration * estimatedRate;
  const remainingPlannedCount = Math.max(0, plannedMissingShots.length - plannedShotCursor);
  const estimatedBatchCost = estimatedCost * remainingPlannedCount + (referenceImageId ? 0.01 * remainingPlannedCount : 0);
  const canBatchPlannedShots = remainingPlannedCount > 0 && (Boolean(referenceBlueprint) || plannedMissingShots.slice(plannedShotCursor).every((shot) => Boolean(shot.generation_prompt)));

  useEffect(() => {
    let active = true;
    void localProjects.listVideoGenerationJobs(project.id).then((jobs) => {
      if (active) setRecentJobs(jobs);
    }).catch(() => undefined);
    return () => {
      active = false;
    };
  }, [project.id]);

  const refreshRecentJobs = async () => {
    const jobs = await localProjects.listVideoGenerationJobs(project.id);
    setRecentJobs(jobs);
  };

  const saveGeneratedAsset = async (assetId: string) => {
    const refreshed = await localProjects.get(project.id);
    onProjectUpdated(refreshed);
    setGeneratedAssetUrl(localProjects.assetUrl(project.id, assetId));
  };

  const submitAndWait = async (shotPrompt: string, shotIndex?: number): Promise<VideoGenerationJob> => {
    let current = await localProjects.submitVideoGeneration(project.id, {
      prompt: shotPrompt,
      duration_seconds: duration,
      aspect_ratio: aspectRatio,
      resolution,
      generate_audio: generateAudio,
      remote_ai_consent: true,
      shot_index: shotIndex,
      ...(referenceImageId ? { reference_image_ids: [referenceImageId] } : {}),
    });
    setJob(current);
    if (!current.job_id) throw new Error(current.message || 'The provider did not return a generation job ID.');
    const jobId = current.job_id;
    await refreshRecentJobs();

    for (let attempt = 0; attempt < 120; attempt += 1) {
      if (current.status === 'succeeded') return current;
      if (current.status === 'failed' || current.status === 'not_configured') throw new Error(current.message);
      await wait(5000);
      current = await localProjects.pollVideoGeneration(project.id, jobId);
      setJob(current);
      await refreshRecentJobs();
    }
    throw new Error('Generation is still processing. The job is saved locally; resume status checking from Recent generations.');
  };

  const generate = async () => {
    if (!capabilities.configured || !prompt.trim() || busy || !remoteGenerationConsent) return;
    setBusy(true);
    setRemoteGenerationConsent(false);
    setError('');
    setJob(null);
    setGeneratedAssetUrl('');
    try {
      const completed = await submitAndWait(prompt.trim(), draftedPlannedShotIndex ?? undefined);
      if (completed.status !== 'succeeded' || !completed.output_asset_id) throw new Error(completed.message || 'Generation completed without a saved output asset.');
      await saveGeneratedAsset(completed.output_asset_id);
      await refreshRecentJobs();
      if (draftedPlannedShotIndex !== null) {
        setPlannedShotCursor((cursor) => Math.min(cursor + 1, plannedMissingShots.length));
        setDraftedPlannedShotIndex(null);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Video generation failed.');
      await refreshRecentJobs().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  };

  const generateAllPlannedShots = async () => {
    const remaining = plannedMissingShots.slice(plannedShotCursor);
    if (!capabilities.configured || busy || !remoteGenerationConsent || !remaining.length) return;
    setBusy(true);
    setRemoteGenerationConsent(false);
    setError('');
    setGeneratedAssetUrl('');
    setBatchProgress({ completed: 0, total: remaining.length });
    try {
      for (let index = 0; index < remaining.length; index += 1) {
        const shot = remaining[index];
        const shotPrompt = buildBlueprintPrompt(referenceBlueprint, shot);
        if (!shotPrompt) throw new Error('The planner did not provide a usable prompt for planned shot #' + shot.reference_shot_index + '.');
        setPrompt(shotPrompt);
        setDraftedPlannedShotIndex(shot.reference_shot_index);
        setJob(null);
        const completed = await submitAndWait(shotPrompt, shot.reference_shot_index);
        if (completed.status !== 'succeeded' || !completed.output_asset_id) throw new Error(completed.message || 'Planned shot generation completed without a saved output asset.');
        await saveGeneratedAsset(completed.output_asset_id);
        setPlannedShotCursor((cursor) => Math.min(cursor + 1, plannedMissingShots.length));
        setDraftedPlannedShotIndex(null);
        setBatchProgress({ completed: index + 1, total: remaining.length });
      }
      await refreshRecentJobs();
      setError('Batch complete: generated ' + remaining.length + ' planned missing shot(s) and saved them to this project.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Planned-shot generation batch failed.');
      await refreshRecentJobs().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  };

  const resumeJob = async (jobId: string) => {
    if (busy) return;
    setBusy(true);
    setRemoteGenerationConsent(false);
    setError('');
    setJob(null);
    try {
      let current = await localProjects.pollVideoGeneration(project.id, jobId);
      setJob(current);
      for (let attempt = 0; attempt < 120; attempt += 1) {
        if (current.status === 'succeeded') {
          if (current.output_asset_id) await saveGeneratedAsset(current.output_asset_id);
          await refreshRecentJobs();
          return;
        }
        if (current.status === 'failed' || current.status === 'not_configured') throw new Error(current.message);
        await wait(5000);
        current = await localProjects.pollVideoGeneration(project.id, jobId);
        setJob(current);
        await refreshRecentJobs();
      }
      setError('Job is still processing. Its status is saved in Recent generations.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to resume video generation status.');
      await refreshRecentJobs().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel multi-clip-panel generation-panel">
      <div className="panel-heading">
        <div><span className="step">AI</span><h2>Generate a new shot</h2></div>
        <span className="tag muted-tag">{capabilities.configured ? 'xAI IMAGINE' : 'PROVIDER OFFLINE'}</span>
      </div>
      <p className="panel-desc">Create new footage from a prompt, optionally animate one of your local photos, then save the generated clip directly into this project timeline/media bin.</p>
      {!capabilities.configured && <small className="generation-status">Video generation is unavailable. Configure XAI_API_KEY in the local backend environment.</small>}
      <label className="generation-field">
        <span>Shot prompt</span>
        <textarea value={prompt} onChange={(event) => { setPrompt(event.target.value); setRemoteGenerationConsent(false); setDraftedPlannedShotIndex(null); }} placeholder="Describe the subject, scene, movement, camera angle, lighting and realism you need…" disabled={busy} rows={4}/>
      </label>
      <button type="button" className="outline-button" onClick={() => {
        const drafted = buildBlueprintPrompt(referenceBlueprint, nextPlannedShot);
        if (!drafted) return;
        setPrompt(drafted);
        setDraftedPlannedShotIndex(nextPlannedShot?.reference_shot_index ?? null);
        setRemoteGenerationConsent(false);
        const availableDurations = [3, 5, 6, 8, 10, 12, 15];
        if (typeof referenceBlueprint?.target_duration_seconds === 'number') {
          const requestedDuration = referenceBlueprint.target_duration_seconds;
          setDuration(availableDurations.reduce((nearest, value) => Math.abs(value - requestedDuration) < Math.abs(nearest - requestedDuration) ? value : nearest, availableDurations[0]));
        }
        const requestedRatio = referenceBlueprint?.aspect_ratio;
        if (typeof requestedRatio === 'string' && ['9:16', '16:9', '1:1', '4:3', '3:4', '3:2', '2:3'].includes(requestedRatio)) {
          setAspectRatio(requestedRatio as typeof aspectRatio);
        }
      }} disabled={!referenceBlueprint || busy}>{nextPlannedShot ? `Draft prompt for planned gap · shot ${nextPlannedShot.reference_shot_index}` : 'Draft prompt from analyzed blueprint'}</button>
      <div className="generation-options">
        {referenceImageId && <small className="generation-status">For image-to-video, xAI keeps the starting image aspect ratio; the ratio selector is disabled for this mode.</small>}
        <label className="generation-field"><span>Animate a photo (optional)</span>
          <select value={referenceImageId} onChange={(event) => { setReferenceImageId(event.target.value); setRemoteGenerationConsent(false); }} disabled={busy}>
            <option value="">Text-to-video</option>
            {photoAssets.map((asset) => <option key={asset.id} value={asset.id}>{asset.original_name}</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Duration</span>
          <select value={duration} onChange={(event) => { setDuration(Number(event.target.value)); setRemoteGenerationConsent(false); }} disabled={busy}>
            {[3, 5, 6, 8, 10, 12, 15].map((seconds) => <option key={seconds} value={seconds}>{seconds} seconds</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Aspect ratio</span>
          <select value={aspectRatio} onChange={(event) => { setAspectRatio(event.target.value as typeof aspectRatio); setRemoteGenerationConsent(false); }} disabled={busy || Boolean(referenceImageId)}>
            {(['9:16', '16:9', '1:1', '4:3', '3:4', '3:2', '2:3'] as const).map((ratio) => <option key={ratio} value={ratio}>{ratio}</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Resolution</span>
          <select value={resolution} onChange={(event) => { setResolution(event.target.value as typeof resolution); setRemoteGenerationConsent(false); }} disabled={busy}>
            <option value="480p">480p · economical</option><option value="720p">720p</option><option value="1080p">1080p</option>
          </select>
        </label>
      </div>
      <label className="reference-saved generation-audio"><input type="checkbox" checked={generateAudio} onChange={(event) => { setGenerateAudio(event.target.checked); setRemoteGenerationConsent(false); }} disabled={busy}/> Generate synchronized audio with the shot (where supported).</label>
      <small className="generation-status">Estimated video-generation charge: ~${estimatedCost.toFixed(2)} USD for {duration} seconds at {resolution}, based on xAI Imagine Video 1.5 Lite rates. Provider pricing can change; audio/input charges may vary.</small>
      <label className="reference-saved generation-audio"><input type="checkbox" checked={remoteGenerationConsent} onChange={(event) => setRemoteGenerationConsent(event.target.checked)} disabled={busy}/> I consent to sending this prompt{referenceImageId ? ' and the selected source photo' : ''} to xAI for remote video generation and related API charges. {remainingPlannedCount > 0 && canBatchPlannedShots && <span>This also authorizes a batch of {remainingPlannedCount} planned missing shots.</span>}</label>
      {remainingPlannedCount > 0 && canBatchPlannedShots && <small className="generation-status">Estimated batch charge: ~${estimatedBatchCost.toFixed(2)} USD for the remaining planned gaps, plus any applicable input-image charges.</small>}
      <div className="manual-actions">
        <button className="viralize-button" onClick={() => { void generate(); }} disabled={!capabilities.configured || busy || !prompt.trim() || !remoteGenerationConsent}>
          {busy ? <><LoaderCircle size={15} className="generation-spinner"/> Generating shot…</> : <><Sparkles size={15}/> Generate video shot</>}
        </button>
        {job && <span className="tag muted-tag">{job.status.toUpperCase()}</span>}
        {remainingPlannedCount > 0 && <button type="button" className="outline-button" onClick={() => { void generateAllPlannedShots(); }} disabled={!capabilities.configured || busy || !remoteGenerationConsent || !canBatchPlannedShots}>Generate all {remainingPlannedCount} planned gaps · ~${estimatedBatchCost.toFixed(2)}</button>}
      </div>
      {batchProgress.total > 0 && <small className="generation-status">Planned-shot batch progress: {batchProgress.completed}/{batchProgress.total} completed.</small>}
      {job && <small className="generation-status">{job.message}</small>}
      {error && <small className="generation-status generation-error">{error}</small>}
      {generatedAssetUrl && <div className="media-preview"><video controls preload="metadata" src={generatedAssetUrl}/><small><Video size={13}/> Generated shot · saved as a local project asset</small></div>}
      {recentJobs.length > 0 && <div className="generation-history">
        <div className="panel-heading"><div><span className="step">JOBS</span><h2>Recent generations</h2></div></div>
        {recentJobs.slice(0, 5).map((recent) => <div className="generation-history-item" key={recent.job_id}>
          <div><span className="tag muted-tag">{recent.status.toUpperCase()}</span>{recent.shot_index && <span className="tag muted-tag">SHOT {recent.shot_index}</span>}<small>{(recent.prompt ?? '').slice(0, 150)}{(recent.prompt ?? '').length > 150 ? '…' : ''}</small><small>{recent.message}</small></div>
          {recent.job_id && (recent.status === 'queued' || recent.status === 'running') && <button type="button" className="outline-button" onClick={() => { void resumeJob(recent.job_id as string); }} disabled={busy}>Resume status</button>}
          {recent.output_asset_id && recent.status === 'succeeded' && <button type="button" className="outline-button" onClick={() => setGeneratedAssetUrl(localProjects.assetUrl(project.id, recent.output_asset_id as string))} disabled={busy}>Preview</button>}
        </div>)}
      </div>}
    </section>
  );
}
 + estimatedBatchCost.toFixed(2) + ' USD).' : ''}</label>
      <div className="manual-actions">
        <button className="viralize-button" onClick={() => { void generate(); }} disabled={!capabilities.configured || busy || !prompt.trim() || !remoteGenerationConsent}>
          {busy ? <><LoaderCircle size={15} className="generation-spinner"/> Generating shot…</> : <><Sparkles size={15}/> Generate video shot</>}
        </button>
        {job && <span className="tag muted-tag">{job.status.toUpperCase()}</span>}
      </div>
      {job && <small className="generation-status">{job.message}</small>}
      {error && <small className="generation-status generation-error">{error}</small>}
      {generatedAssetUrl && <div className="media-preview"><video controls preload="metadata" src={generatedAssetUrl}/><small><Video size={13}/> Generated shot · saved as a local project asset</small></div>}
    </section>
  );
}
