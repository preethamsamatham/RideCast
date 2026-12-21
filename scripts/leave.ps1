# leave.ps1 - run in the repo root before you walk away from this laptop.
# Saves all work on the current branch to GitHub so the other laptop can pull it.
$branch = git branch --show-current
Write-Host "[$env:COMPUTERNAME] on branch $branch"

if ($branch -eq "main") {
    Write-Host "You are on main. Switch to your story branch first." -ForegroundColor Red
    exit 1
}

$changes = git status --porcelain
if ($changes) {
    git add -A
    git commit -m "WIP: switching laptops from $env:COMPUTERNAME"
} else {
    Write-Host "Nothing new to commit."
}

git push -u origin $branch
if ($LASTEXITCODE -ne 0) {
    Write-Host "Push failed. Do NOT walk away yet." -ForegroundColor Red
    exit 1
}
Write-Host "Saved. On the other laptop run: .\scripts\arrive.ps1 $branch" -ForegroundColor Green