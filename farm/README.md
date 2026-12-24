# Designere render farm (GitHub Actions)

Renders any frame-based video project in parallel shards on free GitHub-hosted runners and publishes the
final HEVC mp4 as a GitHub Release asset.

## Project contract
A project is a top-level folder (e.g. `ev/`) containing:

| file | required | what it does |
|---|---|---|
| `render_range.sh FIRST COUNT OUT` | yes | cwd = project folder. Writes **exactly COUNT frames** starting at frame FIRST to the video file OUT (absolute path). Env: `WIDTH HEIGHT FPS`. Use a near-lossless intermediate (x264 CRF 14). |
| `build.sh` | no | cwd = project folder. Compile / precompute once per shard (e.g. `g++ -O3 -march=native -fopenmp`). Runs on every shard, so it must be deterministic. |
| `apt.txt` | no | extra apt packages, one per line (base: g++ ffmpeg python3-pip python3-numpy fonts-dejavu-core libgomp1). |
| `requirements.txt` | no | pip packages (installed with `--break-system-packages`). |
| audio file (e.g. `audio/master.wav`) | no | mastered soundtrack, muxed at the end (offset by start/fps). Keep every file < 100 MB. |
| `render.env` | no | informational defaults for dispatching. |

## Dispatch
Actions → **render** → Run workflow, or from a shell with the Hark GitHub connector:

```
apicall github workflow_dispatch owner=priceriteprinters-cell repo=designere-render workflow_id=render.yml ref=main \
  inputs='{"project":"ev","frames":"1875","output":"ev_explainer_1min_1080x1920"}'
```

Inputs: `project, frames, start (0), fps (30), width (1080), height (1920), shards (20), audio (audio/master.wav),
output, crf (22), release (true)`. Quick test: `start=900 frames=4 shards=2 release=false`.

## Pipeline
`plan` (splits the range) → `render` ×N (install → build.sh → render_range.sh → frame-count check → artifact
`chunk-NNN`) → `assemble` (concat in order → mux audio → libx265 medium CRF, hvc1, yuv420p, AAC 192k, +faststart →
artifact + `gh release create <output>-r<run_number>`).

Asset URL: `https://github.com/<owner>/<repo>/releases/download/<output>-r<run_number>/<output>.mp4`
