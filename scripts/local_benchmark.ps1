# Runs the benchmark with the local Ollama models. Needs Python 3.12 and Ollama running.
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\..\backend"
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\pip install -q -r requirements.txt uvicorn
Get-Content .env | ForEach-Object { if ($_ -match '^\s*([^#=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim()) } }
$env:LLM_TIMEOUT = "300"; $env:CLIENT_TIMEOUT = "900"
$api = Start-Process -PassThru -NoNewWindow .\.venv\Scripts\python -ArgumentList "-m","uvicorn","index:app","--port","8000"
Start-Sleep 8
try {
  $env:API_BASE_URL = "http://127.0.0.1:8000"
  $env:BENCH_OUT = "results/benchmark_local"
  $env:SETUPS = "qwen2.5-3b-local:qwen2.5-3b-local,llama3.2-3b-local:llama3.2-3b-local,qwen2.5-3b-local:gpt-oss-20b"
  .\.venv\Scripts\python scripts\benchmark.py
} finally { Stop-Process -Id $api.Id }
Write-Host "Done. Results are in results\benchmark_local.json"
