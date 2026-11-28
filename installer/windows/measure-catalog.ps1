param(
    [Parameter(Mandatory = $true)][string] $Stock,
    [Parameter(Mandatory = $true)][string] $Catalog,
    [Parameter(Mandatory = $true)][string] $Output
)

# Bind the append to the exact stock archive without copying the whole archive.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$rawwindows = 'ab0219b82434bd48b2aecd363c89faea19e30d68282e5438d3f119981261bb9e'
if ((Get-FileHash -LiteralPath $stock).Hash.ToLowerInvariant() -cne $rawwindows) { throw 'Stock common.dat hash differs.' }
$catalogModel = Get-Content -LiteralPath (Join-Path $Catalog 'catalog.json') -Raw | ConvertFrom-Json
$common = Join-Path $Catalog 'payload/common.dat.append'
$atlasHash = [Security.Cryptography.SHA256]::Create()
$fullHash = [Security.Cryptography.SHA256]::Create()
$prefix = [IO.File]::OpenRead($stock)
try {
    if ($prefix.Length -ne 600338633) { throw 'Original size differs.' }
    $chunk=[byte[]]::new(4MB)
    foreach ($font in $catalogModel.windowsOriginalFontChecks.PSObject.Properties) {
        $inputRule = $font.Value
        $prefix.Position = $inputRule.offset
        $remaining = $inputRule.size
        $atlasHash.Initialize()
        while ($remaining -gt 0) {
            $n=$prefix.Read($chunk,0,[Math]::Min($chunk.Length,$remaining))
            if (!$n) { throw 'Truncated original picker data.' }
            $null=$atlasHash.TransformBlock($chunk,0,$n,$chunk,0)
            $remaining -= $n
        }
        $null=$atlasHash.TransformFinalBlock([byte[]]::new(0),0,0)
        $hex=[BitConverter]::ToString($atlasHash.Hash).Replace('-','').ToLowerInvariant()
        if ($hex -cne $inputRule.sha256) { throw "Stock font differs: $($font.Name)" }
    }
    $prefix.Position=0
    while (($n=$prefix.Read($chunk,0,$chunk.Length)) -gt 0) {
        $null=$fullHash.TransformBlock($chunk,0,$n,$chunk,0)
    }
    $delta = [IO.File]::OpenRead($common)
    try {
        while (($n=$delta.Read($chunk,0,$chunk.Length)) -gt 0) {
            $null=$fullHash.TransformBlock($chunk,0,$n,$chunk,0)
        }
    } finally { $delta.Dispose() }
    $null=$fullHash.TransformFinalBlock([byte[]]::new(0),0,0)
    $receipt=[ordered]@{
        commonSourceSha256=$rawwindows
        commonPayloadSha256=(Get-FileHash -LiteralPath $common).Hash.ToLowerInvariant()
        commonTargetSha256=[BitConverter]::ToString($fullHash.Hash).Replace('-','').ToLowerInvariant()
    } | ConvertTo-Json
    [IO.File]::WriteAllText($Output,$receipt)
    $receipt
} finally { $prefix.Dispose(); $atlasHash.Dispose(); $fullHash.Dispose() }
