# Villian macOS Desktop

Villian's desktop shell uses Tauri v2, the Next.js static export, and a PyInstaller-built local FastAPI sidecar. The app keeps projects under `~/Villian Projects` by default and does not add account, payment, subscription, or remote database services.

## Build prerequisites

On the target Mac (Apple Silicon M-series or Intel):

- Xcode Command Line Tools: `xcode-select --install`
- Node.js 24 and npm
- Python 3.12+
- Rust stable via rustup
- Homebrew FFmpeg and ffprobe: `brew install ffmpeg`

## Run the desktop app in development

From the repository root:

```bash
npm install
npm run desktop:dev
```

The script builds the local API sidecar for the Mac's Rust host target, generates the Tauri icon files, and launches the Tauri app. The app starts its sidecar on `127.0.0.1:8000`; if a healthy Villian API is already listening there, it reuses it. The app waits for the API health endpoint before showing the workspace.

## Build a macOS app and DMG

```bash
npm install
npm run desktop:build
```

Outputs are under:

- `src-tauri/target/release/bundle/macos/Villian.app`
- `src-tauri/target/release/bundle/macos/Villian.app.zip`
- `src-tauri/target/release/bundle/dmg/`

The build script smoke-tests the frozen PyInstaller sidecar by launching it on a test port, waiting for `/api/health`, creating local synthetic source videos, running an asynchronous multi-clip FFmpeg render through the packaged API, downloading the output MP4, and validating its streams/duration before creating the native package. The PyInstaller sidecar bundles the Python API/runtime. FFmpeg is currently a system dependency, not redistributed inside the DMG. The app discovers standard Homebrew paths (`/opt/homebrew/bin` and `/usr/local/bin`); custom locations can be configured in the desktop env file.

## Local provider configuration

The packaged sidecar reads this local config file before importing the API:

`~/Library/Application Support/Villian/.env`

Example (never commit this file or paste the key into chat):

```dotenv
OPENAI_API_KEY=replace-with-your-own-key
XAI_API_KEY=replace-with-your-own-key

# Select OpenAI or xAI for reference vision, planning, and AI quality review.
VILLIAN_AI_PROVIDER=openai
VILLIAN_XAI_VISION_MODEL=grok-4.7
VILLIAN_XAI_AGENT_MODEL=grok-4.7
VILLIAN_XAI_QC_MODEL=grok-4.7

# Higgsfield API credential (paste the complete ID:secret value into HF_API_KEY).
HF_API_KEY=replace-with-your-higgsfield-api-credential
VILLIAN_VIDEO_GENERATION_PROVIDER=higgsfield
VILLIAN_HIGGSFIELD_VIDEO_MODEL=bytedance/seedance-2.5
# Optional split credential form instead of HF_API_KEY:
# HF_API_KEY_ID=replace-with-key-id
# HF_API_KEY_SECRET=replace-with-key-secret
# Optional legacy xAI video generation adapter:
# VILLIAN_VIDEO_GENERATION_PROVIDER=xai
# VILLIAN_XAI_VIDEO_MODEL=grok-imagine-video-1.5-lite

# Choose xAI Imagine or OpenAI Image for generative photo edits.
VILLIAN_IMAGE_EDIT_PROVIDER=xai
VILLIAN_XAI_IMAGE_EDIT_MODEL=grok-imagine-image-2.0
VILLIAN_XAI_IMAGE_GENERATION_MODEL=grok-imagine-image-2.0
VILLIAN_XAI_IMAGE_RESOLUTION=2k
VILLIAN_IMAGE_EDIT_MODEL=gpt-image-2.6-sunburst
VILLIAN_FFMPEG_PATH=/opt/homebrew/bin/ffmpeg
VILLIAN_FFPROBE_PATH=/opt/homebrew/bin/ffprobe
```

Create the directory/file as needed and restrict permissions:

```bash
mkdir -p "$HOME/Library/Application Support/Villian"
chmod 700 "$HOME/Library/Application Support/Villian"
chmod 600 "$HOME/Library/Application Support/Villian/.env"
```

OpenAI remains the default AI analysis/planning/QC provider; set `VILLIAN_AI_PROVIDER=xai` to use xAI Grok for those tasks. Video generation independently uses xAI Imagine when `XAI_API_KEY` is present and `VILLIAN_VIDEO_GENERATION_PROVIDER=xai`. The app displays consent before sending reference/source media to the selected remote AI provider. Image content-aware edits can use xAI Imagine (`VILLIAN_IMAGE_EDIT_PROVIDER=xai`) or OpenAI Image (`VILLIAN_IMAGE_EDIT_PROVIDER=openai`); each requires its matching local API key. The Photo Studio's text-to-image generation currently uses xAI Imagine and requires `XAI_API_KEY`; its output is saved into the local project. Without provider keys, local filesystem operations, local measurements, and FFmpeg-based edits remain available; remote AI and generated video are unavailable.

## GitHub Actions artifact

The `Desktop macOS Package` workflow builds an Apple Silicon (`aarch64-apple-darwin`) app and DMG on a macOS ARM runner and uploads them as the `Villian-macOS-ARM64` workflow artifact.

## Distribution caveat

The current app and DMG are unsigned and not notarized. This is suitable for local development/testing; macOS Gatekeeper may warn when opening an artifact downloaded from Actions. Signing and Apple notarization are required before public distribution. Do not treat this prototype artifact as a polished consumer installer.
