# Game-specific worker for the VN Revival Win32 installer.
param([Parameter(Mandatory = $true)][string]$StatusFile)

$ErrorActionPreference = 'Stop'
$ManifestSha256 = '@MANIFEST_SHA256@'
$Encoding = [System.Text.UTF8Encoding]::new($false)

function Write-Status([string]$Kind, [string]$Message) {
    [IO.File]::WriteAllText($StatusFile, "$Kind`n$Message", $Encoding)
}

function Get-Sha256([string]$Path) {
    (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-CheckedPath([string]$Root, [string]$Relative) {
    $path = $Root
    $names = $Relative.Split('/')
    foreach ($name in $names) {
        if ($name -notmatch '^[A-Za-z0-9._ -]+$' -or $name.EndsWith('.') -or
            $name.EndsWith(' ') -or $name -match '^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)') {
            throw "Invalid package path: $Relative"
        }
        $path = Join-Path $path $name
        $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Linked game or package path: $Relative"
        }
    }
    $path
}

function Get-FileState([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($item) {
        if ($item.PSIsContainer) { throw "Expected a file: $Path" }
        Get-Sha256 $Path
    }
}

function Find-GogGame([string]$ProductId) {
    foreach ($key in @("HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games\$ProductId",
                       "HKLM:\SOFTWARE\GOG.com\Games\$ProductId")) {
        $path = (Get-ItemProperty -LiteralPath $key -Name path -ErrorAction SilentlyContinue).path
        if ($path -and (Test-Path -LiteralPath (Join-Path $path 'Frostpunk.exe') -PathType Leaf)) {
            [IO.Path]::GetFullPath($path)
        }
    }
}

function Assert-GameClosed {
    if (Get-Process -Name Frostpunk -ErrorAction SilentlyContinue) {
        throw 'Close Frostpunk before installing the localization.'
    }
}

function Install-Localization {
    if ($ManifestSha256 -notmatch '^[a-f0-9]{64}$') {
        throw 'This development build has no verified Windows localization package.'
    }
    $package = Join-Path $PSScriptRoot 'Localization'
    $manifestPath = Get-CheckedPath $PSScriptRoot 'Localization/manifest.json'
    if ((Get-Sha256 $manifestPath) -cne $ManifestSha256) {
        throw 'The Windows localization manifest differs from the bundled release.'
    }
    $manifest = [IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json
    $root = $env:FROSTPUNK_INSTALL_GAME_PATH
    if (!$root) {
        $detected = @(Find-GogGame $manifest.gogProductId | Select-Object -Unique)
        if ($detected.Count -ne 1) { throw 'Choose the Frostpunk game folder.' }
        $root = $detected[0]
    }
    $rootItem = Get-Item -LiteralPath $root -Force
    if (!$rootItem.PSIsContainer -or ($rootItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Choose the Frostpunk game folder directly.'
    }
    $root = $rootItem.FullName
    $parent = $rootItem.Parent.FullName
    if (!$parent) { throw "Choose the Frostpunk game folder, rather than the drive root." }
    $exe = Get-CheckedPath $root 'Frostpunk.exe'
    Assert-GameClosed

    $hasher = [Security.Cryptography.SHA256]::Create()
    try {
        $gameKey = [BitConverter]::ToString($hasher.ComputeHash($Encoding.GetBytes($root.ToUpperInvariant()))).Replace('-', '')
    } finally { $hasher.Dispose() }
    $mutexKey = Get-CheckedPath $parent ".frostpunk-vn-$gameKey.lock"
    $lock = [IO.File]::Open($mutexKey, 'OpenOrCreate', 'ReadWrite', 'None')
    $work = $null
    $keepRecovery = $false
    $writes = [Collections.Generic.List[object]]::new()
    $directories = [Collections.Generic.List[string]]::new()
    try {
        if ((Get-FileState $exe) -cne $manifest.executableSha256) {
            throw 'This Frostpunk executable differs from the supported GOG build.'
        }
        $plans = foreach ($file in $manifest.files) {
            $target = Get-CheckedPath $root $file.path
            $bytes = Get-FileState $target
            [pscustomobject]@{ Rule = $file; Target = $target; Hash = $bytes }
        }
        $different = @($plans | Where-Object { $_.Hash -cne $_.Rule.targetSha256 })
        if ($different.Count -eq 0) { return $root }
        if (@($plans | Where-Object { $_.Hash -cne $_.Rule.sourceSha256 }).Count -ne 0) {
            throw 'The game files differ from the supported unmodified build. Existing files were preserved.'
        }

        $work = Join-Path $parent ('.frostpunk-vn-' + [guid]::NewGuid().ToString('N'))
        $null = [IO.Directory]::CreateDirectory($work)
        $index = 0
        foreach ($plan in $plans) {
            $file = $plan.Rule
            $payload = Get-CheckedPath $package $file.payload
            if ((Get-FileState $payload) -cne $file.payloadSha256) { throw "Damaged package file: $($file.payload)" }
            $stage = Join-Path $work "$index.stage"
            $backup = Join-Path $work "$index.original"
            $plan | Add-Member -NotePropertyName Stage -NotePropertyValue $stage
            $plan | Add-Member -NotePropertyName Backup -NotePropertyValue $backup
            $index++
            $source = $payload
            if ($file.append) { $source = $plan.Target }
            [IO.File]::Copy($source, $stage)
            # File.Copy inherits read-only flags, including on Parallels shares.
            [IO.File]::SetAttributes($stage, [IO.FileAttributes]::Normal)
            if ($file.append) {
                $stream = [IO.File]::Open($stage, 'Append')
                try {
                    $part = [IO.File]::OpenRead($payload)
                    try { $part.CopyTo($stream) } finally { $part.Dispose() }
                } finally { $stream.Dispose() }
            }
            if ((Get-Sha256 $stage) -cne $file.targetSha256) { throw "Staged file differs: $($file.path)" }
        }

        Assert-GameClosed
        if ((Get-FileState $exe) -cne $manifest.executableSha256) { throw 'The game executable changed during staging.' }
        foreach ($plan in $plans) {
            if ((Get-FileState (Get-CheckedPath $root $plan.Rule.path)) -cne $plan.Hash) {
                throw "Game file changed during staging: $($plan.Rule.path)"
            }
        }
        $receipt = @($plans | ForEach-Object {
            [ordered]@{ gamePath = $_.Target; original = [IO.Path]::GetFileName($_.Backup); sourceSha256 = $_.Hash }
        })
        [IO.File]::WriteAllText((Join-Path $work 'files.json'), (ConvertTo-Json -InputObject $receipt), $Encoding)
        foreach ($plan in $plans) {
            $directory = [IO.Path]::GetDirectoryName($plan.Target)
            while (![IO.Directory]::Exists($directory)) {
                $directories.Add($directory)
                $directory = [IO.Path]::GetDirectoryName($directory)
            }
            $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($plan.Target))
            if ((Get-FileState (Get-CheckedPath $root $plan.Rule.path)) -cne $plan.Hash) {
                throw "Game file changed before replacement: $($plan.Rule.path)"
            }
            $writes.Add($plan)
            if ($null -eq $plan.Hash) {
                [IO.File]::Move($plan.Stage, $plan.Target)
            } else {
                [IO.File]::Replace($plan.Stage, $plan.Target, $plan.Backup)
            }
        }
        foreach ($plan in $plans) {
            if ((Get-FileState $plan.Target) -cne $plan.Rule.targetSha256) {
                throw "Installed file differs: $($plan.Rule.path)"
            }
        }
        $keepRecovery = $true
        return $root
    } catch {
        $failure = $_
        for ($i = $writes.Count - 1; $i -ge 0; $i--) {
            $plan = $writes[$i]
            try {
                $actual = Get-FileState $plan.Target
                if ($actual -ceq $plan.Hash) { continue }
                if ($actual -cne $plan.Rule.targetSha256) { throw 'Unexpected game file state.' }
                if ($null -eq $plan.Hash) {
                    [IO.File]::Delete($plan.Target)
                } else {
                    if ((Get-Sha256 $plan.Backup) -cne $plan.Hash) { throw 'Backup hash differs.' }
                    $restored = "$($plan.Backup).restore"
                    [IO.File]::Copy($plan.Backup, $restored)
                    [IO.File]::Replace($restored, $plan.Target, "$($plan.Backup).failed")
                }
                if ((Get-FileState $plan.Target) -cne $plan.Hash) { throw 'Restored file differs.' }
            } catch {
                $keepRecovery = $true
            }
        }
        foreach ($directory in ($directories | Sort-Object Length -Descending)) {
            if ([IO.Directory]::Exists($directory)) {
                try { [IO.Directory]::Delete($directory, $false) } catch { }
            }
        }
        if ($keepRecovery) { throw "Installation interrupted. Preserve the recovery files at $work. $failure" }
        throw $failure
    } finally {
        $lock.Dispose()
        if ($work -and !$keepRecovery) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

try {
    $installedGame = Install-Localization
    Write-Status 'SUCCESS' $installedGame
    exit 0
} catch {
    Write-Status 'ERROR' $_.Exception.Message
    exit 1
}
