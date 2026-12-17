'use client';

import { useMemo, useState, type FormEvent } from 'react';
import {
  Aperture,
  ArrowUpRight,
  Clapperboard,
  FolderOpen,
  Image as ImageIcon,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
  Video,
  X,
} from 'lucide-react';
import { localProjects, type LocalProject } from '@/lib/local-api';

type StudioMode = 'video' | 'photo';
type ProjectFilter = 'all' | 'video' | 'photo';

type StudioHomeProps = {
  projects: LocalProject[];
  loading: boolean;
  error: string;
  busy: boolean;
  onCreate: (title: string, mode: StudioMode) => void;
  onOpen: (id: string) => void;
  onRename: (project: LocalProject) => void;
  onDelete: (project: LocalProject) => void;
  onImportFiles: (files: FileList) => void;
};

const dateLabel = (value: string) => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Recently edited';
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(date);
};

function ProjectArtwork({ project, index }: { project: LocalProject; index: number }) {
  const photo = project.assets.find((asset) => asset.category === 'media' && asset.media_kind === 'photo');
  const videoCount = project.assets.filter((asset) => asset.category === 'media' && asset.media_kind === 'video').length;

  if (photo) {
    return <img className="home-project-image" src={localProjects.assetUrl(project.id, photo.id)} alt="" loading="lazy" />;
  }

  if (videoCount > 0) {
    return (
      <div className={`home-project-art art-${index % 4}`}>
        <span className="home-art-index">V / {String(index + 1).padStart(2, '0')}</span>
        <Video size={34} strokeWidth={1.2} />
        <strong>{project.title}</strong>
        <small>{videoCount} VIDEO {videoCount === 1 ? 'CLIP' : 'CLIPS'}</small>
      </div>
    );
  }

  return (
    <div className={`home-project-art art-${index % 4}`}>
      <span className="home-art-index">V / {String(index + 1).padStart(2, '0')}</span>
      <b>{project.title.trim().slice(0, 1).toUpperCase() || 'V'}</b>
      <span className="home-art-orbit">✳</span>
      <small>READY FOR YOUR NEXT IDEA</small>
    </div>
  );
}

function ProjectCard({
  project,
  index,
  busy,
  onOpen,
  onRename,
  onDelete,
}: {
  project: LocalProject;
  index: number;
  busy: boolean;
  onOpen: (id: string) => void;
  onRename: (project: LocalProject) => void;
  onDelete: (project: LocalProject) => void;
}) {
  const mediaCount = project.assets.filter((asset) => asset.category === 'media').length;

  return (
    <article className="home-project-card">
      <button className="home-project-open" type="button" onClick={() => onOpen(project.id)} disabled={busy}>
        <div className="home-project-cover">
          <ProjectArtwork project={project} index={index} />
          <span className="home-project-open-mark"><ArrowUpRight size={18} /></span>
          <span className="home-project-local"><i /> ON THIS DEVICE</span>
        </div>
        <div className="home-project-info">
          <div>
            <strong>{project.title}</strong>
            <small>{mediaCount} {mediaCount === 1 ? 'asset' : 'assets'} · {dateLabel(project.updated_at)}</small>
          </div>
          <span className="home-project-kind">
            {project.assets.some((asset) => asset.category === 'media' && asset.media_kind === 'video') ? <Video size={14} /> : <ImageIcon size={14} />}
          </span>
        </div>
      </button>
      <div className="home-project-actions">
        <button type="button" onClick={() => onRename(project)} disabled={busy} aria-label={`Rename ${project.title}`}><Pencil size={13} /> Rename</button>
        <button type="button" onClick={() => onDelete(project)} disabled={busy} aria-label={`Delete ${project.title}`}><Trash2 size={13} /> Delete</button>
      </div>
    </article>
  );
}

