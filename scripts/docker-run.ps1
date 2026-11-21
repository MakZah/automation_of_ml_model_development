$ErrorActionPreference = "Stop"
if (-not (Test-Path "models/credit_default_model.pkl")) { throw "Run dvc repro first to create the model." }
docker build -t credit-scoring-model .
if ($LASTEXITCODE -ne 0) { throw "Docker build failed" }
docker run --rm -p 8000:8000 credit-scoring-model
