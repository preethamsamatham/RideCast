# arrive.ps1 - run in the repo root when you sit down at this laptop.
# Usage: .\scripts\arrive.ps1 feature/RC-20-dataproc-cluster
param([string]$Branch = "main")

Write-Host "[$env:COMPUTERNAME] arriving, switching to $Branch"

if (git status --porcelain) {
    Write-Host "This laptop has uncommitted changes. Commit or stash them first." -ForegroundColor Red
    exit 1
}

git fetch origin
git switch $Branch
if ($LASTEXITCODE -ne 0) {
    Write-Host "Could not switch to $Branch. Check the branch name." -ForegroundColor Red
    exit 1
}
git pull
if ($LASTEXITCODE -ne 0) {
    Write-Host "Pull failed." -ForegroundColor Red
    exit 1
}

gcloud secrets versions access latest --secret=ridecast-dev-tfvars --out-file=terraform\envs\dev\terraform.tfvars
if ($LASTEXITCODE -ne 0) {
    Write-Host "Could not fetch terraform.tfvars from Secret Manager." -ForegroundColor Red
    exit 1
}

Write-Host "Ready: [$env:COMPUTERNAME] on branch $(git branch --show-current)" -ForegroundColor Green