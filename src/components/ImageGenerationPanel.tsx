'use client';

import { useState } from 'react';
import { Image as ImageIcon, LoaderCircle, Sparkles } from 'lucide-react';
import { localProjects, type LocalProject, type ImageGenerationResult } from '@/lib/local-api';

type Props = {
  project: LocalProject;
  configured: boolean;
  onProjectUpdated: (project: LocalProject) => void;
  onGeneratedAsset: (assetId: string) => void;
};

export default function ImageGenerationPanel({ project, configured, onProjectUpdated, onGeneratedAsset }: Props) {
  const [prompt, setPrompt] = useState('');
  const [aspectRatio, setAspectRatio] = useState<'9:16' | '16:9' | '1:1' | '4:3' | '3:4' | '3:2' | '2:3'>('1:1');
  const [resolution, setResolution] = useState<'1k' | '2k'>('2k');
  const [quality, setQuality] = useState<'low' | 'medium' | 'auto'>('medium');
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<ImageGenerationResult | null>(null);
  const [imageUrl, setImageUrl] = useState('');
  const estimatedCost = resolution === '1k' ? (quality === 'medium' ? 0.06 : 0.04) : (quality === 'medium' ? 0.08 : 0.06);

  const generate = async () => {
    if (!configured || !consent || prompt.trim().length < 20 || busy) return;
    setBusy(true);
    setConsent(false);
    setError('');
    setResult(null);
    setImageUrl('');
    try {
      const generated = await localProjects.generateImage(project.id, {
        prompt: prompt.trim(),
        aspect_ratio: aspectRatio,
        resolution,
        quality,
        remote_ai_consent: consent,
      });
      setResult(generated);
      const refreshed = await localProjects.get(project.id);
      onProjectUpdated(refreshed);
      onGeneratedAsset(generated.output_asset_id);
      setImageUrl(localProjects.assetUrl(project.id, generated.output_asset_id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Image generation failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel multi-clip-panel generation-panel">
      <div className="panel-heading">
        <div><span className="step">AI</span><h2>Generate a new image</h2></div>
        <span className="tag muted-tag">{configured ? 'xAI IMAGINE' : 'PROVIDER OFFLINE'}</span>
      </div>
      <p className="panel-desc">Create a new image from text. The result is saved into this local project media library and becomes available for photo editing, image-to-video, and timeline use.</p>
      {!configured && <small className="generation-status">Image generation is unavailable. Configure XAI_API_KEY in the local backend environment.</small>}
      <label className="generation-field">
        <span>Image prompt</span>
        <textarea value={prompt} onChange={(event) => { setPrompt(event.target.value); setConsent(false); }} placeholder="Describe the subject, composition, camera/lens look, environment, lighting, color, realism and detail…" disabled={busy} rows={4}/>
      </label>
      <div className="generation-options">
        <label className="generation-field"><span>Aspect ratio</span>
          <select value={aspectRatio} onChange={(event) => { setAspectRatio(event.target.value as typeof aspectRatio); setConsent(false); }} disabled={busy}>
            {(['1:1', '9:16', '16:9', '4:3', '3:4', '3:2', '2:3'] as const).map((ratio) => <option key={ratio} value={ratio}>{ratio}</option>)}
          </select>
        </label>
        <label className="generation-field"><span>Resolution</span>
          <select value={resolution} onChange={(event) => { setResolution(event.target.value as typeof resolution); setConsent(false); }} disabled={busy}>
            <option value="1k">1K</option><option value="2k">2K</option>
          </select>
        </label>
        <label className="generation-field"><span>Quality</span>
          <select value={quality} onChange={(event) => { setQuality(event.target.value as typeof quality); setConsent(false); }} disabled={busy}>
            <option value="low">Low · economical</option><option value="medium">Medium · detailed</option><option value="auto">Auto</option>
          </select>
        </label>
      </div>
      <small className="generation-status">Estimated output charge: ~${estimatedCost.toFixed(2)} USD per image at the selected resolution/quality. Input-image charges do not apply to text-only generation; provider prices may change.</small>
      <label className="reference-saved generation-audio"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} disabled={busy}/> I consent to sending this prompt to xAI for remote image generation and understand it may incur API charges.</label>
      <div className="manual-actions">
        <button className="viralize-button" onClick={() => { void generate(); }} disabled={!configured || busy || !consent || prompt.trim().length < 20}>
          {busy ? <><LoaderCircle size={15} className="generation-spinner"/> Generating image…</> : <><Sparkles size={15}/> Generate image</>}
        </button>
        {result && <span className="tag muted-tag">SAVED</span>}
      </div>
      {result && <small className="generation-status">{result.message}</small>}
      {error && <small className="generation-status generation-error">{error}</small>}
      {imageUrl && <div className="media-preview"><img className="generated-image-preview" src={imageUrl} alt="Generated image saved to the project"/><small><ImageIcon size={13}/> Generated image · saved as a local project asset</small></div>}
    </section>
  );
}
