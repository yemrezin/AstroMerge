# AstroMerge GitHub Push Helper Script
# Prompts for GitHub PAT and repository name, sets up local Git, and pushes.

$ErrorActionPreference = "Stop"

Write-Host "=============================================" -ForegroundColor Cyan
Write-Host "   AstroMerge GitHub Repository Push Helper  " -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan
Write-Host ""

# Check if Git is installed
try {
    $gitVersion = git --version
    Write-Host "Git detected: $gitVersion" -ForegroundColor Green
} catch {
    Write-Host "Error: Git is not installed or not in PATH." -ForegroundColor Red
    Exit
}

# 1. Initialize Git Repository
if (-not (Test-Path ".git")) {
    Write-Host "Initializing local git repository..." -ForegroundColor Yellow
    git init
} else {
    Write-Host "Git repository already initialized." -ForegroundColor Green
}

# 2. Get User Inputs
$RepoPath = Read-Host "Enter target GitHub Repository (e.g. username/repo-name)"
if ([string]::IsNullOrWhiteSpace($RepoPath)) {
    Write-Host "Error: Repository cannot be empty." -ForegroundColor Red
    Exit
}

$Token = Read-Host "Enter your GitHub Personal Access Token (PAT)"
if ([string]::IsNullOrWhiteSpace($Token)) {
    Write-Host "Error: Personal Access Token cannot be empty." -ForegroundColor Red
    Exit
}

# 3. Add and Commit files
Write-Host "Staging files..." -ForegroundColor Yellow
git add .

Write-Host "Committing changes..." -ForegroundColor Yellow
try {
    git commit -m "initial commit: AstroMerge Semantic Conflict Resolver"
} catch {
    Write-Host "No changes to commit or commit succeeded." -ForegroundColor Gray
}

# 4. Set Remote URL with embedded token for authentication
$RemoteUrl = "https://$Token@github.com/$RepoPath.git"

Write-Host "Setting remote origin..." -ForegroundColor Yellow
# Remove existing remote if any
try {
    git remote remove origin 2>&1 | Out-Null
} catch {
    # Ignore error if origin does not exist
}
git remote add origin $RemoteUrl

# 5. Rename branch to main
git branch -M main

# 6. Push to GitHub
Write-Host "Pushing files to GitHub..." -ForegroundColor Yellow
try {
    git push -u origin main --force
    Write-Host ""
    Write-Host "=============================================" -ForegroundColor Green
    Write-Host "🎉 AstroMerge pushed to GitHub successfully! " -ForegroundColor Green
    Write-Host "Visit: https://github.com/$RepoPath" -ForegroundColor Green
    Write-Host "=============================================" -ForegroundColor Green
} catch {
    Write-Host "Error: Push failed. Make sure your PAT token is valid and has 'repo' scopes." -ForegroundColor Red
}
