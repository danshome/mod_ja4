# Install verified dependencies into the disposable Windows test environment.
$ErrorActionPreference = 'Stop'
$base = 'https://www.apachelounge.com/download/VS18/modules'
# Pin the archive endpoints independently of the changing downloads page.
$modules = @{
    'mod_security-2.9.16-win64-VS18' = '2A2279626299DB69411D3A2250F6AFBB8933FD0E214B83E4707D4D8225DE2D88'
    'mod_qos-11.80-win64-VS18' = '7B385E5CDA15CE35679CB5D71BB21C95FEC8537725354730A8518FCF802445BA'
}
foreach ($mod in $modules.Keys) {
    $url = "$base/$mod.zip"
    Write-Host $url
    curl.exe -fsSL --proto '=https' --proto-redir '=https' --retry 3 -o "$mod.zip" "$url"
    if ($LASTEXITCODE) { throw "Failed to download $mod" }
    if ((Get-FileHash "$mod.zip" -Algorithm SHA256).Hash -ne $modules[$mod]) {
        throw "Unrecognized $mod archive"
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
