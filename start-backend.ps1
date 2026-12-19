# Set native thread limits before Python imports FAISS, NumPy or PyTorch.
$ErrorActionPreference = 'Stop'
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '1'
Push-Location -LiteralPath $PSScriptRoot
try {
    & .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) { throw "Backend exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
