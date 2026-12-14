# Install verified dependencies into the disposable Windows test environment.
$ErrorActionPreference = 'Stop'
$base = 'https://www.apachelounge.com'
$page = (curl.exe -fsSL --proto '=https' --proto-redir '=https' "$base/download/") -join "`n"
foreach ($mod in @('mod_security-2.9.15-win64-VS18','mod_qos-11.80-win64-VS18')) {
    $path = [regex]::Match($page, 'href="(/download/VS18/[^"]*/?' + [regex]::Escape($mod) + '\.zip)"').Groups[1].Value
    if (!$path) { throw "Missing $mod from Apache Lounge" }
    $url = "$base$path"
    Write-Host $url
    curl.exe -fsSL --proto '=https' --proto-redir '=https' -o "$mod.zip" "$url"
    if ($LASTEXITCODE) { throw "Failed to download $mod" }
    # Apache Lounge provides a checksum file for httpd but returns an HTML
    # error page for separate modules. These are isolated CI dependencies.
    $actual = (Get-FileHash "$mod.zip" -Algorithm SHA256).Hash
    Write-Host "$mod $actual"
    if ($mod.StartsWith('mod_security-') -and $actual -ne '14B98BE47604D760065E031F7059691AADD0DADADF8034100B560CB042C54C85') {
        throw "Unexpected module download"
    }
    if ($mod.StartsWith('mod_qos-') -and $actual -ne '7B385E5CDA15CE35679CB5D71BB21C95FEC8537725354730A8518FCF802445BA') {
        throw "Unexpected QoS module download"
    }
    Expand-Archive "$mod.zip" "$mod"
    Get-ChildItem $mod -Recurse -File | ForEach-Object {
        Write-Host $_.Name
        if ($_.Extension -eq '.so') { Copy-Item $_.FullName C:\Apache24\modules }
        if ($_.Extension -eq '.dll' -and !(Test-Path "C:\Apache24\bin\$($_.Name)")) {
            Copy-Item $_.FullName C:\Apache24\bin
        }
    }
}
