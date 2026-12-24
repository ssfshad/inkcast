# Downloads the official scrcpy release for Windows from GitHub (Genymobile/scrcpy)
# into camera\scrcpy\ next to this script. Verifies the SHA-256 checksum when GitHub
# publishes one. Nothing is installed system-wide.
#
# Finding the latest release:
#   1. GitHub API (gives the file's SHA-256). GitHub allows only 60 of these
#      requests per hour per internet connection, and many homes share one
#      connection through their ISP, so it can answer "403 Forbidden".
#   2. If the API refuses, the normal release web page is used instead.
#      It has no such limit.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$repo    = 'Genymobile/scrcpy'
$ua      = 'InkCast'
$headers = @{ 'User-Agent' = $ua }
$dest    = Join-Path $PSScriptRoot 'scrcpy'
$work    = Join-Path $PSScriptRoot '.scrcpy-download'

function Get-FromApi {
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers $headers
    $asset = $release.assets | Where-Object { $_.name -like 'scrcpy-win64-*.zip' } | Select-Object -First 1
    if (-not $asset) { throw 'Could not find the Windows download in the latest scrcpy release.' }
    $sha = $null
    if ($asset.digest -and $asset.digest -like 'sha256:*') { $sha = $asset.digest.Substring(7).ToLower() }
    [pscustomobject]@{ Tag = $release.tag_name; Name = $asset.name; Url = $asset.browser_download_url; Sha = $sha; SumsUrl = $null }
}

function Get-LatestTag {
    # github.com/<repo>/releases/latest redirects to .../releases/tag/<tag>
    $req = [System.Net.HttpWebRequest]::Create("https://github.com/$repo/releases/latest")
    $req.AllowAutoRedirect = $false
    $req.UserAgent = $ua
    $req.Method = 'HEAD'
    $resp = $req.GetResponse()
    try { $loc = $resp.Headers['Location'] } finally { $resp.Close() }
    if ($loc -match '/releases/tag/([^/?#]+)') { return $Matches[1] }
    throw 'Could not find the latest scrcpy version on GitHub.'
}

function Get-FromWebPage {
    $tag  = Get-LatestTag
    # The same list of files the release page shows, as plain HTML.
    $html = (Invoke-WebRequest "https://github.com/$repo/releases/expanded_assets/$tag" -Headers $headers -UseBasicParsing).Content
    $links = [regex]::Matches($html, 'href="(/' + [regex]::Escape($repo) + '/releases/download/[^"]+)"') |
             ForEach-Object { $_.Groups[1].Value }
    $zipPath = $links | Where-Object { $_ -match '/scrcpy-win64-[^/]*\.zip$' } | Select-Object -First 1
    if (-not $zipPath) { throw 'Could not find the Windows download on the scrcpy release page.' }
    $sumsPath = $links | Where-Object { $_ -match '(?i)/(sha256sums?|checksums?)[^/]*$' } | Select-Object -First 1
    [pscustomobject]@{
        Tag     = $tag
        Name    = Split-Path $zipPath -Leaf
        Url     = "https://github.com$zipPath"
        Sha     = $null
        SumsUrl = $(if ($sumsPath) { "https://github.com$sumsPath" } else { $null })
    }
}

try {
    try {
        $info = Get-FromApi
    }
    catch {
        Write-Host '  GitHub''s quick lookup is busy right now (it allows only 60 per hour per'
        Write-Host '  internet connection). Using the normal release page instead...'
        $info = Get-FromWebPage
    }

    if (Test-Path $work) { Remove-Item $work -Recurse -Force }
    New-Item -ItemType Directory -Path $work | Out-Null
    $zip = Join-Path $work $info.Name

    Write-Host "  Downloading $($info.Name) from GitHub..."
    Invoke-WebRequest $info.Url -OutFile $zip -Headers $headers -UseBasicParsing

    # Expected checksum: from the API, or from a checksum file in the release.
    $expected = $info.Sha
    if (-not $expected -and $info.SumsUrl) {
        try {
            $sums = (Invoke-WebRequest $info.SumsUrl -Headers $headers -UseBasicParsing).Content
            if ($sums -is [byte[]]) { $sums = [Text.Encoding]::UTF8.GetString($sums) }
            $line = ($sums -split "`n") | Where-Object { $_ -match [regex]::Escape($info.Name) } | Select-Object -First 1
            if ($line -match '([0-9a-fA-F]{64})') { $expected = $Matches[1].ToLower() }
        } catch { }
    }
    if ($expected) {
        $actual = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
        if ($expected -ne $actual) { throw 'Checksum mismatch: the download may be damaged. Please try again.' }
        Write-Host '  Checksum verified.'
    }
    else {
        Write-Host '  (No checksum was available to compare. Downloaded straight from GitHub over HTTPS.)'
    }

    Expand-Archive $zip -DestinationPath $work -Force
    $folder = Get-ChildItem $work -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'scrcpy.exe') } | Select-Object -First 1
    if (-not $folder) { throw 'scrcpy.exe was not found in the download.' }

    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    Move-Item $folder.FullName $dest
    Write-Host "  scrcpy $($info.Tag) is ready."
    exit 0
}
catch {
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    if (Test-Path $work) { Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue }
}