export default function StudioHome({
  projects,
  loading,
  error,
  busy,
  onCreate,
  onOpen,
  onRename,
  onDelete,
  onImportFiles,
}: StudioHomeProps) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<ProjectFilter>('all');
  const [createOpen, setCreateOpen] = useState(false);
  const [projectName, setProjectName] = useState('Untitled project');
  const [newProjectMode, setNewProjectMode] = useState<StudioMode>('video');
  const [dragActive, setDragActive] = useState(false);

  const filteredProjects = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return projects.filter((project) => {
      const matchesQuery = !normalized || project.title.toLowerCase().includes(normalized);
      const media = project.assets.filter((asset) => asset.category === 'media');
      const matchesFilter = filter === 'all' || media.some((asset) => asset.media_kind === filter);
      return matchesQuery && matchesFilter;
    });
  }, [projects, query, filter]);

  const recentProjects = useMemo(
    () => [...projects].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at)).slice(0, 3),
    [projects],
  );

  const submitCreate = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onCreate(projectName.trim() || 'Untitled project', newProjectMode);
    setCreateOpen(false);
  };

  const handleFiles = (files: FileList | null) => {
    if (files?.length) onImportFiles(files);
  };

  return (
    <main className="studio-home">
      <aside className="home-rail" aria-label="Main navigation">
        <button className="home-rail-brand" type="button" aria-label="Villian home" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>
          <Aperture size={24} strokeWidth={1.6} />
        </button>
        <div className="home-rail-divider" />
        <button className="home-rail-item is-active" type="button" aria-current="page" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>
          <Sparkles size={19} /><span>Studio</span>
        </button>
        <button className="home-rail-item" type="button" onClick={() => document.getElementById('home-projects')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}>
          <FolderOpen size={19} /><span>Projects</span>
        </button>
        <div className="home-rail-bottom">
          <span className="home-rail-local"><i /> LOCAL</span>
        </div>
      </aside>

      <div className="home-main">
        <header className="home-topbar">
          <div className="home-wordmark"><span>VILLIAN</span><i>CREATIVE STUDIO</i></div>
          <div className="home-topbar-right">
            <span className="home-online"><i /> LOCAL WORKSPACE</span>
            <button className="home-new-button" type="button" onClick={() => setCreateOpen(true)} disabled={busy}><Plus size={17} /> New project</button>
          </div>
        </header>

        <div className="home-content">
          {error && <div className="home-error" role="alert"><span>{error}</span><button type="button" onClick={() => window.location.reload()} aria-label="Reload workspace"><X size={15} /></button></div>}

          <section className="home-hero">
            <div className="home-hero-copy">
              <div className="home-eyebrow"><i /> YOUR SPACE. YOUR VISUAL LANGUAGE.</div>
              <h1>What are we<br /><em>making today?</em></h1>
              <div className="home-hero-actions">
                <button className="home-primary-action" type="button" onClick={() => setCreateOpen(true)} disabled={busy}><Plus size={18} /> Create a project</button>
                <label className="home-secondary-action">
                  <Upload size={17} /> Import media
                  <input type="file" accept="image/*,video/*" multiple disabled={busy} onChange={(event) => { handleFiles(event.currentTarget.files); event.currentTarget.value = ''; }} />
                </label>
              </div>
              <div className="home-shortcuts">
                <span><ImageIcon size={14} /> PHOTO</span>
                <span><Clapperboard size={14} /> VIDEO</span>
                <span><Sparkles size={14} /> AI-ASSISTED</span>
              </div>
            </div>

            <div
              className={`home-stage ${dragActive ? 'is-dragging' : ''}`}
              onDragOver={(event) => { event.preventDefault(); setDragActive(true); }}
              onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragActive(false); }}
              onDrop={(event) => { event.preventDefault(); setDragActive(false); handleFiles(event.dataTransfer.files); }}
            >
              <div className="home-stage-art" aria-hidden="true">
                <div className="home-stage-glow" />
                <div className="home-stage-frame frame-back"><span>FRAME / 02</span><b>V.</b></div>
                <div className="home-stage-frame frame-front"><span>VILLIAN ORIGINALS</span><div className="home-stage-symbol">✳</div><small>MAKE IT<br />MOVE.</small></div>
                <div className="home-stage-orbit orbit-a" />
                <div className="home-stage-orbit orbit-b" />
                <span className="home-stage-side-label">CAPTURE / CUT / CREATE</span>
              </div>
              <div className="home-drop-panel">
                <div className="home-drop-icon"><Upload size={19} /></div>
                <div><strong>{dragActive ? 'Drop to start creating' : 'Bring your media in'}</strong><small>Drop photos or videos here to start a project.</small></div>
                <span className="home-drop-arrow"><ArrowUpRight size={17} /></span>
              </div>
              <div className="home-stage-foot"><span>01 — IMPORT</span><span>02 — SHAPE</span><span>03 — RELEASE</span></div>
            </div>
          </section>

          {recentProjects.length > 0 && (
            <section className="home-recent-strip" aria-label="Recently opened projects">
              <div className="home-strip-heading"><span>JUMP BACK IN</span><small>RECENT PROJECTS</small></div>
              <div className="home-recent-items">
                {recentProjects.map((project, index) => {
                  const photo = project.assets.find((asset) => asset.category === 'media' && asset.media_kind === 'photo');
                  return (
                    <button className="home-recent-item" type="button" key={project.id} onClick={() => onOpen(project.id)} disabled={busy}>
                      <span className="home-recent-thumb">{photo ? <img src={localProjects.assetUrl(project.id, photo.id)} alt="" loading="lazy" /> : <b className={`recent-art recent-art-${index}`}>{project.title.slice(0, 1).toUpperCase()}</b>}</span>
                      <span className="home-recent-title"><strong>{project.title}</strong><small>{dateLabel(project.updated_at)}</small></span>
                      <ArrowUpRight size={15} />
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          <section className="home-projects-section" id="home-projects">
            <div className="home-projects-heading">
              <div><span className="home-section-kicker">YOUR CREATIVE WORK</span><h2>Projects <sup>{projects.length.toString().padStart(2, '0')}</sup></h2></div>
              <label className="home-search"><Search size={16} /><input aria-label="Search projects" placeholder="Search projects" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
            </div>
            <div className="home-filter-row">
              <div className="home-filters" role="group" aria-label="Filter projects">
                {(['all', 'video', 'photo'] as const).map((value) => <button type="button" key={value} className={filter === value ? 'selected' : ''} aria-pressed={filter === value} onClick={() => setFilter(value)}>{value === 'all' ? 'All work' : value === 'video' ? 'Video' : 'Photo'}</button>)}
              </div>
              <span className="home-project-total">{filteredProjects.length} SHOWN</span>
            </div>

            {loading ? <div className="home-empty-state"><span className="home-empty-pulse" /><strong>Connecting to your studio…</strong></div>
              : filteredProjects.length > 0 ? (
                <div className="home-project-grid">
                  {filteredProjects.map((project, index) => <ProjectCard key={project.id} project={project} index={index} busy={busy} onOpen={onOpen} onRename={onRename} onDelete={onDelete} />)}
                </div>
              ) : (
                <div className="home-empty-state">
                  <div className="home-empty-mark"><Aperture size={23} /></div>
                  <strong>{query || filter !== 'all' ? 'No projects found' : 'Your first project starts here'}</strong>
                  <span>{query || filter !== 'all' ? 'Try another search or filter.' : 'Create a workspace or drop your first photo or video above.'}</span>
                  {!query && filter === 'all' && <button type="button" onClick={() => setCreateOpen(true)} disabled={busy}><Plus size={16} /> Start a project</button>}
                </div>
              )}
          </section>

          <footer className="home-footer"><span>VILLIAN / VIRAL MEDIA STUDIO</span><span>YOUR ORIGINALS STAY YOURS <i>✳</i></span></footer>
        </div>
      </div>

      {createOpen && (
        <div className="home-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setCreateOpen(false); }}>
          <form className="home-create-modal" role="dialog" aria-modal="true" aria-labelledby="home-create-title" onSubmit={submitCreate}>
            <button className="home-modal-close" type="button" onClick={() => setCreateOpen(false)} aria-label="Close"><X size={18} /></button>
            <span className="home-modal-kicker">NEW WORKSPACE</span>
            <h2 id="home-create-title">Start creating.</h2>
            <label className="home-create-label">PROJECT NAME<input value={projectName} onChange={(event) => setProjectName(event.target.value)} maxLength={80} autoFocus /></label>
            <span className="home-create-label">START IN</span>
            <div className="home-mode-picker">
              <button type="button" className={newProjectMode === 'video' ? 'selected' : ''} aria-pressed={newProjectMode === 'video'} onClick={() => setNewProjectMode('video')}><Video size={17} /><span>Video studio</span></button>
              <button type="button" className={newProjectMode === 'photo' ? 'selected' : ''} aria-pressed={newProjectMode === 'photo'} onClick={() => setNewProjectMode('photo')}><ImageIcon size={17} /><span>Photo studio</span></button>
            </div>
            <button className="home-primary-action home-create-submit" type="submit" disabled={busy || !projectName.trim()}><Plus size={17} /> Create workspace <ArrowUpRight size={16} /></button>
          </form>
        </div>
      )}
    </main>
  );
}
