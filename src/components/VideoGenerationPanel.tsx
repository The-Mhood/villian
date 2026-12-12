'use client';

import { useState } from 'react';
import { Sparkles, Video, LoaderCircle } from 'lucide-react';
import {
  localProjects,
  type LocalProject,
  type LocalAsset,
  type VideoGenerationCapabilities,
  type VideoGenerationJob,
} from '@/lib/local-api';

type Props = {
  project: LocalProject;
  photoAssets: LocalAsset[];
  capabilities: VideoGenerationCapabilities;
  onProjectUpdated: (project: LocalProject) => void;
};

const wait = (milliseconds: number) => new Promise((resolve) => setTimeout(resolve, milliseconds));

export default function VideoGenerationPanel({ project, photoAssets, capabilities, onProjectUpdated }: Props) {
  const [prompt, setPrompt] = useState('');
  const [duration, setDuration] = useState(5);
  const [aspectRatio, setAspectRatio] = useState<'9:16' | '16:9' | '1:1' | '4:3' | '3:4' | '3:2' | '2:3'>('9:16');
  const [resolution, setResolution] = useState<'480p' | '720p' | '1080p'>('480p');
  const [generateAudio, setGenerateAudio] = useState(true);
  const [referenceImageId, setReferenceImageId] = useState('');
  const [remoteGenerationConsent, setRemoteGenerationConsent] = useState(false);
  const [job, setJob] = useState<VideoGenerationJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [generatedAssetUrl, setGeneratedAssetUrl] = useState('');
  const estimatedRate = resolution === '480p' ? 0.02 : resolution === '720p' ? 0.03 : 0.14;
  const estimatedCost = duration * estimatedRate;

  const generate = async () => {
    if (!capabilities.configured || !prompt.trim() || busy) return;
    setBusy(true);
    setError('');
    setJob(null);
    setGeneratedAssetUrl('');
    try {
      let current = await localProjects.submitVideoGeneration(project.id, {
        prompt: prompt.trim(),
        duration_seconds: duration,
        aspect_ratio: aspectRatio,
        resolution,
        generate_audio: generateAudio,
        ...(referenceImageId ? { reference_image_ids: [referenceImageId] } : {}),
      });
      setJob(current);
      if (!current.job_id) throw new Error(current.message || 'The provider did not return a generation job ID.');
      const jobId = current.job_id;

      for (let attempt = 0; attempt < 120; attempt += 1) {
        if (current.status === 'succeeded') {
          if (current.output_asset_id) {
            const refreshed = await localProjects.get(project.id);
            onProjectUpdated(refreshed);
            setGeneratedAssetUrl(localProjects.assetUrl(project.id, current.output_asset_id));
          }
          break;
        }
        if (current.status === 'failed' || current.status === 'not_configured') {
          setError(current.message);
          break;
        }
        await wait(5000);
        current = await localProjects.pollVideoGeneration(project.id, jobId);
        setJob(current);
      }
      if (current.status === 'queued' || current.status === 'running') {
        setError('Generation is still processing. The job remains saved in this project; you can try refreshing its status later.');
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Video generation failed.');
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
        <textarea value={prompt} onChange={(event) => { setPrompt(event.target.value); setRemoteGenerationConsent(false); }} placeholder="Describe the subject, scene, movement, camera angle, lighting and realism you need…" disabled={busy} rows={4}/>
      </label>
      <div className="generation-options">
        <label className="generation-field"><span>Animate a photo (optional)</span>
          <select value={referenceImageId} onChange={(event) => { setReferenceImageId(event.target.value); setRemoteGenerationConsent(false); }} disabled={busy}>
            <option value="">Text-to-video</option>
            {photoAssets.map((asset) => <option key={asset.id} value={asset.id}>{asset.original_name}</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Duration</span>
          <select value={duration} onChange={(event) => setDuration(Number(event.target.value))} disabled={busy}>
            {[3, 5, 6, 8, 10, 12, 15].map((seconds) => <option key={seconds} value={seconds}>{seconds} seconds</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Aspect ratio</span>
          <select value={aspectRatio} onChange={(event) => setAspectRatio(event.target.value as typeof aspectRatio)} disabled={busy}>
            {(['9:16', '16:9', '1:1', '4:3', '3:4', '3:2', '2:3'] as const).map((ratio) => <option key={ratio} value={ratio}>{ratio}</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Resolution</span>
          <select value={resolution} onChange={(event) => setResolution(event.target.value as typeof resolution)} disabled={busy}>
            <option value="480p">480p · economical</option><option value="720p">720p</option><option value="1080p">1080p</option>
          </select>
        </label>
      </div>
      <label className="reference-saved generation-audio"><input type="checkbox" checked={generateAudio} onChange={(event) => setGenerateAudio(event.target.checked)} disabled={busy}/> Generate synchronized audio with the shot (where supported).</label>
      <small className="generation-status">Estimated video-generation charge: ~${estimatedCost.toFixed(2)} USD for {duration} seconds at {resolution}, based on xAI Imagine Video 1.5 Lite rates. Provider pricing can change; audio/input charges may vary.</small>
      <label className="reference-saved generation-audio"><input type="checkbox" checked={remoteGenerationConsent} onChange={(event) => setRemoteGenerationConsent(event.target.checked)} disabled={busy}/> I consent to sending this prompt{referenceImageId ? ' and the selected source photo' : ''} to xAI for remote video generation, and understand that it may incur API charges.</label>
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
