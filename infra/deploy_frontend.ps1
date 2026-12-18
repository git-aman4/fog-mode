param(
  [Parameter(Mandatory = $true)][string]$ApiUrl,
  [Parameter(Mandatory = $true)][string]$BucketName,
  [Parameter(Mandatory = $false)][string]$DistributionId = "",
  [Parameter(Mandatory = $false)][string]$Region = "ap-south-1"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$FrontendDir = Join-Path $RepoRoot "frontend"

Write-Host "Building frontend with VITE_API_BASE_URL=$ApiUrl ..."
Push-Location $FrontendDir
try {
  $env:VITE_API_BASE_URL = $ApiUrl.TrimEnd("/")
  & npm.cmd run build
  if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
} finally {
  Pop-Location
}

Write-Host "Syncing dist/ to s3://$BucketName ($Region) ..."
aws s3 sync (Join-Path $FrontendDir "dist") "s3://$BucketName" --delete --region $Region
if ($LASTEXITCODE -ne 0) { throw "S3 sync failed" }

if ($DistributionId -ne "") {
  Write-Host "Creating CloudFront invalidation for $DistributionId ..."
  aws cloudfront create-invalidation --distribution-id $DistributionId --paths "/*"
  if ($LASTEXITCODE -ne 0) { throw "CloudFront invalidation failed" }
}

Write-Host "Frontend deployment complete!"
