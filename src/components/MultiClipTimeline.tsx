'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowUp, Film, Plus, Split, Trash2 } from 'lucide-react';
import { localProjects, type LocalProject, type LocalAsset, type TimelineClip, type ManualEditResult, type TimelineRenderJob } from '@/lib/local-api';

type Props = {
  project: LocalProject;
  videoAssets: LocalAsset[];
  setProject: (project: LocalProject) => void;
};

const newId = () => crypto.randomUUID().replaceAll('-', '');
const readTimelineClips = (value: unknown): TimelineClip[] => {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is TimelineClip => {
    if (!item || typeof item !== 'object') return false;
    const clip = item as Partial<TimelineClip>;
    return typeof clip.clip_id === 'string' && typeof clip.asset_id === 'string'
      && typeof clip.start_seconds === 'number' && typeof clip.end_seconds === 'number'
      && clip.end_seconds > clip.start_seconds;
  });
};

export default function MultiClipTimeline({ project, videoAssets, setProject }: Props) {
  const [clips, setClips] = useState<TimelineClip[]>(() => readTimelineClips(project.edit_state.timeline_clips));
  const [selectedClipId, setSelectedClipId] = useState<string | null>(() => clips[0]?.clip_id ?? null);
  const [selectedAssetId, setSelectedAssetId] = useState(videoAssets[0]?.id ?? '');
  const [clipPlayhead, setClipPlayhead] = useState(() => clips[0]?.start_seconds ?? 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<ManualEditResult | null>(null);
  const [job, setJob] = useState<TimelineRenderJob | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [dropTargetClipId, setDropTargetClipId] = useState<string | null>(null);
  const clipPreviewRef = useRef<HTMLVideoElement | null>(null);

  const activeAssetId = videoAssets.some((asset) => asset.id === selectedAssetId)
    ? selectedAssetId
    : videoAssets[0]?.id ?? '';

  const selectedClip = clips.find((clip) => clip.clip_id === selectedClipId) ?? clips[0] ?? null;
  const selectedClipIndex = selectedClip ? clips.findIndex((clip) => clip.clip_id === selectedClip.clip_id) : -1;
  const nextSelectedClip = selectedClipIndex >= 0 ? clips[selectedClipIndex + 1] ?? null : null;
  const maximumCrossfadeDuration = selectedClip && nextSelectedClip
    ? Math.min(2, selectedClip.end_seconds - selectedClip.start_seconds, nextSelectedClip.end_seconds - nextSelectedClip.start_seconds)
    : 0;
  const totalDuration = clips.reduce((sum, clip) => sum + clip.end_seconds - clip.start_seconds, 0);
  const clipAssetName = (assetId: string) => videoAssets.find((asset) => asset.id === assetId)?.original_name ?? 'Missing source asset';

  useEffect(() => {
    const preview = clipPreviewRef.current;
    if (!preview || !selectedClip) return;
    const boundedTime = Math.min(selectedClip.end_seconds, Math.max(selectedClip.start_seconds, clipPlayhead));
    if (Math.abs(preview.currentTime - boundedTime) > 0.05) preview.currentTime = boundedTime;
  }, [clipPlayhead, selectedClip, selectedClip?.clip_id, selectedClip?.start_seconds, selectedClip?.end_seconds]);

  const persist = async (next: TimelineClip[]): Promise<boolean> => {
    const previous = clips;
    setBusy(true);
    setClips(next);
    setResult(null);
    setJob(null);
    setError('');
    try {
      const updated = await localProjects.update(project.id, {
        edit_state: { ...project.edit_state, mode: 'timeline-edit', timeline_clips: next },
      });
      setProject(updated);
      return true;
    } catch (cause) {
      setClips(previous);
      setError(cause instanceof Error ? cause.message : 'Unable to save timeline to the local project.');
      return false;
    } finally {
      setBusy(false);
    }
  };

  const addClip = async () => {
    if (!activeAssetId || busy) return;
    setBusy(true);
    setError('');
    try {
      const profile = await localProjects.assetProfile(project.id, activeAssetId);
      const duration = profile.profile.duration_seconds;
      if (typeof duration !== 'number' || !Number.isFinite(duration) || duration <= 0) {
        throw new Error('Could not determine this video’s duration.');
      }
      const clip: TimelineClip = { clip_id: newId(), asset_id: activeAssetId, start_seconds: 0, end_seconds: duration };
      const next = [...clips, clip];
      if (!await persist(next)) return;
      setSelectedClipId(clip.clip_id);
      setClipPlayhead(Math.min(duration, 0.5));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to add source clip.');
    } finally {
      setBusy(false);
    }
  };

  const splitClip = async () => {
    if (!selectedClip || clipPlayhead <= selectedClip.start_seconds + 0.05 || clipPlayhead >= selectedClip.end_seconds - 0.05) {
      setError('Move the clip playhead inside the selected segment to split it.');
      return;
    }
    const index = clips.findIndex((clip) => clip.clip_id === selectedClip.clip_id);
    const splitTime = Number(clipPlayhead.toFixed(3));
    const firstDuration = splitTime - selectedClip.start_seconds;
    const secondDuration = selectedClip.end_seconds - splitTime;
    const boundFadeSettings = (clip: TimelineClip, duration: number): TimelineClip => ({
      ...clip,
      audio_fade_in_seconds: Math.min(clip.audio_fade_in_seconds ?? 0, duration),
      audio_fade_out_seconds: Math.min(clip.audio_fade_out_seconds ?? 0, duration),
      video_fade_out_seconds: Math.min(clip.video_fade_out_seconds ?? 0, duration),
    });
    const first = boundFadeSettings({ ...selectedClip, end_seconds: splitTime, transition_out: 'cut', transition_duration_seconds: 0 }, firstDuration);
    const second: TimelineClip = boundFadeSettings({ ...selectedClip, clip_id: newId(), start_seconds: splitTime, transition_duration_seconds: Math.min(selectedClip.transition_duration_seconds ?? 0, secondDuration) }, secondDuration);
    const next = [...clips.slice(0, index), first, second, ...clips.slice(index + 1)];
    if (!await persist(next)) return;
    setSelectedClipId(second.clip_id);
    setClipPlayhead(second.start_seconds + (second.end_seconds - second.start_seconds) / 2);
  };

  const moveClip = async (direction: -1 | 1) => {
    if (!selectedClip) return;
    const index = clips.findIndex((clip) => clip.clip_id === selectedClip.clip_id);
    const target = index + direction;
    if (target < 0 || target >= clips.length) return;
    const next = [...clips];
    [next[index], next[target]] = [next[target], next[index]];
    await persist(next);
  };

  const reorderClipTo = async (sourceClipId: string, targetClipId: string) => {
    if (busy || sourceClipId === targetClipId) return;
    const sourceIndex = clips.findIndex((clip) => clip.clip_id === sourceClipId);
    const targetIndex = clips.findIndex((clip) => clip.clip_id === targetClipId);
    if (sourceIndex < 0 || targetIndex < 0) return;
    const next = [...clips];
    const [moving] = next.splice(sourceIndex, 1);
    next.splice(targetIndex, 0, moving);
    if (await persist(next)) setSelectedClipId(sourceClipId);
  };

  const updateSelectedClipSettings = async (patch: Partial<Pick<TimelineClip, 'audio_volume_factor' | 'audio_fade_in_seconds' | 'audio_fade_out_seconds' | 'video_fade_out_seconds' | 'transition_out' | 'transition_duration_seconds'>>) => {
    if (!selectedClip || busy) return;
    const next = clips.map((clip) => clip.clip_id === selectedClip.clip_id ? { ...clip, ...patch } : clip);
    await persist(next);
  };

  const removeClip = async () => {
    if (!selectedClip) return;
    const next = clips.filter((clip) => clip.clip_id !== selectedClip.clip_id);
    if (!await persist(next)) return;
    setSelectedClipId(next[0]?.clip_id ?? null);
    setClipPlayhead(next[0]?.start_seconds ?? 0);
  };

  const render = async () => {
    if (clips.length === 0 || busy) return;
    setBusy(true);
    setError('');
    setResult(null);
    setJob(null);
    try {
      const queued = await localProjects.renderTimeline(project.id, clips);
      setJob(queued);
      setJobId(queued.job_id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to start timeline render.');
      setBusy(false);
    }
  };

  const cancelRender = async () => {
    if (!jobId || job?.status === 'cancelling') return;
    try {
      setJob(await localProjects.cancelTimelineRender(project.id, jobId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to cancel timeline render.');
    }
  };

  useEffect(() => {
    if (!jobId) return;
    let active = true;
    let polling = false;
    const poll = async () => {
      if (polling) return;
      polling = true;
      try {
        const updated = await localProjects.timelineRenderJob(project.id, jobId);
        if (!active) return;
        setJob(updated);
        if (updated.status === 'completed') {
          if (updated.result) setResult(updated.result);
          const refreshedProject = await localProjects.get(project.id);
          if (!active) return;
          setProject(refreshedProject);
          setBusy(false);
          setJobId(null);
        } else if (updated.status === 'failed' || updated.status === 'cancelled') {
          setError(updated.error ?? updated.message);
          setBusy(false);
          setJobId(null);
        }
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : 'Lost connection to timeline render status.');
          setBusy(false);
          setJobId(null);
        }
      } finally {
        polling = false;
      }
    };
    const interval = setInterval(() => { void poll(); }, 700);
    void poll();
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [jobId, project.id, setProject]);

  const restore = async () => {
    if (!result || busy) return;
    setBusy(true);
    try {
      const restored = await localProjects.restoreSnapshot(project.id, result.snapshot_id);
      setProject(restored);
      const restoredClips = restored.edit_state.timeline_clips;
      if (Array.isArray(restoredClips)) {
        const nextClips = readTimelineClips(restoredClips);
        setClips(nextClips);
        setSelectedClipId(nextClips[0]?.clip_id ?? null);
        setClipPlayhead(nextClips[0]?.start_seconds ?? 0);
      }
      setResult(null);
      setJob(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not restore previous project state.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel multi-clip-panel">
      <div className="panel-heading">
        <div><span className="step">07</span><h2>Multi-clip timeline</h2></div>
        <span className="tag muted-tag">LOCAL EDITOR</span>
      </div>
      <p className="panel-desc">Insert local source videos, split a segment at its playhead, reorder clips, remove segments, then render a real concatenated MP4. Project timeline data is saved locally.</p>
      <div className="timeline-add-row">
        <select aria-label="Video source to insert" value={activeAssetId} onChange={(event) => setSelectedAssetId(event.target.value)} disabled={busy || videoAssets.length === 0}>
          {videoAssets.map((asset, index) => <option key={`${asset.id}-${index}`} value={asset.id}>{asset.original_name}</option>)}
        </select>
        <button className="outline-button" onClick={() => void addClip()} disabled={busy || !selectedAssetId || clips.length >= 30}><Plus size={14}/> Insert clip</button>
      </div>
      <div className="multi-clip-list" role="list" aria-label="Timeline clips">
        {clips.length === 0 && <div className="empty-assets"><span>Timeline is empty</span><span>Insert a video asset to begin</span></div>}
        {clips.map((clip, index) => <button type="button" role="listitem" draggable={!busy} key={clip.clip_id} className={`multi-clip-item${clip.clip_id === selectedClip?.clip_id ? ' selected' : ''}${clip.clip_id === dropTargetClipId ? ' drag-over' : ''}`} onClick={() => { setSelectedClipId(clip.clip_id); setClipPlayhead(clip.start_seconds + (clip.end_seconds - clip.start_seconds) / 2); }} onDragStart={(event) => { event.dataTransfer.setData('text/plain', clip.clip_id); event.dataTransfer.effectAllowed = 'move'; }} onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = 'move'; setDropTargetClipId(clip.clip_id); }} onDragLeave={() => setDropTargetClipId((current) => current === clip.clip_id ? null : current)} onDrop={(event) => { event.preventDefault(); const sourceClipId = event.dataTransfer.getData('text/plain'); setDropTargetClipId(null); void reorderClipTo(sourceClipId, clip.clip_id); }} onDragEnd={() => setDropTargetClipId(null)} aria-label={`Clip ${index + 1}: ${clipAssetName(clip.asset_id)}. Drag to reorder.`}>
          <span className="multi-clip-index">{String(index + 1).padStart(2, '0')}</span>
          <span className="multi-clip-name"><Film size={14}/>{clipAssetName(clip.asset_id)}<small>{clip.start_seconds.toFixed(2)}s – {clip.end_seconds.toFixed(2)}s · {(clip.end_seconds - clip.start_seconds).toFixed(2)}s</small></span>
        </button>)}
      </div>
      {selectedClip && <div className="media-preview multi-clip-preview">
        <video ref={clipPreviewRef} controls preload="metadata" src={localProjects.assetUrl(project.id, selectedClip.asset_id)} onLoadedMetadata={(event) => { event.currentTarget.currentTime = Math.min(selectedClip.end_seconds, Math.max(selectedClip.start_seconds, clipPlayhead)); }} onTimeUpdate={(event) => { const time = event.currentTarget.currentTime; if (time >= selectedClip.end_seconds) { event.currentTarget.pause(); event.currentTarget.currentTime = selectedClip.end_seconds; } setClipPlayhead(Math.min(selectedClip.end_seconds, Math.max(selectedClip.start_seconds, time))); }} />
        <small>Preview of selected segment · source range {selectedClip.start_seconds.toFixed(2)}–{selectedClip.end_seconds.toFixed(2)}s</small>
      </div>}
      {selectedClip && <div className="multi-clip-controls">
        <label className="manual-slider"><span>Segment playhead <b>{clipPlayhead.toFixed(2)}s</b></span><input aria-label="Selected clip segment playhead" type="range" min={selectedClip.start_seconds} max={selectedClip.end_seconds} step="0.01" value={Math.min(selectedClip.end_seconds, Math.max(selectedClip.start_seconds, clipPlayhead))} onChange={(event) => setClipPlayhead(Number(event.target.value))} disabled={busy || selectedClip.end_seconds - selectedClip.start_seconds <= 0.1}/></label>
        <div className="multi-clip-controls">
          <label className="manual-slider"><span>Clip audio volume <b>{(selectedClip.audio_volume_factor ?? 1).toFixed(2)}×</b></span><input aria-label="Selected clip audio volume" type="range" min="0" max="2" step="0.05" value={selectedClip.audio_volume_factor ?? 1} onChange={(event) => void updateSelectedClipSettings({ audio_volume_factor: Number(event.target.value) })} disabled={busy}/></label>
          <label className="manual-slider"><span>Audio fade in <b>{(selectedClip.audio_fade_in_seconds ?? 0).toFixed(2)}s</b></span><input aria-label="Selected clip audio fade in duration" type="range" min="0" max={Math.min(5, selectedClip.end_seconds - selectedClip.start_seconds)} step="0.05" value={selectedClip.audio_fade_in_seconds ?? 0} onChange={(event) => void updateSelectedClipSettings({ audio_fade_in_seconds: Number(event.target.value) })} disabled={busy}/></label>
          <label className="manual-slider"><span>Audio fade out <b>{(selectedClip.audio_fade_out_seconds ?? 0).toFixed(2)}s</b></span><input aria-label="Selected clip audio fade out duration" type="range" min="0" max={Math.min(5, selectedClip.end_seconds - selectedClip.start_seconds)} step="0.05" value={selectedClip.audio_fade_out_seconds ?? 0} onChange={(event) => void updateSelectedClipSettings({ audio_fade_out_seconds: Number(event.target.value) })} disabled={busy}/></label>
          <label className="manual-slider"><span>Video fade to black <b>{(selectedClip.video_fade_out_seconds ?? 0).toFixed(2)}s</b></span><input aria-label="Selected clip video fade out duration" type="range" min="0" max={Math.min(3, selectedClip.end_seconds - selectedClip.start_seconds)} step="0.05" value={selectedClip.video_fade_out_seconds ?? 0} onChange={(event) => void updateSelectedClipSettings({ video_fade_out_seconds: Number(event.target.value) })} disabled={busy}/></label>
          <label className="manual-slider"><span>Transition to next clip</span><select aria-label="Selected clip transition to next clip" value={selectedClip.transition_out ?? 'cut'} onChange={(event) => void updateSelectedClipSettings({ transition_out: event.target.value as 'cut' | 'crossfade', transition_duration_seconds: event.target.value === 'crossfade' ? Math.max(0.25, Math.min(selectedClip.transition_duration_seconds ?? 0.5, maximumCrossfadeDuration)) : 0 })} disabled={busy || !nextSelectedClip || maximumCrossfadeDuration < 0.25}><option value="cut">Hard cut</option><option value="crossfade">Crossfade</option></select></label>
          {(selectedClip.transition_out ?? 'cut') === 'crossfade' && <label className="manual-slider"><span>Crossfade duration <b>{(selectedClip.transition_duration_seconds ?? 0.5).toFixed(2)}s</b></span><input aria-label="Selected clip crossfade duration" type="range" min="0.25" max={maximumCrossfadeDuration} step="0.05" value={Math.min(selectedClip.transition_duration_seconds ?? 0.5, maximumCrossfadeDuration)} onChange={(event) => void updateSelectedClipSettings({ transition_duration_seconds: Number(event.target.value) })} disabled={busy || !nextSelectedClip || maximumCrossfadeDuration < 0.25}/></label>}
        </div>
        <div className="manual-actions">
          <button className="outline-button" onClick={() => void splitClip()} disabled={busy || clips.length >= 30}><Split size={14}/> Split at playhead</button>
          <button className="outline-button" onClick={() => void moveClip(-1)} disabled={busy || clips.findIndex((clip) => clip.clip_id === selectedClip.clip_id) === 0}><ArrowUp size={14}/> Move up</button>
          <button className="outline-button" onClick={() => void moveClip(1)} disabled={busy || clips.findIndex((clip) => clip.clip_id === selectedClip.clip_id) === clips.length - 1}><ArrowDown size={14}/> Move down</button>
          <button className="outline-button" onClick={() => void removeClip()} disabled={busy}><Trash2 size={14}/> Remove</button>
        </div>
      </div>}
      <div className="timeline-total"><span>{clips.length} segment(s)</span><strong>{totalDuration.toFixed(2)}s total sequence</strong></div>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <div className="timeline-render-actions">
        <button className="viralize-button" onClick={() => void render()} disabled={busy || clips.length === 0}><Film size={16}/>{busy ? 'RENDERING TIMELINE…' : 'RENDER MULTI-CLIP TIMELINE'} <span>→</span></button>
        {jobId && <button className="outline-button timeline-cancel-button" onClick={() => void cancelRender()} disabled={job?.status === 'cancelling'}>{job?.status === 'cancelling' ? 'CANCELLING…' : 'Cancel render'}</button>}
      </div>
      {job && <div className="timeline-job-progress" role="status" aria-live="polite">
        <div className="timeline-job-heading"><span>{job.stage.replaceAll('_', ' ').toUpperCase()}</span><strong>{Math.round(job.progress)}%</strong></div>
        <progress max={100} value={job.progress} aria-label="Timeline render progress"/>
        <small>{job.message}</small>
      </div>}
      {result && <div className="asset-list"><strong>{result.message}</strong><small>QC: {Object.entries(result.quality_checks).map(([key, value]) => `${key}=${String(value)}`).join(' · ')}</small><div className="media-preview"><video controls preload="metadata" src={localProjects.renderUrl(project.id, result.run_id)}/><small>Rendered multi-clip sequence</small></div><a className="asset-open" href={localProjects.renderUrl(project.id, result.run_id)} target="_blank" rel="noreferrer">Open rendered timeline</a><button className="asset-open" onClick={() => void restore()} disabled={busy}>Restore prior edit state</button></div>}
    </section>
  );
}
