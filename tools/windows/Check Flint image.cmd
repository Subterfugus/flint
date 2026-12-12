<# :
@echo off
rem ===========================================================================
rem  Check Flint image: double-click this file in the folder you downloaded
rem  Flint into. It checks that the download is a real Flint release and that
rem  nothing in it is damaged, and joins the parts into one file.
rem
rem  It needs nothing but Windows 10 or 11, and it doesn't go online.
rem
rem  How this file works (for developers): it is two programs in one. Windows
rem  runs the first part, which hands the whole file to Windows PowerShell; to
rem  PowerShell the first part is a comment. Only things that every Windows 10
rem  and 11 has are used:
rem    certutil     the checksums
rem    copy /b      joining the parts
rem    PowerShell   everything else, the signature too (it's an RSA signature
rem                 made with "ssh-keygen -Y sign"). Windows' own ssh-keygen is
rem                 NOT used: it's an optional part that many PCs don't have.
rem  It keeps to what PowerShell allows on locked-down PCs ("constrained
rem  language mode"): no .NET objects other than numbers and text.
rem  tools/export-image.sh puts Flint's public key in where it says
rem  RELEASE-SIGNERS below. Keep this file plain ASCII.
rem ===========================================================================
setlocal EnableExtensions DisableDelayedExpansion
title Check Flint image
set "FLINT_SELF=%~f0"
set "FLINT_FOLDER=%~dp0"
rem (Full path: a program called "powershell" in the download folder must not run.)
set "FLINT_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "PSModulePath="
set "FLINT_CODE=1"
if not exist "%FLINT_PS%" goto trouble
"%FLINT_PS%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Expression (Get-Content -LiteralPath $env:FLINT_SELF -Raw)" 2>nul
set "FLINT_CODE=%ERRORLEVEL%"
if "%FLINT_CODE%"=="10" exit /b 0
if "%FLINT_CODE%"=="20" exit /b 20
if "%FLINT_CODE%"=="21" exit /b 21
:trouble
echo.
echo  This PC didn't let the check run, so Flint's image has NOT been checked.
echo.
echo  What to do: copy the whole folder to another Windows PC and try there.
echo  Work and school PCs often block programs like this one.
echo.
if not defined FLINT_CHECK_TEST pause
exit /b %FLINT_CODE%
#>

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# The public keys Flint's releases are signed with, one per line, as in
# config/release-signers.
$signers = @'
@RELEASE-SIGNERS@
'@

$folder = $env:FLINT_FOLDER
if ($folder.Length -gt 3) { $folder = $folder.TrimEnd('\') }
$certutil = "$env:SystemRoot\System32\certutil.exe"
$cmdExe = "$env:SystemRoot\System32\cmd.exe"
# Exit codes. (Good is not 0 here, so that nothing but a finished check can look like
# one. The first part of this file turns it into 0.)
$GOOD = 10; $BAD = 20; $UNFINISHED = 21

# --- Talking to the person ---------------------------------------------------

function Say([string]$text = '') { Write-Host "  $text" }
function Step([string]$text) { Write-Host "  $text" -ForegroundColor Cyan }

# The end: a coloured headline, what to do, and wait so that the window stays.
function Finish([int]$code, [string]$headline, [string[]]$lines) {
    $colour = 'Red'
    if ($code -eq $GOOD) { $colour = 'Green' } elseif ($code -eq $UNFINISHED) { $colour = 'Yellow' }
    Say
    Write-Host "  $headline" -ForegroundColor $colour
    Say
    foreach ($line in $lines) { Say $line }
    Say
    if (-not $env:FLINT_CHECK_TEST) {
        Write-Host '  Press Enter to close this window.' -NoNewline
        $null = Read-Host
    }
    exit $code
}

function Ask([string]$question) {
    if ($env:FLINT_CHECK_TEST) { $answer = $env:FLINT_CHECK_TEST; Say "$question $answer" }
    else { Write-Host "  $question " -NoNewline; $answer = Read-Host }
    return "$answer".Trim()
}

function Nice-Size([decimal]$bytes) {
    if ($bytes -ge 1000000000) { return ('{0:N1} GB' -f ($bytes / 1000000000)) }
    return ('{0:N0} MB' -f ($bytes / 1000000))
}

# --- Files -------------------------------------------------------------------

function In-Folder([string]$name) { return (Join-Path $folder $name) }
function Is-There([string]$name) { return (Test-Path -LiteralPath (In-Folder $name) -PathType Leaf) }
function Size-Of([string]$name) { return [long](Get-Item -LiteralPath (In-Folder $name) -Force).Length }

# The checksum of a file, as small hex letters. (certutil prints a few words in
# Windows' language and the checksum on a line of its own.)
function Checksum([string]$path, [string]$kind, [int]$digits) {
    foreach ($line in (& $certutil -hashfile $path $kind)) {
        $hex = "$line".Replace(' ', '').ToLower()
        if ($hex -match "^[0-9a-f]{$digits}$") { return $hex }
    }
    throw "no checksum for $path"
}
function Sha256-Of([string]$name) { return (Checksum (In-Folder $name) 'SHA256' 64) }

$scratch = Join-Path $env:TEMP "flint-check-$PID.tmp"
function Checksum-Bytes([byte[]]$bytes, [string]$kind, [int]$digits) {
    Set-Content -LiteralPath $scratch -Value $bytes -Encoding Byte
    try { return (Checksum $scratch $kind $digits) }
    finally { Remove-Item -LiteralPath $scratch -Force -ErrorAction SilentlyContinue }
}
function Sha512-Bytes([byte[]]$bytes) {
    $hex = Checksum-Bytes $bytes 'SHA512' 128
    for ($i = 0; $i -lt 128; $i += 2) { [byte][int]("0x" + $hex.Substring($i, 2)) }
}

# --- The signature -------------------------------------------------------------
# The format is OpenSSH's (PROTOCOL.sshsig); the mathematics is RSA with
# PKCS #1 v1.5 padding and SHA-512 (RFC 8017 section 8.2.2).

function From-Base64([string]$text) {
    $letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
    $held = 0; $bits = 0
    foreach ($c in $text.ToCharArray()) {
        $value = $letters.IndexOf($c)
        if ($value -lt 0) { continue }
        $held = ($held * 64 + $value) -band 0xFFFFFF
        $bits += 6
        if ($bits -ge 8) {
            $bits -= 8
            [byte](($held -shr $bits) -band 255)
        }
    }
}

function Length-Bytes([int]$n) {
    [byte](($n -shr 24) -band 255); [byte](($n -shr 16) -band 255)
    [byte](($n -shr 8) -band 255); [byte]($n -band 255)
}
function Text-Bytes([string]$text) { foreach ($c in $text.ToCharArray()) { [byte][int]$c } }
function To-Text($bytes) { return (($bytes | ForEach-Object { [char][int]$_ }) -join '') }

# Cuts an SSH "blob" into its fields, each a length and that many bytes. Starts at byte
# $at. Returns a list of lists of bytes, or nothing if the lengths don't add up.
function Fields($blob, [int]$at) {
    $all = @()
    while ($at -lt $blob.Count) {
        if ($at + 4 -gt $blob.Count) { return }
        $n = [long]$blob[$at] * 16777216 + [long]$blob[$at + 1] * 65536 + [long]$blob[$at + 2] * 256 + $blob[$at + 3]
        $at += 4
        if ($at + $n -gt $blob.Count) { return }
        $field = @()
        if ($n -gt 0) { $field = @($blob[$at..($at + $n - 1)]) }
        $all += , $field
        $at += $n
    }
    return , $all
}

function To-Number($bytes) {
    $n = [bigint]0
    foreach ($b in $bytes) { $n = $n * 256 + [int]$b }
    return $n
}

# The fingerprint of the key that signed: the SHA-256 of the public key, in two rows.
$script:fingerprint = @()
function Fingerprint([byte[]]$key) {
    $hex = (Checksum-Bytes $key 'SHA256' 64).ToUpper()
    $groups = @(for ($i = 0; $i -lt 64; $i += 4) { $hex.Substring($i, 4) })
    return @(($groups[0..7] -join ' '), ($groups[8..15] -join ' '))
}

# Is $sigText a good signature, by one of $signers, of the file's bytes?
function Signature-Is-Good([byte[]]$message, [string]$sigText) {
    if ($sigText -notmatch '(?s)^\s*-----BEGIN SSH SIGNATURE-----(.*)-----END SSH SIGNATURE-----\s*$') { return $false }
    $blob = @(From-Base64 $matches[1])
    if ($blob.Count -lt 10 -or (To-Text $blob[0..5]) -cne 'SSHSIG') { return $false }
    if (($blob[6..9] -join ',') -ne '0,0,0,1') { return $false }
    $f = Fields $blob 10       # key, what it's for, reserved, hash name, signature
    if ($null -eq $f -or $f.Count -ne 5) { return $false }
    if ((To-Text $f[1]) -cne 'flint-image' -or (To-Text $f[3]) -cne 'sha512') { return $false }
    $inner = Fields $f[4] 0
    if ($null -eq $inner -or $inner.Count -ne 2 -or (To-Text $inner[0]) -cne 'rsa-sha2-512') { return $false }

    # Only Flint's own keys count.
    $known = $false
    foreach ($line in ($signers -split "`n")) {
        if ($line -match '^\s*flint-release\s.*\bssh-rsa\s+([A-Za-z0-9+/=]+)') {
            if ((@(From-Base64 $matches[1]) -join ',') -eq ($f[0] -join ',')) { $known = $true }
        }
    }
    if (-not $known) { return $false }
    $script:fingerprint = @(Fingerprint ([byte[]]$f[0]))
    $key = Fields $f[0] 0      # "ssh-rsa", e, n
    if ($null -eq $key -or $key.Count -ne 3) { return $false }
    $e = To-Number $key[1]
    $modulus = @($key[2])
    if ($modulus[0] -eq 0) { $modulus = @($modulus[1..($modulus.Count - 1)]) }
    $n = To-Number $modulus
    $s = To-Number $inner[1]
    if ($modulus.Count -lt 384 -or $s -ge $n) { return $false }

    # What was signed: a few names and the file's checksum.
    $signed = @(Text-Bytes 'SSHSIG')
    foreach ($part in @($f[1], $f[2], $f[3], @(Sha512-Bytes $message))) {
        $signed += @(Length-Bytes @($part).Count)
        if (@($part).Count -gt 0) { $signed += $part }
    }
    $tail = @(0x30, 0x51, 0x30, 0x0d, 0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x03, 0x05, 0x00, 0x04, 0x40)
    $tail += @(Sha512-Bytes ([byte[]]$signed))
    $want = @(0, 1) + @(1..($modulus.Count - 3 - $tail.Count) | ForEach-Object { 255 }) + @(0) + $tail
    return ([bigint]::ModPow($s, $e, $n) -eq (To-Number $want))
}

# --- The list ("manifest") -------------------------------------------------------

# Reads the list. Returns a table, or nothing if a line isn't as it should be.
function Read-List([string]$text) {
    $t = @{ parts = @() }
    $lines = @(($text -replace "`r", '') -split "`n" | Where-Object { $_ -ne '' })
    if ($lines.Count -lt 2 -or $lines[0] -cne 'flint-image-manifest 1') { return }
    foreach ($line in $lines[1..($lines.Count - 1)]) {
        if ($line -cnotmatch '^([a-z0-9_]+)=(.*)$') { return }
        $name = $matches[1]; $value = $matches[2]
        if ($name -eq 'part') {
            if ($value -cnotmatch '^(flint-[0-9A-Za-z-]+\.img\.zst\.[0-9]{3}) ([0-9]{1,15}) ([0-9a-f]{64})$') { return }
            $t.parts += , @{ name = $matches[1]; bytes = [long]$matches[2]; sha256 = $matches[3] }
        }
        elseif ($t.ContainsKey($name)) { return }
        else { $t[$name] = $value }
    }
    if ("$($t.version)" -cnotmatch '^[0-9]{8}-[0-9]{6}$') { return }
    if ("$($t.file)" -cnotmatch '^flint-(DEV-)?[0-9]{8}-[0-9]{6}\.img\.zst$') { return }
    if ("$($t.zst_bytes)" -notmatch '^[0-9]{1,15}$' -or "$($t.zst_sha256)" -cnotmatch '^[0-9a-f]{64}$') { return }
    if ("$($t.img_bytes)" -notmatch '^[0-9]{1,15}$') { return }
    $number = 0
    foreach ($p in $t.parts) {
        $number += 1
        if ($p.name -cne ('{0}.{1:d3}' -f $t.file, $number)) { return }
    }
    return $t
}

$again = 'the page you downloaded Flint from'

# Checks one release; ends the program.
function Check-Release([string]$list) {
    $sig = "$list.sig"
    $bytes = [byte[]]@(Get-Content -LiteralPath (In-Folder $list) -Encoding Byte)
    $text = ''
    if ($bytes.Count -gt 0 -and $bytes.Count -lt 100000) { $text = To-Text $bytes }

    if ($text -match '(?m)^channel=dev\s*$') {
        Finish $BAD 'Don''t use this: it is a TEST build of Flint, not a release.' @(
            'Test builds are for the people who make Flint. Anyone could read what you',
            'save on a stick made from one.', '',
            "What to do: get a release from $again.")
    }
    if ($signers -notmatch 'ssh-rsa') {
        Finish $UNFINISHED 'Not checked: this copy of the checker doesn''t know Flint''s signature.' @(
            "What to do: download ""Check Flint image"" again from",
            "$again, and use that copy.")
    }
    if (-not (Is-There $sig)) {
        Finish $UNFINISHED 'Not checked: one file is missing.' @(
            "What to do: download this file too, into the same folder, and double-click",
            'this checker again:', '', "    $sig")
    }

    Step 'Checking who made this release...'
    $genuine = $false
    if ($text -ne '') {
        $sigBytes = @(Get-Content -LiteralPath (In-Folder $sig) -Encoding Byte)
        if ($sigBytes.Count -lt 20000) { $genuine = Signature-Is-Good $bytes (To-Text $sigBytes) }
    }
    if (-not $genuine) {
        Finish $BAD 'Don''t use these files: they are NOT a genuine Flint release.' @(
            "The signature that only Flint's maker can make is missing or wrong. Either the",
            'download went wrong, or someone has changed the files.', '',
            'What to do:',
            '  1. Delete everything you downloaded.',
            "  2. Download it again from Flint's own page, not from anywhere else.",
            '  3. If you see this message again, don''t use Flint from there, and tell the',
            '     person you got it from.')
    }
    $t = Read-List $text
    if ($null -eq $t -or $t.channel -cne 'release') {
        Finish $BAD 'Don''t use these files: this checker can''t read their list.' @(
            "What to do: download ""Check Flint image"" again from",
            "$again. The release may be newer than this checker.")
    }
    Say 'Yes, it is signed by Flint.'
    Say

    $image = $t.file
    $total = [long]$t.zst_bytes
    $hint = @('', 'If the file is there under a slightly different name, such as one with "(1)"',
              'in it, rename it to exactly the name above.')

    # The whole image is already here (joined earlier, or copied from the PC that built it).
    if (Is-There $image) {
        Step "Checking $image ($(Nice-Size $total)). This can take a few minutes..."
        if ((Size-Of $image) -eq $total -and (Sha256-Of $image) -eq $t.zst_sha256) { All-Good $t }
        if (@($t.parts | Where-Object { Is-There $_.name }).Count -eq 0) {
            Finish $BAD "Don't use ${image}: it is damaged or not complete." @(
                "What to do: delete it, download Flint again from $again,",
                'and double-click this checker again.')
        }
        Say 'It is damaged or not complete. Making it again from the downloaded parts.'
        Say
        Remove-Item -LiteralPath (In-Folder $image) -Force
    }

    if ($t.parts.Count -eq 0) {
        Finish $UNFINISHED 'Not checked: the image itself is missing.' (@(
            'What to do: put this file into the same folder and double-click this checker again:',
            '', "    $image") + $hint)
    }

    # Every part: there, complete, undamaged. Goes through all of them, so that
    # everything that has to be downloaded again is named at once.
    $count = $t.parts.Count
    $missing = @(); $broken = @()
    $number = 0
    foreach ($p in $t.parts) {
        $number += 1
        if (-not (Is-There $p.name)) {
            Say "Part $number of ${count}: missing"
            $missing += $p.name
            continue
        }
        Step "Checking part $number of $count ($(Nice-Size $p.bytes))..."
        if ((Size-Of $p.name) -ne $p.bytes) {
            Say "Part $number is not complete: $(Nice-Size (Size-Of $p.name)) of $(Nice-Size $p.bytes) arrived."
            $broken += $p.name
        }
        elseif ((Sha256-Of $p.name) -ne $p.sha256) {
            Say "Part $number is damaged."
            $broken += $p.name
        }
        else { Say "Part $number is good." }
    }
    if ($missing.Count + $broken.Count -gt 0) {
        $lines = @()
        if ($broken.Count -gt 0) {
            $lines += 'Delete these files and download them again (only these, the others are fine):', ''
            foreach ($name in $broken) { $lines += "    $name" }
            $lines += ''
        }
        if ($missing.Count -gt 0) {
            $lines += 'Download these files too, into the same folder:', ''
            foreach ($name in $missing) { $lines += "    $name" }
            $lines += ''
        }
        $lines += 'If a download is still running, wait until it has finished.',
                  'Then double-click this checker again.'
        if ($missing.Count -gt 0) { $lines += $hint }
        $what = @()
        if ($broken.Count -gt 0) { $what += "$($broken.Count) damaged" }
        if ($missing.Count -gt 0) { $what += "$($missing.Count) missing" }
        Finish $UNFINISHED "Not ready yet: of $count parts, $($what -join ' and ')." $lines
    }

    # Room for the joined file? (Not known for a folder on the network.)
    if ($folder -match '^([A-Za-z]:)') {
        $letter = $matches[1]
        $disk = $null
        try { $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$letter'" } catch { }
        if ($null -ne $disk) {
            if ($disk.FileSystem -like 'FAT*' -and $total -ge 4294967295) {
                Finish $UNFINISHED "The parts are good, but drive $letter can't hold a file this big." @(
                    'What to do: copy this whole folder to your Documents folder, and double-click',
                    'the checker there.')
            }
            if ($disk.FreeSpace -ne $null -and [decimal]$disk.FreeSpace -lt $total + 100000000) {
                Finish $UNFINISHED "The parts are good, but drive $letter is too full to join them." @(
                    "What to do: free up at least $(Nice-Size ($total + 100000000 - [decimal]$disk.FreeSpace)) more on drive $letter, then double-click",
                    'this checker again. Emptying the Recycle Bin often helps.')
            }
        }
    }

    # Joined under another name first, so that a file with the real name is
    # always a complete one.
    Say
    Step "Joining the parts into one file ($(Nice-Size $total)). This can take a few minutes..."
    $half = "$image.joining"
    Remove-Item -LiteralPath (In-Folder $half) -Force -ErrorAction SilentlyContinue
    $sources = @($t.parts | ForEach-Object { '"%FLINT_FOLDER%' + $_.name + '"' }) -join '+'
    $null = Start-Process -FilePath $cmdExe -NoNewWindow -Wait -PassThru -WorkingDirectory $env:SystemRoot `
        -ArgumentList ('/d /s /c "copy /b /y ' + $sources + ' "%FLINT_FOLDER%' + $half + '" >nul 2>nul"')
    if (-not (Is-There $half) -or (Size-Of $half) -ne $total) {
        Remove-Item -LiteralPath (In-Folder $half) -Force -ErrorAction SilentlyContinue
        Finish $UNFINISHED 'The parts are good, but Windows could not join them.' @(
            'What to do: copy this whole folder to your Documents folder, and double-click',
            'the checker there. If it is there already, free up some space on the drive.')
    }
    Step 'Checking the joined file...'
    if ((Sha256-Of $half) -ne $t.zst_sha256) {
        Remove-Item -LiteralPath (In-Folder $half) -Force -ErrorAction SilentlyContinue
        Finish $BAD 'The parts are good, but the joined file came out damaged.' @(
            'That points to a problem with this PC''s drive or memory, not with Flint.', '',
            'What to do: try once more. If it happens again, use another PC.')
    }
    Rename-Item -LiteralPath (In-Folder $half) -NewName $image
    All-Good $t
}

# 20300102-030405 -> 2 January 2030
function Release-Date([string]$version) {
    $months = 'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'
    return "$([int]$version.Substring(6, 2)) $($months[[int]$version.Substring(4, 2) - 1]) $($version.Substring(0, 4))"
}

function All-Good($t) {
    $left = @($t.parts | Where-Object { Is-There $_.name })
    Say
    Write-Host "  Good: signed Flint release $($t.version)" -ForegroundColor Green
    Say
    if ($left.Count -gt 0) {
        Say "The downloaded parts aren't needed any more."
        if ((Ask 'Delete the downloaded parts? (Y/N)') -match '^(y|yes)$') {
            foreach ($p in $left) { Remove-Item -LiteralPath (In-Folder $p.name) -Force }
            Say 'Deleted.'
        }
        else { Say 'Kept.' }
    }
    Finish $GOOD 'This file is ready to be written to a USB stick:' @(
        "    $($t.file)", '',
        "The stick must hold at least 32 GB. Everything on it will be erased.", '',
        'Next: open Raspberry Pi Imager. If it asks which Raspberry Pi you have, pick',
        'any one: it makes no difference for Flint. Under "OS" choose "Use custom" and',
        'pick that file, then pick your USB stick. Say No (or Skip) to its',
        'customisation settings.', '',
        'If Windows then says the stick needs to be formatted, click Cancel.', '',
        "Release date: $(Release-Date $t.version). Check that this is the newest release.",
        'Compare this fingerprint with the one on Flint''s front page or your printed card:',
        "    $($script:fingerprint[0])", "    $($script:fingerprint[1])",
        'If it is different, don''t use the file.')
}

# --- Start -----------------------------------------------------------------------

try {
    Say
    Say 'Check Flint image'
    Say '-----------------'
    Say

    $lists = @(Get-ChildItem -LiteralPath $folder -Filter 'flint-*.manifest' |
               Where-Object { $_.Name -match '^flint-(DEV-)?[0-9]{8}-[0-9]{6}\.manifest$' } |
               ForEach-Object { $_.Name } | Sort-Object -Descending)
    if ($lists.Count -eq 0) {
        if (@(Get-ChildItem -LiteralPath $folder -Filter 'flint-DEV-*.img*').Count -gt 0) {
            Finish $BAD 'Don''t use this: it is a TEST build of Flint, not a release.' @(
                'Test builds are for the people who make Flint. Anyone could read what you',
                'save on a stick made from one.')
        }
        Finish $UNFINISHED 'Nothing to check: there is no complete Flint download in this folder.' @(
            "This folder is:  $folder", '',
            'What to do: put this checker into the same folder as ALL the files you',
            'downloaded with it, then double-click it there. The file whose name ends in',
            '".manifest" is one of them. (Inside a ZIP file it can''t work: copy everything',
            'out of the ZIP first.)')
    }
    $chosen = $lists[0]
    if ($lists.Count -gt 1) {
        Say 'There is more than one Flint release here:'
        $number = 0
        foreach ($name in $lists) {
            $number += 1
            $note = ''; if ($number -eq 1) { $note = '   (the newest)' }
            Say "  $number   $($name -replace '\.manifest$', '')$note"
        }
        $answer = Ask 'Which one? Type its number, or just press Enter for the newest:'
        if ($answer -match '^[0-9]{1,3}$' -and [int]$answer -ge 1 -and [int]$answer -le $lists.Count) {
            $chosen = $lists[[int]$answer - 1]
        }
        Say
    }
    Say "Release: $($chosen -replace '\.manifest$', '')"
    Say
    Check-Release $chosen
}
catch {
    Finish $UNFINISHED 'The check stopped halfway, so Flint''s image has NOT been checked.' @(
        'What to do: close other programs that may be using these files (a download that',
        'is still running, for example) and double-click this checker again. If it keeps',
        'happening, copy the folder to another PC and try there.', '',
        "For whoever helps you: $($_.Exception.Message)")
}
