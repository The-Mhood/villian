'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Aperture, AudioLines, Clapperboard, FolderOpen, Image as ImageIcon, Layers3,
  Plus, Settings2, Sparkles, Upload, Video, WandSparkles, X, RefreshCw,
} from 'lucide-react';
import MultiClipTimeline from '@/components/MultiClipTimeline';
import VideoGenerationPanel from '@/components/VideoGenerationPanel';
import ImageGenerationPanel from '@/components/ImageGenerationPanel';
import StudioHome from '@/components/StudioHome';
import { localProjects, type LocalProject, type PhotoViralizeResult, type VideoViralizeResult, type ManualEditResult, type ManualEditOperation, type AssetProfile, type AgentChatResult, type ReferenceRequirements, type VideoGenerationCapabilities } from '@/lib/local-api';

type Mode = 'video' | 'photo';
const prettySize = (bytes: number) => bytes >= 1024 * 1024 * 1024
  ? `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`
  : `${(bytes / 1024 / 1024).toFixed(1)} MB`;

export default function Home() {
  const [mode, setMode] = useState<Mode>('video');
  const [enteredStudio, setEnteredStudio] = useState(false);
  const [workspaceView, setWorkspaceView] = useState<'prepare' | 'edit' | 'timeline' | 'generate' | 'agent'>('prepare');
  const [project, setProject] = useState<LocalProject | null>(null);
  const [projects, setProjects] = useState<LocalProject[]>([]);
  const [referenceUrl, setReferenceUrl] = useState('');
  const [projectsOpen, setProjectsOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [analyzingReferenceId, setAnalyzingReferenceId] = useState<string | null>(null);
  const [remoteVisionConfigured, setRemoteVisionConfigured] = useState(false);
  const [remoteAiProvider, setRemoteAiProvider] = useState<'openai' | 'xai'>('openai');
  const [imageEditProvider, setImageEditProvider] = useState<'openai' | 'xai'>('openai');
  const [xaiImageGenerationConfigured, setXaiImageGenerationConfigured] = useState(false);
  const [videoGenerationCapabilities, setVideoGenerationCapabilities] = useState<VideoGenerationCapabilities | null>(null);
  const [remoteAiConsent, setRemoteAiConsent] = useState(false);
  const [selectedBlueprintAssetId, setSelectedBlueprintAssetId] = useState<string | null>(null);
  const [selectedPhotoSourceId, setSelectedPhotoSourceId] = useState<string | null>(null);
  const [selectedPhotoReferenceId, setSelectedPhotoReferenceId] = useState<string | null>(null);
  const [selectedVideoSourceId, setSelectedVideoSourceId] = useState<string | null>(null);
  const [selectedVideoReferenceId, setSelectedVideoReferenceId] = useState<string | null>(null);
  const [viralizeRemoteConsent, setViralizeRemoteConsent] = useState(false);
  const [viralizeVideoRemoteConsent, setViralizeVideoRemoteConsent] = useState(false);
  const [viralizeResult, setViralizeResult] = useState<PhotoViralizeResult | null>(null);
  const [viralizeVideoResult, setViralizeVideoResult] = useState<VideoViralizeResult | null>(null);
  const [manualPhotoResult, setManualPhotoResult] = useState<ManualEditResult | null>(null);
  const [manualVideoResult, setManualVideoResult] = useState<ManualEditResult | null>(null);
  const [manualPhotoExposure, setManualPhotoExposure] = useState(0);
  const [manualPhotoContrast, setManualPhotoContrast] = useState(1);
  const [manualPhotoSaturation, setManualPhotoSaturation] = useState(1);
  const [manualPhotoSharpness, setManualPhotoSharpness] = useState(1);
  const [manualPhotoCropZoom, setManualPhotoCropZoom] = useState(1);
  const [manualPhotoRotation, setManualPhotoRotation] = useState(0);
  const [manualVideoExposure, setManualVideoExposure] = useState(0);
  const [manualVideoContrast, setManualVideoContrast] = useState(1);
  const [manualVideoSaturation, setManualVideoSaturation] = useState(1);
  const [manualVideoSharpness, setManualVideoSharpness] = useState(1);
  const [manualVideoVolume, setManualVideoVolume] = useState(1);
  const [manualVideoFadeOut, setManualVideoFadeOut] = useState(0);
  const [manualVideoCropZoom, setManualVideoCropZoom] = useState(1);
  const [manualVideoTrimStart, setManualVideoTrimStart] = useState(0);
  const [manualVideoTrimEnd, setManualVideoTrimEnd] = useState(0);
  const [sourcePlayhead, setSourcePlayhead] = useState(0);
  const sourceVideoRef = useRef<HTMLVideoElement | null>(null);
  const [agentChatMessage, setAgentChatMessage] = useState('');
  const [agentChatRemoteConsent, setAgentChatRemoteConsent] = useState(false);
  const [agentChatResult, setAgentChatResult] = useState<AgentChatResult | null>(null);
  const [videoProfile, setVideoProfile] = useState<AssetProfile['profile'] | null>(null);
  const [referenceRequirements, setReferenceRequirements] = useState<{ referenceId: string; sourceAssetId: string | null; remoteAiConsent: boolean; result: ReferenceRequirements } | null>(null);
  const [requirementsLoading, setRequirementsLoading] = useState(false);
  const [requirementsError, setRequirementsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refreshProjects = useCallback(async (selectId?: string) => {
    const rows = await localProjects.list();
    setProjects(rows);
    if (selectId) {
      const selected = await localProjects.get(selectId);
      setProject(selected);
      return selected;
    }
    if (project && rows.some((row) => row.id === project.id)) {
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      return refreshed;
    }
    if (rows.length) {
      const selected = await localProjects.get(rows[0].id);
      setProject(selected);
      return selected;
    }
    const created = await localProjects.create('Untitled project');
    setProjects([created]);
    setProject(created);
    return created;
  }, [project]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const capabilities = await localProjects.capabilities();
        if (active) { setRemoteVisionConfigured(capabilities.remote_vision_configured); setRemoteAiProvider(capabilities.remote_ai_provider); setImageEditProvider(capabilities.image_edit_provider); setXaiImageGenerationConfigured(capabilities.xai_image_generation_configured); }
        const generationCapabilities = await localProjects.videoGenerationCapabilities();
        if (active) setVideoGenerationCapabilities(generationCapabilities);
        const rows = await localProjects.list();
        if (!active) return;
        setProjects(rows);
        if (!active) return;
        setProject(null);
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to connect to local project storage. Start the Villian API.');
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, []);

  const visibleAssets = useMemo(
    () => project?.assets.filter((asset) => asset.category === 'media' && asset.media_kind === mode) ?? [],
    [project, mode],
  );
  const referenceAssets = useMemo(
    () => project?.assets.filter((asset) => asset.category === 'reference' && asset.media_kind === mode) ?? [],
    [project, mode],
  );
  const photoSourceAssets = project?.assets.filter((asset) => asset.category === 'media' && asset.media_kind === 'photo') ?? [];
  const photoReferenceAssets = project ? project.assets.filter((asset) => asset.category === 'reference' && asset.media_kind === 'photo' && project.references.some((item) => item.asset_id === asset.id && item.status === 'ready')) : [];
  const selectedPhotoSource = photoSourceAssets.find((asset) => asset.id === selectedPhotoSourceId) ?? photoSourceAssets[0];
  const selectedPhotoReference = photoReferenceAssets.find((asset) => asset.id === selectedPhotoReferenceId) ?? photoReferenceAssets[0];
  const videoSourceAssets = project?.assets.filter((asset) => asset.category === 'media' && asset.media_kind === 'video') ?? [];
  const videoReferenceAssets = project ? project.assets.filter((asset) => asset.category === 'reference' && asset.media_kind === 'video' && project.references.some((item) => item.asset_id === asset.id && item.status === 'ready')) : [];
  const selectedVideoSource = videoSourceAssets.find((asset) => asset.id === selectedVideoSourceId) ?? videoSourceAssets[0];
  const selectedVideoReference = videoReferenceAssets.find((asset) => asset.id === selectedVideoReferenceId) ?? videoReferenceAssets[0];
  const selectedVideoBlueprint = (project?.references.find((item) => item.asset_id === selectedVideoReference?.id && item.status === 'ready')?.blueprint ?? null) as Record<string, unknown> | null;
  const effectivePreflightConsent = viralizeVideoRemoteConsent && Boolean(selectedVideoSource);
  const videoDurationSeconds = typeof videoProfile?.duration_seconds === 'number' ? videoProfile.duration_seconds : 0;
  const effectiveVideoDuration = Math.max(0, manualVideoTrimEnd - manualVideoTrimStart);

  useEffect(() => {
    if (!project || !selectedVideoSource) return;
    let cancelled = false;
    const loadProfile = async () => {
      try {
        const result = await localProjects.assetProfile(project.id, selectedVideoSource.id);
        if (cancelled) return;
        setVideoProfile(result.profile);
        const duration = typeof result.profile.duration_seconds === 'number' ? result.profile.duration_seconds : 0;
        // A newly selected source should begin with its complete range, not the previous clip's trim.
        setManualVideoTrimStart(0);
        setManualVideoTrimEnd(duration);
      } catch (cause) {
        if (cancelled) return;
        setVideoProfile(null);
        setError(cause instanceof Error ? cause.message : 'Unable to read video profile');
      }
    };
    void loadProfile();
    return () => { cancelled = true; };
  }, [project?.id, selectedVideoSource?.id]);

  useEffect(() => {
    if (!project || !selectedVideoReference || !project.references.some((item) => item.asset_id === selectedVideoReference.id && item.status === 'ready')) {
      return;
    }
    let cancelled = false;
    Promise.resolve()
      .then(() => {
        if (cancelled) return undefined;
        setRequirementsLoading(true);
        setRequirementsError(null);
        return localProjects.referenceRequirements(project.id, selectedVideoReference.id, selectedVideoSource?.id, effectivePreflightConsent);
      })
      .then((result) => {
        if (!cancelled && result) setReferenceRequirements({ referenceId: selectedVideoReference.id, sourceAssetId: selectedVideoSource?.id ?? null, remoteAiConsent: effectivePreflightConsent, result });
      })
      .catch((cause) => {
        if (!cancelled) {
          setReferenceRequirements(null);
          const message = cause instanceof Error ? cause.message : 'Unable to load reference requirements';
          setRequirementsError(message);
          setError(message);
        }
      })
      .finally(() => { if (!cancelled) setRequirementsLoading(false); });
    return () => { cancelled = true; };
  }, [project?.id, selectedVideoReference?.id, selectedVideoSource?.id, project?.references, effectivePreflightConsent]);



  const resetEditorUI = () => {
    setWorkspaceView('prepare');
    setSelectedPhotoSourceId(null); setSelectedPhotoReferenceId(null);
    setSelectedVideoSourceId(null); setSelectedVideoReferenceId(null);
    setViralizeResult(null); setViralizeVideoResult(null);
    setManualPhotoResult(null); setManualVideoResult(null);
    setManualPhotoExposure(0); setManualPhotoContrast(1); setManualPhotoSaturation(1); setManualPhotoSharpness(1); setManualPhotoCropZoom(1); setManualPhotoRotation(0);
    setManualVideoExposure(0); setManualVideoContrast(1); setManualVideoSaturation(1); setManualVideoSharpness(1); setManualVideoCropZoom(1);
    setManualVideoVolume(1); setManualVideoFadeOut(0); setManualVideoTrimStart(0); setManualVideoTrimEnd(0); setVideoProfile(null);
    setAgentChatMessage(''); setAgentChatRemoteConsent(false); setAgentChatResult(null);
  };

  const createProject = async (title = 'Untitled project', initialMode: Mode = 'video') => {
    setBusy(true); setError('');
    try {
      const created = await localProjects.create(title.trim() || 'Untitled project');
      setProjects((rows) => [created, ...rows]);
      setProject(created);
      setMode(initialMode);
      setEnteredStudio(true);
      resetEditorUI();
      setProjectsOpen(false);
      setReferenceUrl('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create project');
    } finally { setBusy(false); }
  };

  const createProjectFromFiles = async (fileList: FileList) => {
    const files = Array.from(fileList);
    if (!files.length) return;
    const unsupported = files.find((file) => !file.type.startsWith('image/') && !file.type.startsWith('video/'));
    if (unsupported) {
      setError(`“${unsupported.name}” is not a supported photo or video file.`);
      return;
    }

    const firstMode: Mode = files[0].type.startsWith('image/') ? 'photo' : 'video';
    const suggestedTitle = files.length === 1 ? files[0].name.replace(/\\.[^.]+$/, '') : 'New media project';
    setBusy(true); setError('');
    let latestProject: LocalProject | null = null;
    try {
      latestProject = await localProjects.create(suggestedTitle || 'New media project');
      for (const file of files) {
        const kind: Mode = file.type.startsWith('image/') ? 'photo' : 'video';
        latestProject = await localProjects.importAsset(latestProject.id, file, kind, 'media');
      }
      setProjects((rows) => [latestProject!, ...rows.filter((row) => row.id !== latestProject!.id)]);
      setProject(latestProject);
      setMode(firstMode);
      setEnteredStudio(true);
      resetEditorUI();
      setProjectsOpen(false);
    } catch (cause) {
      if (latestProject) {
        setProjects((rows) => [latestProject!, ...rows.filter((row) => row.id !== latestProject!.id)]);
        setProject(latestProject);
        setMode(firstMode);
        setEnteredStudio(true);
        resetEditorUI();
      }
      setError(cause instanceof Error ? cause.message : 'Could not create a project from those files');
    } finally {
      setBusy(false);
    }
  };

  const openProject = async (id: string) => {
    setBusy(true); setError('');
    try { await refreshProjects(id); setEnteredStudio(true); resetEditorUI(); setProjectsOpen(false); setReferenceUrl(''); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not open project'); }
    finally { setBusy(false); }
  };

  const saveReferenceUrl = async () => {
    if (!project || !referenceUrl.trim()) {
      setError('Enter a reference URL first.');
      return;
    }
    let parsed: URL;
    try { parsed = new URL(referenceUrl.trim()); }
    catch { setError('Enter a valid http or https reference URL.'); return; }
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      setError('Only http and https reference links are supported.');
      return;
    }
    setBusy(true); setError('');
    try {
      const reference = {
        id: crypto.randomUUID(),
        url: parsed.toString(),
        media_kind: mode,
        saved_at: new Date().toISOString(),
      };
      const updated = await localProjects.update(project.id, { references: [...project.references, reference] });
      setProject(updated);
      setProjects((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setReferenceUrl('');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save reference link'); }
    finally { setBusy(false); }
  };

  const restoreViralizeSnapshot = async () => {
    if (!project || !viralizeResult) return;
    setBusy(true); setError('');
    try {
      const restored = await localProjects.restoreSnapshot(project.id, viralizeResult.snapshot_id);
      setProject(restored);
      setProjects((rows) => rows.map((row) => row.id === restored.id ? restored : row));
      setViralizeResult(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Snapshot restore failed'); }
    finally { setBusy(false); }
  };

  const applyManualPhoto = async () => {
    if (!project || !selectedPhotoSource) return;
    const operations: ManualEditOperation[] = [];
    if (manualPhotoExposure !== 0) operations.push({ operation: 'exposure', stops: manualPhotoExposure, rationale: 'User-selected manual exposure adjustment.', confidence: 'high' });
    if (manualPhotoContrast !== 1) operations.push({ operation: 'contrast', factor: manualPhotoContrast, rationale: 'User-selected manual contrast adjustment.', confidence: 'high' });
    if (manualPhotoSaturation !== 1) operations.push({ operation: 'saturation', factor: manualPhotoSaturation, rationale: 'User-selected manual saturation adjustment.', confidence: 'high' });
    if (manualPhotoSharpness !== 1) operations.push({ operation: 'sharpness', factor: manualPhotoSharpness, rationale: 'User-selected manual sharpness adjustment.', confidence: 'high' });
    if (manualPhotoCropZoom > 1.001) { const cropSize = 1 / manualPhotoCropZoom; const cropOffset = (1 - cropSize) / 2; operations.push({ operation: 'crop', left: cropOffset, top: cropOffset, right: 1 - cropOffset, bottom: 1 - cropOffset, rationale: 'User-selected centered crop zoom.', confidence: 'high' }); }
    if (manualPhotoRotation !== 0) operations.push({ operation: 'rotate', degrees: manualPhotoRotation, rationale: 'User-selected manual rotation.', confidence: 'high' });
    setBusy(true); setError(''); setManualPhotoResult(null); setViralizeResult(null);
    try {
      const result = await localProjects.applyManualPhoto(project.id, selectedPhotoSource.id, operations);
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      setProjects((rows) => rows.map((row) => row.id === refreshed.id ? refreshed : row));
      setManualPhotoResult(result);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Manual photo edit failed'); }
    finally { setBusy(false); }
  };

  const applyManualVideo = async () => {
    if (!project || !selectedVideoSource) return;
    const operations: ManualEditOperation[] = [];
    if (videoDurationSeconds > 0 && (manualVideoTrimStart > 0 || manualVideoTrimEnd < videoDurationSeconds - 0.05)) operations.push({ operation: 'trim', start_seconds: manualVideoTrimStart, end_seconds: manualVideoTrimEnd, rationale: 'User-selected manual video trim range.', confidence: 'high' });
    if (manualVideoCropZoom > 1.001) { const cropSize = 1 / manualVideoCropZoom; const cropOffset = (1 - cropSize) / 2; operations.push({ operation: 'crop', left: cropOffset, top: cropOffset, right: 1 - cropOffset, bottom: 1 - cropOffset, rationale: 'User-selected centered video crop zoom.', confidence: 'high' }); }
    if (manualVideoExposure !== 0) operations.push({ operation: 'exposure', stops: manualVideoExposure, rationale: 'User-selected manual video exposure adjustment.', confidence: 'high' });
    if (manualVideoContrast !== 1) operations.push({ operation: 'contrast', factor: manualVideoContrast, rationale: 'User-selected manual video contrast adjustment.', confidence: 'high' });
    if (manualVideoSaturation !== 1) operations.push({ operation: 'saturation', factor: manualVideoSaturation, rationale: 'User-selected manual video saturation adjustment.', confidence: 'high' });
    if (manualVideoSharpness !== 1) operations.push({ operation: 'sharpness', factor: manualVideoSharpness, rationale: 'User-selected manual video sharpness adjustment.', confidence: 'high' });
    if (manualVideoVolume !== 1) operations.push({ operation: 'audio_volume', volume_factor: manualVideoVolume, rationale: 'User-selected manual audio volume adjustment.', confidence: 'high' });
    if (manualVideoFadeOut > 0 && effectiveVideoDuration > 0) operations.push({ operation: 'audio_fade', fade_out_seconds: Math.min(manualVideoFadeOut, effectiveVideoDuration), rationale: 'User-selected manual audio fade-out.', confidence: 'high' });
    setBusy(true); setError(''); setManualVideoResult(null); setViralizeVideoResult(null);
    try {
      const result = await localProjects.applyManualVideo(project.id, selectedVideoSource.id, operations);
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      setProjects((rows) => rows.map((row) => row.id === refreshed.id ? refreshed : row));
      setManualVideoResult(result);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Manual video edit failed'); }
    finally { setBusy(false); }
  };

  const restoreManualPhotoSnapshot = async () => {
    if (!project || !manualPhotoResult) return;
    setBusy(true); setError('');
    try {
      const restored = await localProjects.restoreSnapshot(project.id, manualPhotoResult.snapshot_id);
      setProject(restored);
      setProjects((rows) => rows.map((row) => row.id === restored.id ? restored : row));
      setManualPhotoResult(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Manual photo snapshot restore failed'); }
    finally { setBusy(false); }
  };

  const restoreManualVideoSnapshot = async () => {
    if (!project || !manualVideoResult) return;
    setBusy(true); setError('');
    try {
      const restored = await localProjects.restoreSnapshot(project.id, manualVideoResult.snapshot_id);
      setProject(restored);
      setProjects((rows) => rows.map((row) => row.id === restored.id ? restored : row));
      setManualVideoResult(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Manual video snapshot restore failed'); }
    finally { setBusy(false); }
  };

  const restoreVideoViralizeSnapshot = async () => {
    if (!project || !viralizeVideoResult) return;
    setBusy(true); setError('');
    try {
      const restored = await localProjects.restoreSnapshot(project.id, viralizeVideoResult.snapshot_id);
      setProject(restored);
      setProjects((rows) => rows.map((row) => row.id === restored.id ? restored : row));
      setViralizeVideoResult(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Video snapshot restore failed'); }
    finally { setBusy(false); }
  };

  const viralizeVideo = async () => {
    if (!project || !selectedVideoSource || !selectedVideoReference) return;
    setBusy(true); setError(''); setViralizeVideoResult(null); setManualVideoResult(null);
    try {
      const result = await localProjects.viralizeVideo(project.id, selectedVideoSource.id, selectedVideoReference.id, viralizeVideoRemoteConsent);
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      setProjects((rows) => rows.map((row) => row.id === refreshed.id ? refreshed : row));
      setViralizeVideoResult(result);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'VIRALIZE video processing failed'); }
    finally { setBusy(false); setViralizeVideoRemoteConsent(false); }
  };

  const viralizePhoto = async () => {
    if (!project || !selectedPhotoSource || !selectedPhotoReference) return;
    setBusy(true); setError(''); setViralizeResult(null); setManualPhotoResult(null);
    try {
      const result = await localProjects.viralizePhoto(project.id, selectedPhotoSource.id, selectedPhotoReference.id, viralizeRemoteConsent);
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      setProjects((rows) => rows.map((row) => row.id === refreshed.id ? refreshed : row));
      setViralizeResult(result);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'VIRALIZE photo processing failed'); }
    finally { setBusy(false); setViralizeRemoteConsent(false); }
  };

  const analyzeReference = async (assetId: string) => {
    if (!project) return;
    setSelectedBlueprintAssetId(assetId);
    setAnalyzingReferenceId(assetId); setError('');
    try {
      await localProjects.analyzeReference(project.id, assetId, remoteAiConsent);
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      setProjects((rows) => rows.map((row) => row.id === refreshed.id ? refreshed : row));
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Reference analysis failed'); }
    finally { setAnalyzingReferenceId(null); setRemoteAiConsent(false); }
  };

  const sendAgentChat = async () => {
    if (!project || !agentChatMessage.trim()) return;
    const source = mode === 'photo' ? selectedPhotoSource : selectedVideoSource;
    if (!source) { setError(`Choose a ${mode} source asset before chatting with the agent.`); return; }
    if (!agentChatRemoteConsent) { setError('Agent chat sends source media and candidate frames to the selected remote AI provider. Explicit consent is required.'); return; }
    setBusy(true); setError(''); setAgentChatResult(null);
    try {
      const result = mode === 'photo'
        ? await localProjects.agentChatPhoto(project.id, source.id, agentChatMessage.trim(), agentChatRemoteConsent)
        : await localProjects.agentChatVideo(project.id, source.id, agentChatMessage.trim(), agentChatRemoteConsent);
      const refreshed = await localProjects.get(project.id);
      setProject(refreshed);
      setProjects((rows) => rows.map((row) => row.id === refreshed.id ? refreshed : row));
      setAgentChatResult(result);
      setAgentChatMessage('');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Editing agent chat failed'); }
    finally { setBusy(false); }
  };

  const restoreAgentChatSnapshot = async () => {
    if (!project || !agentChatResult) return;
    setBusy(true); setError('');
    try {
      const restored = await localProjects.restoreSnapshot(project.id, agentChatResult.snapshot_id);
      setProject(restored);
      setProjects((rows) => rows.map((row) => row.id === restored.id ? restored : row));
      setAgentChatResult(null);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Agent edit snapshot restore failed'); }
    finally { setBusy(false); }
  };

  const renameProject = async () => {
    if (!project) return;
    const name = prompt('Project name', project.title);
    if (!name?.trim() || name.trim() === project.title) return;
    setBusy(true); setError('');
    try {
      const updated = await localProjects.update(project.id, { title: name.trim() });
      setProject(updated);
      setProjects((rows) => rows.map((row) => row.id === updated.id ? updated : row));
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not rename project'); }
    finally { setBusy(false); }
  };

  const importFiles = async (list: FileList | null, category: 'media' | 'reference') => {
    if (!list?.length || !project) return;
    const selected = Array.from(list);
    setBusy(true); setError('');
    try {
      let current = project;
      for (const file of selected) {
        const kind: Mode = file.type.startsWith('video/') ? 'video' : file.type.startsWith('image/') ? 'photo' : mode;
        if (kind !== mode) {
          throw new Error(`“${file.name}” is a ${kind} file. Switch to the ${kind} studio to import it.`);
        }
        current = await localProjects.importAsset(current.id, file, kind, category);
      }
      setProject(current);
      setProjects((rows) => rows.map((row) => row.id === current.id ? current : row));
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Media import failed'); }
    finally { setBusy(false); }
  };

  const renameLibraryProject = async (target: LocalProject) => {
    const name = window.prompt('Rename project', target.title);
    if (name === null || !name.trim() || name.trim() === target.title) return;
    setBusy(true); setError('');
    try {
      const updated = await localProjects.update(target.id, { title: name.trim() });
      setProjects((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      if (project?.id === updated.id) setProject(updated);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not rename project');
    } finally {
      setBusy(false);
    }
  };

  const deleteLibraryProject = async (target: LocalProject) => {
    const confirmed = window.confirm(`Delete "${target.title}" and its locally stored project files? This cannot be undone.`);
    if (!confirmed) return;
    setBusy(true); setError('');
    try {
      await localProjects.delete(target.id);
      setProjects((rows) => rows.filter((row) => row.id !== target.id));
      if (project?.id === target.id) setProject(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not delete project');
    } finally {
      setBusy(false);
    }
  };

  const currentTitle = project?.title ?? (loading ? 'Loading project…' : 'No project');
  const analyzedReference = project?.references.find((item) => item.asset_id === selectedBlueprintAssetId && item.status === 'ready') ?? project?.references.find((item) => item.media_kind === mode && item.status === 'ready' && item.asset_id);
  const blueprintValues = analyzedReference?.blueprint as Record<string, unknown> | undefined;
  if (!enteredStudio) return <StudioHome
    projects={projects}
    loading={loading}
    error={error}
    busy={busy}
    onCreate={createProject}
    onOpen={openProject}
    onRename={renameLibraryProject}
    onDelete={deleteLibraryProject}
    onImportFiles={createProjectFromFiles}
  />;
  return <main className="studio-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Aperture size={19} strokeWidth={1.7}/></span><span>VILLIAN</span><span className="local-pill">LOCAL</span></div>
      <button className="new-project" onClick={createProject} disabled={busy}><Plus size={16}/> New project</button>
      <div className="side-label">WORKSPACE</div>
      <button className="side-item active"><Layers3 size={17}/> Studio</button>
      <button className={`side-item ${projectsOpen ? 'active' : ''}`} onClick={() => setProjectsOpen((open) => !open)}><FolderOpen size={17}/> Projects <span className="side-count">{projects.length}</span></button>
      {projectsOpen && <div className="project-list">{projects.length ? projects.map((row) => <button key={row.id} className={`project-list-item ${project?.id === row.id ? 'current' : ''}`} onClick={() => openProject(row.id)} disabled={busy}><span>{row.title}</span><small>{row.assets.length} assets</small></button>) : <small className="project-list-empty">No saved projects</small>}</div>}
      <div className="side-label">LIBRARY</div>
      <button className="side-item" onClick={() => {setMode('video');setViralizeResult(null);setManualPhotoResult(null);}}><Video size={17}/> Video assets</button>
      <button className="side-item" onClick={() => {setMode('photo');setViralizeVideoResult(null);setManualVideoResult(null);}}><ImageIcon size={17}/> Photo assets</button>
      <div className="sidebar-bottom"><button className="side-item" disabled><Settings2 size={17}/> Settings</button><div className="storage"><div className="storage-top"><span>Local workspace</span><span>On this device</span></div><div className="storage-track"><i/></div><small>Files stay on your system</small></div></div>
    </aside>
    <section className="main-area">
      <header className="topbar"><div className="crumb"><button className="back-library" onClick={()=>setEnteredStudio(false)}>VILLIAN <span>/</span> Projects</button><span>/</span> <strong>{currentTitle}</strong></div><div className="top-actions"><span className="privacy"><span/> Local storage enabled</span><button className="icon-button" aria-label="Settings" disabled><Settings2 size={17}/></button><div className="avatar">V</div></div></header>
      <div className="workspace">
        {error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => setError('')} aria-label="Dismiss"><X size={15}/></button></div>}
        {loading && <div className="loading-banner"><RefreshCw size={14}/> Loading local projects…</div>}
        <div className="workspace-project-head"><div><div className="eyebrow">PROJECT WORKSPACE <span>·</span> {mode === 'video' ? 'VIDEO' : 'PHOTO'}</div><h1>{currentTitle}</h1><p><i/> Local project · Original media preserved</p></div><button className="project-name" onClick={renameProject} disabled={!project || busy}><FolderOpen size={15}/> Rename project</button></div>
        <div className="mode-switch"><button className={mode==='video'?'selected':''} onClick={()=>{setMode('video');setWorkspaceView('prepare');setViralizeResult(null);setManualPhotoResult(null);}}><Clapperboard size={16}/> Video studio</button><button className={mode==='photo'?'selected':''} onClick={()=>{setMode('photo');setWorkspaceView('prepare');setViralizeVideoResult(null);setManualVideoResult(null);}}><ImageIcon size={16}/> Photo studio</button><span className="mode-note">Shared blueprint engine · media-specific tools</span></div>
        <nav className="editor-stage-nav" aria-label="Project workflow">
          <button type="button" className={workspaceView === 'prepare' ? 'selected' : ''} aria-pressed={workspaceView === 'prepare'} onClick={() => setWorkspaceView('prepare')}><span>01</span><strong>Prepare</strong><small>Media &amp; references</small></button>
          <button type="button" className={workspaceView === 'edit' ? 'selected' : ''} aria-pressed={workspaceView === 'edit'} onClick={() => setWorkspaceView('edit')}><span>02</span><strong>Edit</strong><small>VIRALIZE &amp; adjustments</small></button>
          {mode === 'video' && <button type="button" className={workspaceView === 'timeline' ? 'selected' : ''} aria-pressed={workspaceView === 'timeline'} onClick={() => setWorkspaceView('timeline')}><span>03</span><strong>Timeline</strong><small>Arrange your clips</small></button>}
          <button type="button" className={workspaceView === 'generate' ? 'selected' : ''} aria-pressed={workspaceView === 'generate'} onClick={() => setWorkspaceView('generate')}><span>{mode === 'video' ? '04' : '03'}</span><strong>Generate</strong><small>Make new visuals</small></button>
          <button type="button" className={workspaceView === 'agent' ? 'selected' : ''} aria-pressed={workspaceView === 'agent'} onClick={() => setWorkspaceView('agent')}><span>{mode === 'video' ? '05' : '04'}</span><strong>Agent</strong><small>Direct a precise edit</small></button>
        </nav>
        <div className="studio-grid editor-stage-grid editor-prepare-grid" hidden={workspaceView !== 'prepare'}>
<section className="panel reference-panel"><div className="panel-heading"><div><span className="step">01</span><h2>Reference</h2></div><span className="tag">STYLE SOURCE</span></div><p className="panel-desc">Add a {mode==='video'?'viral video':'viral photo'} to extract its creative blueprint.</p>
            <div className="reference-drop"><div className="drop-icon"><Sparkles size={21}/></div><strong>Bring in your reference</strong><span>Paste a supported link or import a local file</span><div className="reference-input"><input value={referenceUrl} onChange={(e)=>setReferenceUrl(e.target.value)} placeholder="Paste reference URL…" disabled={busy}/><button title="Save reference link" onClick={()=>{void saveReferenceUrl();}} disabled={busy || !referenceUrl.trim()}><WandSparkles size={16}/></button></div>
              <label className="outline-button"><Upload size={15}/> Import reference<input type="file" accept={mode==='video'?'video/*':'image/*'} hidden onChange={(e)=>{void importFiles(e.target.files,'reference');e.currentTarget.value='';}} disabled={busy}/></label>
              {remoteVisionConfigured && <label className="reference-saved"><input type="checkbox" checked={remoteAiConsent} onChange={(e)=>setRemoteAiConsent(e.target.checked)} /> I consent to sending this reference media (photo or sampled video frames) to {remoteAiProvider.toUpperCase()} for AI visual analysis. This is optional; without consent, only local measurements run.</label>}
              {(referenceAssets.length + (project?.references.filter((item) => item.media_kind === mode && !item.asset_id).length ?? 0)) > 0 && <div className="reference-saved">{referenceAssets.length + (project?.references.filter((item) => item.media_kind === mode && !item.asset_id).length ?? 0)} reference item(s) saved to this project</div>}
              {referenceAssets.map((asset) => { const saved = project?.references.find((item) => item.asset_id === asset.id && item.status === 'ready'); return <div className="asset-row" key={asset.id}><span className="asset-icon">{mode==='video'?<Video size={16}/>:<ImageIcon size={16}/>}</span><span className="asset-name">{asset.original_name}<small>{saved ? 'Blueprint analyzed and saved locally' : 'Local reference · analysis pending'}</small></span><button className="asset-open" onClick={() => { void analyzeReference(asset.id); }} disabled={busy || analyzingReferenceId !== null}>{analyzingReferenceId === asset.id ? 'Analyzing…' : saved ? 'Re-analyze' : 'Analyze'}</button></div>; })}
            </div><div className="panel-foot"><span className="dot-lime"/> Blueprint covers composition, lens look, focus, lighting, color, quality{mode==='video'?', pacing, cuts and audio':''}.</div>
          </section>
          
<section className="panel media-panel"><div className="panel-heading"><div><span className="step">02</span><h2>Your media</h2></div><span className="tag">SOURCE ASSETS</span></div><p className="panel-desc">Import the {mode==='video'?'footage':'photos'} you want to transform.</p>
            <label className="media-drop"><div className="upload-orb"><Upload size={20}/></div><strong>{busy?'Importing to project…':'Drop files here or browse'}</strong><span>{mode==='video'?'MP4, MOV, WebM':'JPG, PNG, WebP, TIFF'} · Originals preserved</span><input type="file" accept={mode==='video'?'video/*':'image/*'} multiple onChange={(e)=>{void importFiles(e.target.files,'media');e.currentTarget.value='';}} disabled={busy || !project}/></label>
            <div className="asset-list">{visibleAssets.length===0?<div className="empty-assets"><span>No {mode} media imported yet</span><span>Imports are saved inside this project</span></div>:visibleAssets.map((asset)=><div className="asset-row" key={asset.id}><span className="asset-icon">{mode==='video'?<Video size={16}/>:<ImageIcon size={16}/>}</span><span className="asset-name">{asset.original_name}<small>{prettySize(asset.size_bytes)} · stored locally</small></span><a className="asset-open" href={localProjects.assetUrl(project!.id,asset.id)} target="_blank" rel="noreferrer">Open</a></div>)}</div>{mode === 'photo' && selectedPhotoSource && project && <div className="media-preview"><img src={localProjects.assetUrl(project.id,selectedPhotoSource.id)} alt={selectedPhotoSource.original_name}/><small>Selected source photo · original</small></div>}{mode === 'video' && selectedVideoSource && project && <div className="media-preview"><video ref={sourceVideoRef} controls preload="metadata" src={localProjects.assetUrl(project.id,selectedVideoSource.id)} onTimeUpdate={(e)=>setSourcePlayhead(e.currentTarget.currentTime)} onLoadedMetadata={(e)=>{setSourcePlayhead(0);setManualVideoTrimEnd(e.currentTarget.duration || 0);}} /><small>Selected source video · original</small><div className="timeline-mvp"><div className="timeline-head"><strong>SOURCE TIMELINE</strong><span>{manualVideoTrimStart.toFixed(2)}s — {manualVideoTrimEnd.toFixed(2)}s / {videoDurationSeconds.toFixed(2)}s</span></div><button type="button" className="timeline-track" aria-label="Seek source video timeline" onClick={(e)=>{const rect=e.currentTarget.getBoundingClientRect();const fraction=Math.max(0,Math.min(1,(e.clientX-rect.left)/Math.max(rect.width,1)));const time=fraction*videoDurationSeconds;if(sourceVideoRef.current)sourceVideoRef.current.currentTime=time;setSourcePlayhead(time);}} disabled={!videoDurationSeconds}><span className="timeline-selected" style={{left:`${videoDurationSeconds ? manualVideoTrimStart/videoDurationSeconds*100 : 0}%`,width:`${videoDurationSeconds ? Math.max(0,(manualVideoTrimEnd-manualVideoTrimStart)/videoDurationSeconds*100) : 0}%`}}/><span className="timeline-playhead" style={{left:`${videoDurationSeconds ? sourcePlayhead/videoDurationSeconds*100 : 0}%`}}/></button><div className="timeline-scale"><span>00:00</span><span>{(videoDurationSeconds/2).toFixed(1)}s</span><span>{videoDurationSeconds.toFixed(2)}s</span></div><small>Click the track to seek. Trim handles are controlled below; applying edits renders the selected range.</small></div></div>}
          </section>
          
<section className="panel blueprint-panel"><div className="panel-heading"><div><span className="step">03</span><h2>Creative blueprint</h2></div><span className="tag muted-tag">{blueprintValues ? "BLUEPRINT READY" : "AWAITING ANALYSIS"}</span></div>{blueprintValues ? <div className="asset-list"><strong>Reference creative blueprint</strong>{Object.entries(blueprintValues).filter(([key, value]) => !['kind', 'limitations'].includes(key) && value !== null && value !== undefined && value !== '').map(([key, value]) => <div className="asset-row" key={key}><span className="asset-name">{key.replaceAll('_', ' ')}<small>{String(value)}</small></span></div>)}<small>Confidence: {String(blueprintValues.confidence ?? 'low')}. {String(analyzedReference?.provider ?? 'local-measurements').endsWith('-vision') ? `AI visual interpretation completed via ${remoteAiProvider.toUpperCase()}.` : 'Only local objective measurements were used.'}</small>{Array.isArray(blueprintValues.limitations) && blueprintValues.limitations.map((item, index) => <small key={index}>{String(item)}</small>)}</div> : <div className="blueprint-empty"><div className="blueprint-graphic"><div className="graphic-ring ring-one"/><div className="graphic-ring ring-two"/><div className="graphic-center"><WandSparkles size={25}/></div></div><strong>Your blueprint takes shape here</strong><span>Import a local reference file and select Analyze. Local measurements run by default; optional consented AI vision can interpret visual style when configured.</span></div>}</section>
          
{mode === 'video' && selectedVideoReference && <section className="panel blueprint-panel requirements-panel">
            <div className="panel-heading"><div><span className="step">04</span><h2>What your video needs</h2></div><span className="tag muted-tag">{requirementsLoading || (!requirementsError && (referenceRequirements?.referenceId !== selectedVideoReference.id || referenceRequirements?.sourceAssetId !== (selectedVideoSource?.id ?? null) || referenceRequirements?.remoteAiConsent !== effectivePreflightConsent)) ? 'UPDATING' : requirementsError ? 'UNAVAILABLE' : 'GUIDANCE'}</span></div>
            <p className="panel-desc">Reference-informed expectations before VIRALIZE. This is flexible guidance, not a rigid gate.</p>
            {videoGenerationCapabilities && <small className="generation-status">Shot generation: {videoGenerationCapabilities.configured ? videoGenerationCapabilities.display_name + ' available' : videoGenerationCapabilities.display_name + ' placeholder — no generated footage yet.'} {videoGenerationCapabilities.notes.join(' ')}</small>}
            {(requirementsLoading || (!requirementsError && (referenceRequirements?.referenceId !== selectedVideoReference.id || referenceRequirements?.sourceAssetId !== (selectedVideoSource?.id ?? null) || referenceRequirements?.remoteAiConsent !== effectivePreflightConsent))) && <small>Checking the selected reference and source footage…</small>}
            {requirementsError && <small>Requirements unavailable: {requirementsError}</small>}
            {viralizeVideoRemoteConsent && !selectedVideoSource && <small>Select a source video to run consented AI semantic compatibility analysis.</small>}
            {referenceRequirements?.referenceId === selectedVideoReference.id && referenceRequirements.sourceAssetId === (selectedVideoSource?.id ?? null) && referenceRequirements.remoteAiConsent === effectivePreflightConsent && <div className="asset-list">
              {referenceRequirements.result.requirements.map((item) => <div className="asset-row requirement-row" key={item.key}>
                <span className="asset-name"><strong>{item.title}</strong><small>{item.expectation}</small><small>{item.rationale}</small>
                  {item.source_observation && <small>Selected source: {item.source_observation}</small>}
                  <small>{item.source_status.replaceAll('_', ' ')} · confidence {item.confidence}</small>
                  {item.villian_can.length > 0 && <small>Villian can: {item.villian_can.join('; ')}</small>}
                  {item.user_may_need.length > 0 && <small>You may need: {item.user_may_need.join('; ')}</small>}
                </span><span className="tag muted-tag">{item.tier.toUpperCase()}</span>
              </div>)}
              {referenceRequirements.result.preflight && <div className="asset-list">
                <strong>Preflight: {referenceRequirements.result.preflight.decision.replaceAll('_', ' ')}</strong>
                <small>Confidence: {referenceRequirements.result.preflight.confidence} · This evaluates measurable feasibility, not semantic creative similarity.</small>
                {referenceRequirements.result.preflight.limitations.map((item) => <div className="asset-row" key={item.key}><span className="asset-name"><strong>{item.title}</strong><small>{item.detail}</small><small>Suggested remedy: {item.remedy}</small></span><span className="tag muted-tag">{item.severity.replaceAll('_', ' ')}</span></div>)}
                {referenceRequirements.result.preflight.semantic_review && <div className="asset-list">
                  <strong>AI semantic comparison: {referenceRequirements.result.preflight.semantic_review.compatibility.replaceAll('_', ' ')}</strong>
                  <small>Confidence: {referenceRequirements.result.preflight.semantic_review.confidence} · {referenceRequirements.result.preflight.semantic_review.summary}</small>
                  {referenceRequirements.result.preflight.semantic_review.creative_objective_match !== null && <small>Creative objective match: {referenceRequirements.result.preflight.semantic_review.creative_objective_match ? 'yes' : 'no'}</small>}
                  {referenceRequirements.result.preflight.semantic_review.scene_setting_is_essential && <small>Scene setting is considered essential. Match: {referenceRequirements.result.preflight.semantic_review.scene_setting_match === null ? 'not determined' : referenceRequirements.result.preflight.semantic_review.scene_setting_match ? 'yes' : 'no'}</small>}
                  {referenceRequirements.result.preflight.semantic_review.content_beat_coverage !== null && <small>Estimated reference beat coverage: {Math.round(referenceRequirements.result.preflight.semantic_review.content_beat_coverage * 100)}%</small>}
                  {referenceRequirements.result.preflight.semantic_review.missing_essential_elements.map((item) => <small key={item}>Missing essential element: {item}</small>)}
                  {referenceRequirements.result.preflight.semantic_review.adaptation_recommendations.map((item) => <small key={item}>AI recommendation: {item}</small>)}
                  {referenceRequirements.result.preflight.semantic_review.soft_stop_reason && <small>Soft-stop reason: {referenceRequirements.result.preflight.semantic_review.soft_stop_reason}</small>}
                </div>}
                {referenceRequirements.result.preflight.adaptation_actions.map((item) => <small key={item}>Adaptation: {item}</small>)}
                {referenceRequirements.result.preflight.unknown_dimensions.map((item) => <small key={item.key}>{item.key.replaceAll('_', ' ')}: {item.status} — {item.detail}</small>)}
                <small>{referenceRequirements.result.preflight.notice}</small>
              </div>}
              <small>{referenceRequirements.result.notice}</small>
            </div>}
          </section>}
          
        </div>
        <div className="studio-grid" id="workspace-create" aria-label="Create stage" hidden={workspaceView !== 'create'}>
<section className="panel blueprint-panel"><div className="panel-heading"><div><span className="step">03</span><h2>Creative blueprint</h2></div><span className="tag muted-tag">{blueprintValues ? "BLUEPRINT READY" : "AWAITING ANALYSIS"}</span></div>{blueprintValues ? <div className="asset-list"><strong>Reference creative blueprint</strong>{Object.entries(blueprintValues).filter(([key, value]) => !['kind', 'limitations'].includes(key) && value !== null && value !== undefined && value !== '').map(([key, value]) => <div className="asset-row" key={key}><span className="asset-name">{key.replaceAll('_', ' ')}<small>{String(value)}</small></span></div>)}<small>Confidence: {String(blueprintValues.confidence ?? 'low')}. {String(analyzedReference?.provider ?? 'local-measurements').endsWith('-vision') ? `AI visual interpretation completed via ${remoteAiProvider.toUpperCase()}.` : 'Only local objective measurements were used.'}</small>{Array.isArray(blueprintValues.limitations) && blueprintValues.limitations.map((item, index) => <small key={index}>{String(item)}</small>)}</div> : <div className="blueprint-empty"><div className="blueprint-graphic"><div className="graphic-ring ring-one"/><div className="graphic-ring ring-two"/><div className="graphic-center"><WandSparkles size={25}/></div></div><strong>Your blueprint takes shape here</strong><span>Import a local reference file and select Analyze. Local measurements run by default; optional consented AI vision can interpret visual style when configured.</span></div>}</section>
          
{mode === 'video' && selectedVideoReference && <section className="panel blueprint-panel requirements-panel">
            <div className="panel-heading"><div><span className="step">04</span><h2>What your video needs</h2></div><span className="tag muted-tag">{requirementsLoading || (!requirementsError && (referenceRequirements?.referenceId !== selectedVideoReference.id || referenceRequirements?.sourceAssetId !== (selectedVideoSource?.id ?? null) || referenceRequirements?.remoteAiConsent !== effectivePreflightConsent)) ? 'UPDATING' : requirementsError ? 'UNAVAILABLE' : 'GUIDANCE'}</span></div>
            <p className="panel-desc">Reference-informed expectations before VIRALIZE. This is flexible guidance, not a rigid gate.</p>
            {videoGenerationCapabilities && <small className="generation-status">Shot generation: {videoGenerationCapabilities.configured ? videoGenerationCapabilities.display_name + ' available' : videoGenerationCapabilities.display_name + ' placeholder — no generated footage yet.'} {videoGenerationCapabilities.notes.join(' ')}</small>}
            {(requirementsLoading || (!requirementsError && (referenceRequirements?.referenceId !== selectedVideoReference.id || referenceRequirements?.sourceAssetId !== (selectedVideoSource?.id ?? null) || referenceRequirements?.remoteAiConsent !== effectivePreflightConsent))) && <small>Checking the selected reference and source footage…</small>}
            {requirementsError && <small>Requirements unavailable: {requirementsError}</small>}
            {viralizeVideoRemoteConsent && !selectedVideoSource && <small>Select a source video to run consented AI semantic compatibility analysis.</small>}
            {referenceRequirements?.referenceId === selectedVideoReference.id && referenceRequirements.sourceAssetId === (selectedVideoSource?.id ?? null) && referenceRequirements.remoteAiConsent === effectivePreflightConsent && <div className="asset-list">
              {referenceRequirements.result.requirements.map((item) => <div className="asset-row requirement-row" key={item.key}>
                <span className="asset-name"><strong>{item.title}</strong><small>{item.expectation}</small><small>{item.rationale}</small>
                  {item.source_observation && <small>Selected source: {item.source_observation}</small>}
                  <small>{item.source_status.replaceAll('_', ' ')} · confidence {item.confidence}</small>
                  {item.villian_can.length > 0 && <small>Villian can: {item.villian_can.join('; ')}</small>}
                  {item.user_may_need.length > 0 && <small>You may need: {item.user_may_need.join('; ')}</small>}
                </span><span className="tag muted-tag">{item.tier.toUpperCase()}</span>
              </div>)}
              {referenceRequirements.result.preflight && <div className="asset-list">
                <strong>Preflight: {referenceRequirements.result.preflight.decision.replaceAll('_', ' ')}</strong>
                <small>Confidence: {referenceRequirements.result.preflight.confidence} · This evaluates measurable feasibility, not semantic creative similarity.</small>
                {referenceRequirements.result.preflight.limitations.map((item) => <div className="asset-row" key={item.key}><span className="asset-name"><strong>{item.title}</strong><small>{item.detail}</small><small>Suggested remedy: {item.remedy}</small></span><span className="tag muted-tag">{item.severity.replaceAll('_', ' ')}</span></div>)}
                {referenceRequirements.result.preflight.semantic_review && <div className="asset-list">
                  <strong>AI semantic comparison: {referenceRequirements.result.preflight.semantic_review.compatibility.replaceAll('_', ' ')}</strong>
                  <small>Confidence: {referenceRequirements.result.preflight.semantic_review.confidence} · {referenceRequirements.result.preflight.semantic_review.summary}</small>
                  {referenceRequirements.result.preflight.semantic_review.creative_objective_match !== null && <small>Creative objective match: {referenceRequirements.result.preflight.semantic_review.creative_objective_match ? 'yes' : 'no'}</small>}
                  {referenceRequirements.result.preflight.semantic_review.scene_setting_is_essential && <small>Scene setting is considered essential. Match: {referenceRequirements.result.preflight.semantic_review.scene_setting_match === null ? 'not determined' : referenceRequirements.result.preflight.semantic_review.scene_setting_match ? 'yes' : 'no'}</small>}
                  {referenceRequirements.result.preflight.semantic_review.content_beat_coverage !== null && <small>Estimated reference beat coverage: {Math.round(referenceRequirements.result.preflight.semantic_review.content_beat_coverage * 100)}%</small>}
                  {referenceRequirements.result.preflight.semantic_review.missing_essential_elements.map((item) => <small key={item}>Missing essential element: {item}</small>)}
                  {referenceRequirements.result.preflight.semantic_review.adaptation_recommendations.map((item) => <small key={item}>AI recommendation: {item}</small>)}
                  {referenceRequirements.result.preflight.semantic_review.soft_stop_reason && <small>Soft-stop reason: {referenceRequirements.result.preflight.semantic_review.soft_stop_reason}</small>}
                </div>}
                {referenceRequirements.result.preflight.adaptation_actions.map((item) => <small key={item}>Adaptation: {item}</small>)}
                {referenceRequirements.result.preflight.unknown_dimensions.map((item) => <small key={item.key}>{item.key.replaceAll('_', ' ')}: {item.status} — {item.detail}</small>)}
                <small>{referenceRequirements.result.preflight.notice}</small>
              </div>}
              <small>{referenceRequirements.result.notice}</small>
            </div>}
          </section>}
          
        </div>
        <div className="studio-grid" id="workspace-create" aria-label="Create stage" hidden={workspaceView !== 'create'}>
{mode === 'photo' && project && <ImageGenerationPanel key={project.id} project={project} configured={xaiImageGenerationConfigured} onProjectUpdated={setProject} onGeneratedAsset={setSelectedPhotoSourceId} />}
          

        </div>
        <div className="studio-grid editor-stage-grid editor-edit-grid" hidden={workspaceView !== 'edit'}>
{((mode === 'photo' && selectedPhotoSource) || (mode === 'video' && selectedVideoSource)) && <section className="panel manual-panel">
            <div className="panel-heading"><div><span className="step">05</span><h2>Manual edit controls</h2></div><span className="tag muted-tag">LOCAL ADJUSTMENTS</span></div>
            <p className="panel-desc">Adjust the media yourself before or after VIRALIZE. Each apply replaces the current manual plan from a stable source/VIRALIZE base and saves a recovery snapshot, so slider changes do not stack.</p>
            {mode === 'photo' && <div className="manual-controls">
              <label className="manual-slider"><span>Exposure <b>{manualPhotoExposure.toFixed(2)} stops</b></span><input type="range" min="-1" max="1" step="0.05" value={manualPhotoExposure} onChange={(e)=>setManualPhotoExposure(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Contrast <b>{manualPhotoContrast.toFixed(2)}×</b></span><input type="range" min="0.5" max="1.6" step="0.05" value={manualPhotoContrast} onChange={(e)=>setManualPhotoContrast(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Saturation <b>{manualPhotoSaturation.toFixed(2)}×</b></span><input type="range" min="0.5" max="1.6" step="0.05" value={manualPhotoSaturation} onChange={(e)=>setManualPhotoSaturation(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Sharpness <b>{manualPhotoSharpness.toFixed(2)}×</b></span><input type="range" min="0.5" max="1.6" step="0.05" value={manualPhotoSharpness} onChange={(e)=>setManualPhotoSharpness(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Center crop zoom <b>{manualPhotoCropZoom.toFixed(2)}×</b></span><input type="range" min="1" max="2" step="0.05" value={manualPhotoCropZoom} onChange={(e)=>setManualPhotoCropZoom(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Rotation <b>{manualPhotoRotation.toFixed(1)}°</b></span><input type="range" min="-15" max="15" step="0.5" value={manualPhotoRotation} onChange={(e)=>setManualPhotoRotation(Number(e.target.value))} disabled={busy}/></label>
              <div className="manual-actions"><button className="asset-open" onClick={()=>{setManualPhotoExposure(0);setManualPhotoContrast(1);setManualPhotoSaturation(1);setManualPhotoSharpness(1);setManualPhotoCropZoom(1);setManualPhotoRotation(0);}} disabled={busy}>Reset controls</button><button className="viralize-button" onClick={()=>{void applyManualPhoto();}} disabled={busy || !selectedPhotoSource}>Apply manual photo adjustments</button></div>
              {manualPhotoResult && <div className="asset-list"><strong>{manualPhotoResult.message}</strong><small>Recovery snapshot saved ({manualPhotoResult.snapshot_id.slice(0,8)}…)</small><div className="media-preview"><img src={localProjects.renderUrl(project!.id,manualPhotoResult.run_id)} alt="Manual photo edit result"/><small>Manual edit preview</small></div><a className="asset-open" href={localProjects.renderUrl(project!.id,manualPhotoResult.run_id)} target="_blank" rel="noreferrer">Open manual photo result</a><button className="asset-open" onClick={()=>{void restoreManualPhotoSnapshot();}} disabled={busy}>Restore previous edit state</button></div>}
            </div>}
            {mode === 'video' && <div className="manual-controls">
              <label className="manual-slider"><span>Exposure <b>{manualVideoExposure.toFixed(2)} stops</b></span><input type="range" min="-1" max="1" step="0.05" value={manualVideoExposure} onChange={(e)=>setManualVideoExposure(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Contrast <b>{manualVideoContrast.toFixed(2)}×</b></span><input type="range" min="0.5" max="1.6" step="0.05" value={manualVideoContrast} onChange={(e)=>setManualVideoContrast(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Saturation <b>{manualVideoSaturation.toFixed(2)}×</b></span><input type="range" min="0.5" max="1.6" step="0.05" value={manualVideoSaturation} onChange={(e)=>setManualVideoSaturation(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Sharpness <b>{manualVideoSharpness.toFixed(2)}×</b></span><input type="range" min="0.5" max="1.6" step="0.05" value={manualVideoSharpness} onChange={(e)=>setManualVideoSharpness(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Center crop zoom <b>{manualVideoCropZoom.toFixed(2)}×</b></span><input type="range" min="1" max="2" step="0.05" value={manualVideoCropZoom} onChange={(e)=>setManualVideoCropZoom(Number(e.target.value))} disabled={busy}/></label>
              <label className="manual-slider"><span>Trim start <b>{manualVideoTrimStart.toFixed(2)} s</b></span><input type="range" min="0" max={Math.max(0,videoDurationSeconds-0.1)} step="0.1" value={manualVideoTrimStart} onChange={(e)=>{const next=Number(e.target.value);setManualVideoTrimStart(next);setManualVideoTrimEnd((current)=>Math.max(current,next+0.1));}} disabled={busy || !videoProfile || videoDurationSeconds<0.1}/></label>
              <label className="manual-slider"><span>Trim end <b>{manualVideoTrimEnd.toFixed(2)} s / {videoDurationSeconds.toFixed(2)} s</b></span><input type="range" min={manualVideoTrimStart+0.1} max={videoDurationSeconds} step="0.1" value={manualVideoTrimEnd} onChange={(e)=>setManualVideoTrimEnd(Number(e.target.value))} disabled={busy || !videoProfile || videoDurationSeconds<0.1}/></label>
              <label className="manual-slider"><span>Audio volume <b>{manualVideoVolume.toFixed(2)}×</b></span><input type="range" min="0" max="2" step="0.05" value={manualVideoVolume} onChange={(e)=>setManualVideoVolume(Number(e.target.value))} disabled={busy || !videoProfile || videoProfile?.audio_present === false}/></label>
              <label className="manual-slider"><span>Audio fade-out <b>{manualVideoFadeOut.toFixed(2)} s</b></span><input type="range" min="0" step="0.25" value={manualVideoFadeOut} onChange={(e)=>setManualVideoFadeOut(Number(e.target.value))} disabled={busy || !videoProfile || videoProfile?.audio_present === false || effectiveVideoDuration <= 0} max={Math.min(5,effectiveVideoDuration)}/></label>
              <div className="manual-actions"><button className="asset-open" onClick={()=>{setManualVideoExposure(0);setManualVideoContrast(1);setManualVideoSaturation(1);setManualVideoSharpness(1);setManualVideoCropZoom(1);setManualVideoVolume(1);setManualVideoFadeOut(0);setManualVideoTrimStart(0);setManualVideoTrimEnd(videoDurationSeconds);}} disabled={busy}>Reset controls</button><button className="viralize-button" onClick={()=>{void applyManualVideo();}} disabled={busy || !selectedVideoSource || !videoProfile}>Apply manual video adjustments</button></div>
              {manualVideoResult && <div className="asset-list"><strong>{manualVideoResult.message}</strong><small>Recovery snapshot saved ({manualVideoResult.snapshot_id.slice(0,8)}…)</small><div className="media-preview"><video controls preload="metadata" src={localProjects.renderUrl(project!.id,manualVideoResult.run_id)}/><small>Manual video edit preview</small></div><a className="asset-open" href={localProjects.renderUrl(project!.id,manualVideoResult.run_id)} target="_blank" rel="noreferrer">Open manual video result</a><button className="asset-open" onClick={()=>{void restoreManualVideoSnapshot();}} disabled={busy}>Restore previous edit state</button></div>}
            </div>}
          </section>}
          
<section className="panel viralize-panel">
            <div className="viralize-content"><div className="viralize-icon"><Sparkles size={20}/></div><div><h2>{mode === 'photo' ? 'VIRALIZE Photo' : 'VIRALIZE Video'}</h2><p>{mode === 'photo' ? 'Run a restrained creative plan against your original photo. A recovery snapshot is saved before the edit state changes.' : 'Run the video creative planner and FFmpeg editing engine against your source and reference. The original video remains untouched.'}</p></div></div>
            {mode === 'photo' && <div className="asset-list">
              <label className="asset-name">Source photo<select value={selectedPhotoSource?.id ?? ''} onChange={(e)=>{setSelectedPhotoSourceId(e.target.value || null);setManualPhotoExposure(0);setManualPhotoContrast(1);setManualPhotoSaturation(1);setManualPhotoSharpness(1);setManualPhotoCropZoom(1);setManualPhotoRotation(0);setManualPhotoResult(null);setViralizeResult(null);}} disabled={busy}><option value="">Choose source photo</option>{photoSourceAssets.map((asset)=><option key={asset.id} value={asset.id}>{asset.original_name}</option>)}</select></label>
              <label className="asset-name">Analyzed reference<select value={selectedPhotoReference?.id ?? ''} onChange={(e)=>{setSelectedPhotoReferenceId(e.target.value || null);setViralizeResult(null);}} disabled={busy}><option value="">Choose analyzed reference</option>{photoReferenceAssets.map((asset)=><option key={asset.id} value={asset.id}>{asset.original_name}</option>)}</select></label>
              {remoteVisionConfigured && <label className="reference-saved"><input type="checkbox" checked={viralizeRemoteConsent} onChange={(e)=>setViralizeRemoteConsent(e.target.checked)} /> I consent to sending my source photo, saved blueprint, and candidate edit to {remoteAiProvider.toUpperCase()} for creative planning and quality review. If the plan requires a content-aware edit, the source/intermediate photo will also be sent to the {imageEditProvider.toUpperCase()} image-edit API. Local deterministic planning is available without consent.</label>}
            </div>}
            {mode === 'video' && <div className="asset-list">
              <label className="asset-name">Source video<select value={selectedVideoSource?.id ?? ''} onChange={(e)=>{setSelectedVideoSourceId(e.target.value || null);setManualVideoExposure(0);setManualVideoContrast(1);setManualVideoSaturation(1);setManualVideoSharpness(1);setManualVideoCropZoom(1);setManualVideoVolume(1);setManualVideoFadeOut(0);setManualVideoTrimStart(0);setManualVideoTrimEnd(0);setVideoProfile(null);setManualVideoResult(null);setViralizeVideoResult(null);}} disabled={busy}><option value="">Choose source video</option>{videoSourceAssets.map((asset)=><option key={asset.id} value={asset.id}>{asset.original_name}</option>)}</select></label>
              <label className="asset-name">Analyzed reference<select value={selectedVideoReference?.id ?? ''} onChange={(e)=>{setSelectedVideoReferenceId(e.target.value || null);setViralizeVideoResult(null);}} disabled={busy}><option value="">Choose analyzed reference</option>{videoReferenceAssets.map((asset)=><option key={asset.id} value={asset.id}>{asset.original_name}</option>)}</select></label>
              {remoteVisionConfigured && <label className="reference-saved"><input type="checkbox" checked={viralizeVideoRemoteConsent} onChange={(e)=>setViralizeVideoRemoteConsent(e.target.checked)} /> I consent to sending sampled source and output video frames plus the reference/source blueprints and edit plan to {remoteAiProvider.toUpperCase()} for planning, quality review, and semantic compatibility preflight. Audio content stays local; current QC checks whether an audio stream remains, not its sound quality. Local metadata-driven planning is available without consent.</label>}
            </div>}
            <button className="viralize-button" onClick={()=>{void (mode === 'photo' ? viralizePhoto() : viralizeVideo());}} disabled={busy || (mode === 'photo' ? !selectedPhotoSource || !selectedPhotoReference : !selectedVideoSource || !selectedVideoReference || (referenceRequirements?.referenceId === selectedVideoReference?.id && referenceRequirements.sourceAssetId === (selectedVideoSource?.id ?? null) && referenceRequirements.remoteAiConsent === effectivePreflightConsent && referenceRequirements.result.preflight?.decision === 'soft_stop'))}><WandSparkles size={17}/> {busy ? 'VIRALIZING…' : mode === 'photo' ? 'VIRALIZE PHOTO' : 'VIRALIZE VIDEO'} <span>→</span></button>
            {mode === 'photo' && viralizeResult && <div className="asset-list"><strong>{viralizeResult.plan.summary}</strong><small>Planner: {viralizeResult.plan.provider} · Recovery snapshot saved ({viralizeResult.snapshot_id.slice(0,8)}…)</small>{viralizeResult.plan.operations.map((operation,index)=><div className="asset-row" key={index}><span className="asset-name">{operation.operation}<small>{operation.rationale}</small></span></div>)}<small>{viralizeResult.message}</small>{viralizeResult.quality_review && <div className="asset-list"><strong>AI quality review: {viralizeResult.quality_review.passed ? 'Passed' : 'Rejected candidate'}</strong><small>{viralizeResult.quality_review.summary}</small><small>Realism: {viralizeResult.quality_review.realism_score.toFixed(2)} · Plan adherence: {viralizeResult.quality_review.plan_adherence_score.toFixed(2)} · Identity preserved: {viralizeResult.quality_review.identity_preserved === null ? 'Not assessed' : viralizeResult.quality_review.identity_preserved ? 'Yes' : 'No'}</small>{viralizeResult.quality_review.artifact_flags.map((flag,index)=><small key={index}>QC flag: {flag}</small>)}</div>}{viralizeResult.quality_checks.generative_edit_used && <small>Generative edit model: {String(viralizeResult.quality_checks.image_edit_model ?? 'configured image model')}</small>}<small>Output: {String(viralizeResult.quality_checks.output_resolution ?? 'processed photo')}</small><div className="media-preview"><img src={localProjects.renderUrl(project!.id,viralizeResult.run_id)} alt="VIRALIZE photo result"/><small>Generated edit preview</small></div><a className="asset-open" href={localProjects.renderUrl(project!.id,viralizeResult.run_id)} target="_blank" rel="noreferrer">Open rendered photo</a><button className="asset-open" onClick={()=>{void restoreViralizeSnapshot();}} disabled={busy}>Restore pre-VIRALIZE edit state</button>{viralizeResult.plan.limitations.map((item,index)=><small key={index}>{item}</small>)}</div>}
            {mode === 'video' && viralizeVideoResult && <div className="asset-list"><strong>{viralizeVideoResult.plan.summary}</strong><small>Planner: {viralizeVideoResult.plan.provider} · Recovery snapshot saved ({viralizeVideoResult.snapshot_id.slice(0,8)}…)</small>{viralizeVideoResult.plan.shot_coverage.length > 0 && <div className="asset-list"><strong>Reference shot coverage</strong><small>Coverage summary · {viralizeVideoResult.plan.shot_coverage.filter((shot)=>shot.coverage === 'source_match_possible').length} source matches possible · {viralizeVideoResult.plan.shot_coverage.filter((shot)=>shot.coverage === 'adaptation_needed').length} adaptation needed · {viralizeVideoResult.plan.shot_coverage.filter((shot)=>shot.coverage === 'generation_needed').length} generation needed · {viralizeVideoResult.plan.shot_coverage.filter((shot)=>shot.coverage === 'uncertain').length} uncertain</small><small>Planner estimates only; coverage labels do not confirm footage availability or indicate that new footage was generated.</small>{viralizeVideoResult.plan.shot_coverage.map((shot)=><div className="asset-row" key={shot.reference_shot_index}><span className="asset-name">Shot {shot.reference_shot_index} · {shot.coverage.replaceAll("_", " ")}<small>Reference {shot.reference_time_seconds.toFixed(2)}s{shot.suggested_source_time_seconds !== null && shot.suggested_source_time_seconds !== undefined ? ` · Suggested source ${shot.suggested_source_time_seconds.toFixed(2)}s` : ""}</small><small>{shot.rationale}</small></span></div>)}</div>}{viralizeVideoResult.plan.operations.map((operation,index)=><div className="asset-row" key={index}><span className="asset-name">{operation.operation}<small>{operation.rationale}</small></span></div>)}<small>{viralizeVideoResult.message}</small>{viralizeVideoResult.quality_review && <div className="asset-list"><strong>AI video quality review: {viralizeVideoResult.quality_review.passed ? 'Passed' : 'Rejected candidate'}</strong><small>{viralizeVideoResult.quality_review.summary}</small><small>Visual consistency: {viralizeVideoResult.quality_review.visual_consistency_score.toFixed(2)} · Plan adherence: {viralizeVideoResult.quality_review.plan_adherence_score.toFixed(2)} · Motion consistency: {viralizeVideoResult.quality_review.motion_consistency === null ? 'Not assessed' : viralizeVideoResult.quality_review.motion_consistency ? 'Yes' : 'No'} · Audio stream retained: {viralizeVideoResult.quality_review.audio_stream_retained === null ? 'Not assessed' : viralizeVideoResult.quality_review.audio_stream_retained ? 'Yes' : 'No'}</small>{viralizeVideoResult.quality_review.artifact_flags.map((flag,index)=><small key={index}>QC flag: {flag}</small>)}</div>}<small>Output: {String(viralizeVideoResult.quality_checks.output_resolution ?? 'rendered video')} · {String(viralizeVideoResult.quality_checks.output_duration_seconds ?? 'duration unavailable')} seconds</small><div className="media-preview"><video controls preload="metadata" src={localProjects.renderUrl(project!.id,viralizeVideoResult.run_id)} /><small>Rendered edit preview</small></div><a className="asset-open" href={localProjects.renderUrl(project!.id,viralizeVideoResult.run_id)} target="_blank" rel="noreferrer">Open rendered video</a><button className="asset-open" onClick={()=>{void restoreVideoViralizeSnapshot();}} disabled={busy}>Restore pre-VIRALIZE edit state</button>{viralizeVideoResult.plan.limitations.map((item,index)=><small key={index}>{item}</small>)}</div>}
          </section>
        
        </div>
        {mode === 'video' && <div className="studio-grid editor-stage-grid editor-timeline-grid" hidden={workspaceView !== 'timeline'}>
{mode === 'video' && project && <MultiClipTimeline key={project.id} project={project} videoAssets={videoSourceAssets} setProject={setProject} />}
          

        </div>}
        <div className="studio-grid editor-stage-grid editor-generation-grid" hidden={workspaceView !== 'generate'}>
{mode === 'photo' && project && <ImageGenerationPanel key={project.id} project={project} configured={xaiImageGenerationConfigured} onProjectUpdated={setProject} onGeneratedAsset={setSelectedPhotoSourceId} />}
          
{mode === 'video' && project && videoGenerationCapabilities && <VideoGenerationPanel key={project.id} project={project} photoAssets={project.assets.filter((asset) => asset.media_kind === 'photo')} capabilities={videoGenerationCapabilities} referenceBlueprint={selectedVideoBlueprint} plannedMissingShots={viralizeVideoResult?.plan.shot_coverage.filter((shot) => shot.coverage === 'generation_needed') ?? []} onProjectUpdated={setProject} />}
          

        </div>
        <div className="studio-grid editor-stage-grid editor-agent-grid" hidden={workspaceView !== 'agent'}>
        <section className="panel agent-panel" hidden={workspaceView !== 'create'}>
          <div className="panel-heading"><div><span className="step">06</span><h2>Editing agent</h2></div><span className="tag muted-tag">TARGETED REFINEMENT</span></div>
          <p className="panel-desc">Describe one specific change to the selected {mode} source. The agent returns a bounded replacement edit plan; it does not generate new video footage. Your source stays unchanged and a recovery snapshot is created.</p>
          <textarea className="agent-input" value={agentChatMessage} onChange={(e)=>setAgentChatMessage(e.target.value)} placeholder={mode === 'video' ? "Example: Slightly increase contrast and keep the original framing." : "Example: Warm the white balance slightly and preserve the subject."} rows={3} disabled={busy}/>
          <label className="reference-saved agent-consent"><input type="checkbox" checked={agentChatRemoteConsent} onChange={(e)=>setAgentChatRemoteConsent(e.target.checked)} disabled={busy}/> I explicitly consent to sending the selected source media and candidate frames to {remoteAiProvider.toUpperCase()} for this edit request and its quality review. If a photo generation edit is required, the source image is also sent to the {imageEditProvider.toUpperCase()} image-edit API.</label>
          <button className="viralize-button" onClick={()=>{void sendAgentChat();}} disabled={busy || !agentChatMessage.trim() || !(mode === 'photo' ? selectedPhotoSource : selectedVideoSource) || !agentChatRemoteConsent}><WandSparkles size={16}/> {busy ? 'AGENT WORKING…' : 'SEND EDIT REQUEST'} <span>→</span></button>
          {agentChatResult && <div className="asset-list agent-result">
            <strong>{agentChatResult.agent_reply}</strong>
            <small>{agentChatResult.plan.summary} · Planner: {agentChatResult.plan.provider} · Recovery snapshot: {agentChatResult.snapshot_id.slice(0,8)}…</small>
            {agentChatResult.plan.operations.map((operation,index)=><div className="asset-row" key={index}><span className="asset-name">{String(operation.operation ?? 'Edit operation')}<small>{String(operation.rationale ?? '')}</small></span></div>)}
            <div className="media-preview">{mode === 'photo' ? <img src={localProjects.renderUrl(project!.id,agentChatResult.run_id)} alt="Editing agent photo result"/> : <video controls preload="metadata" src={localProjects.renderUrl(project!.id,agentChatResult.run_id)}/>}<small>Agent edit result preview</small></div>
            <a className="asset-open" href={localProjects.renderUrl(project!.id,agentChatResult.run_id)} target="_blank" rel="noreferrer">Open agent result</a>
            <button className="asset-open" onClick={()=>{void restoreAgentChatSnapshot();}} disabled={busy}>Restore pre-agent edit state</button>
            {agentChatResult.plan.limitations.map((item,index)=><small key={index}>{item}</small>)}
          </div>}
        </section>

        </div>
        <footer className="workspace-footer"><span><AudioLines size={14}/> {mode==='video'?'Timeline, audio & visual controls':'Image, lens & portrait controls'} will live in the unified editor</span><span>Villian · Local-first creative tools</span></footer>
      </div>
    </section>
  </main>;
}
