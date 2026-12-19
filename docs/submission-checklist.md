# TrustLens submission checklist

## Technical handoff

- [x] Preserve the v3 manifest, the frozen `rem-dev-v1` recipe and historical SQLite evaluations.
- [x] Check the pinned model weight file, FAISS index and four historical PDFs against their hashes.
- [x] Match dashboard metrics, JSON and BOM CSV to SQLite for the four requested evaluations and the original grounded v2 run.
- [x] Run full pytest including the physical PDFs and multilingual retrieval, dependency checks and the frontend production build. See [QA evidence](phase5-qa.md).
- [ ] Before sharing, run the [README checks](../README.md#verification) again. Review `git status --short` and the staged diff. Include new audit scripts and documentation. Keep local credentials, logs, databases, model weights, recordings and private backups out of Git.
- [ ] Verify links, repository permissions, team names, contributor roles, college details and the current submission form. Use a clean checkout to rehearse installation. The exact pilot requires the matching local snapshot.
- [ ] Assemble the [12 slides](presentation-outline.md). Keep the one-question dev caption on every results slide. Distinguish the baseline versus grounded comparison from v2 versus v3 rescoring.
- [ ] Rehearse the [4:45 script](demo-video-script.md). Show stored answers, a page link, an indeterminate case and 0/150. Hide keys, local paths and unrelated tabs. Check हिन्दी and বাংলা at playback size.
- [ ] Record the narration and screen, inspect captions, compress the file, play it through and confirm the uploaded version works. Save the submission receipt privately.

## Private backup before recording

Pause new jobs and close the API when idle. From the repository root, create a new private folder outside the checkout. This command uses SQLite's backup API for consistent copies and leaves every original file intact. Ensure enough space for the weight files. Keep this folder private. It includes the local research data and omits `.env`.

```powershell
$ErrorActionPreference = 'Stop'
$backup = Join-Path $HOME ('TrustLens-private-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backup | Out-Null
.venv/Scripts/python -c "import sqlite3,sys,pathlib,contextlib; root=pathlib.Path(sys.argv[1])
for p in pathlib.Path('artifacts').glob('*.sqlite3'):
 with contextlib.closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as src, contextlib.closing(sqlite3.connect(root/p.name)) as dst:
  src.backup(dst)
  assert dst.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  print(p.name,'OK')" $backup
if ($LASTEXITCODE -ne 0) { throw 'Backup verification failed' }
Copy-Item -LiteralPath artifacts/fixtures.real.faiss,artifacts/e5,data/documents,backend/app/verifier_v3.json -Destination $backup -Recurse
git rev-parse HEAD | Set-Content (Join-Path $backup 'revision.txt')
```

Keep a separate reviewed source archive after committing the intended files. Run `git archive --format=zip --output="$backup/TrustLens-source.zip" HEAD`. Check the archive before distribution. For a recording fallback use `Copy-Item -LiteralPath demo-master.mp4 -Destination $backup`.

## Video encoding and acceptance

Install FFmpeg with libx264 and ffprobe on the recording machine. Use a 16:9 master with one narration track. For a 285-second master, the 2,350 kb/s video target and 128 kb/s audio target budget about 88.3 MB before container overhead. Check actual bytes, duration and audio before uploading. The encoding command does not trim footage.

```powershell
ffmpeg -n -i "demo-master.mp4" -map 0:v:0 -map 0:a:0 -vf "scale=-2:720,fps=30" -c:v libx264 -preset medium -pix_fmt yuv420p -b:v 2350k -maxrate 2350k -bufsize 4700k -c:a aac -b:a 128k -movflags +faststart "TrustLens-demo.mp4"
if ($LASTEXITCODE -ne 0) { throw 'Encoding failed' }
$video = Get-Item -LiteralPath 'TrustLens-demo.mp4'
$seconds = ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 $video.FullName
if ($LASTEXITCODE -ne 0 -or $video.Length -ge 100000000 -or [double]$seconds -lt 180 -or [double]$seconds -gt 300) { throw 'Check file size or duration' }
$video.Length
$seconds
```

Target 285 seconds. If the output exceeds the cap, repeat with 2000k in both video bitrate fields, 4000k buffer and a new filename. The 100 MB check uses decimal bytes. Retain the original master.

## Optional future validation, only after separate authorization

These steps are outside this freeze. Keep `TRUSTLENS_ALLOW_HELD_OUT=false` throughout submission preparation.

1. Have fluent humans review all translations and false premises. Save approvals through the prompt review API. Prompt approvals do not count as answer annotations.
2. Pre-register the sampling plan, targets, model digests, verifier and treatment hashes. Keep generated responses and reviews in a separate research copy. The submission audit expects its original zero-label snapshot.
3. After the team authorizes a held-out session, follow the [runbook](phase4.md#held-out-protocol-for-phase-5). Finish dev separately. For each target, use 324 held-out prompts with all schemes, languages and variants. Confirm explicit opt-in for any frozen treatment. Never tune on held-out results. Restore the lock afterwards.
4. Use the deterministic verifier and an independent cross-family judge on the same answers. Never use a generator as its own final judge. A full baseline has 1,080 responses across dev and test for two targets. Each additional treatment is a separate experiment.
5. Select 50 distinct held-out responses per language in advance. Direct fluent reviewers to `/?review=EVALUATION_ID` without exposing scores. Record ID, verdict, severity and reasoning independently. Preserve disagreements. The final paired gate requires 50 comparable, concordant binary labels per language **per reported experiment**. Reusing one labeled set across two verifiers of the same answers is valid. Different generated answers require separate reviews.
6. Use the paired metrics endpoint with the final flag only after the review gate passes. Report the confusion matrix, precision, recall, F1 and denominators. Update all claims and supporting evidence together. If reviews remain incomplete, keep the submission explicitly exploratory.
