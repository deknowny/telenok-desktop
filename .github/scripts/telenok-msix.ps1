# Telenok's MSIX package for Microsoft Store, and a check of it on this machine (CI, windows-latest).
#
#   telenok-msix.ps1 -Build <folder with Telenok.exe and StartupTask.exe> -Out <folder> -Report <folder>
#                    [-Identity ... -Publisher 'CN=...' -PublisherName ...]
#
# Out gets the unsigned package: Store signs it itself. The check signs a copy with a certificate made here for
# one run, certifies it with Windows App Certification Kit, installs it, opens the app and the
# app's startup task. Report gets the kit's report and screenshots, not the app.
param(
    [Parameter(Mandatory = $true)][string]$Build,
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Report,
    # Partner Center gives these three with the reserved name. These are only for the check.
    [string]$Identity = 'Telenok.Test',
    [string]$Publisher = 'CN=Telenok Test',
    [string]$PublisherName = 'Telenok Test',
    # Out gets the signed copy too, and nothing is checked here: telenok-apart.py does.
    [switch]$OnlyPack
)
$ErrorActionPreference = 'Stop'
if (-not $env:GITHUB_ACTIONS) { throw 'only for a runner of CI' }
$sources = (Resolve-Path "$PSScriptRoot\..\..").Path
$wrong = [System.Collections.Generic.List[string]]::new()
function Run([string]$exe) {
    $said = & $exe @args 2>&1
    if ($LASTEXITCODE -ne 0) { $said | Select-Object -Last 20 | Out-Host; throw "$(Split-Path $exe -Leaf) ended with $LASTEXITCODE" }
}
$bin = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\makeappx.exe' |
    Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1 | ForEach-Object DirectoryName
New-Item -ItemType Directory -Force $Out, $Report | Out-Null

# The package. The first part of a version can't be 0 in Store and the last one must be: 0.1.0 is 1.1000.0.0.
$number = [regex]::Match((Get-Content "$sources\Telegram\SourceFiles\core\version.h" -Raw), 'TelenokVersion = (\d+);').Groups[1].Value
$folder = Join-Path $env:RUNNER_TEMP 'msix'
Copy-Item "$sources\Telegram\Resources\uwp\AppX" $folder -Recurse
$manifest = "$folder\AppxManifest.xml"
$text = Get-Content $manifest -Raw
$text = $text.Replace('Name="IDENTITY"', "Name=`"$Identity`"").Replace('Publisher="PUBLISHER"', "Publisher=`"$Publisher`"")
$text = $text.Replace('>PUBLISHER_NAME<', ">$PublisherName<").Replace('Version="VERSION"', "Version=`"1.$number.0.0`"")
Set-Content -Path $manifest -Value $text -Encoding utf8NoBOM
Run "$bin\makepri.exe" new /o /pr $folder /cf "$sources\Telegram\Resources\uwp\priconfig.xml" /mn $manifest /of "$folder\resources.pri"
Copy-Item "$Build\Telenok.exe", "$Build\StartupTask.exe" $folder
$package = "$Out\Telenok-x64.msix"
Run "$bin\makeappx.exe" pack /o /d $folder /p $package
Write-Host ('package: {0:N1} MB' -f ((Get-Item $package).Length / 1MB))

# A copy that this machine trusts.
$certificate = New-SelfSignedCertificate -Type Custom -Subject $Publisher -KeyUsage DigitalSignature `
    -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddDays(1) `
    -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3', '2.5.29.19={text}')
Export-Certificate -Cert $certificate -FilePath "$env:RUNNER_TEMP\test.cer" | Out-Null
Import-Certificate -FilePath "$env:RUNNER_TEMP\test.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
$signed = Join-Path $env:RUNNER_TEMP 'signed.msix'
Copy-Item $package $signed
Run "$bin\signtool.exe" sign /q /fd SHA256 /sha1 $certificate.Thumbprint $signed
if ($OnlyPack) { Move-Item -Force $signed $Out; exit 0 }

function Shot([string]$name) {
    Add-Type -AssemblyName System.Drawing, System.Windows.Forms
    $area = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $picture = [System.Drawing.Bitmap]::new($area.Width, $area.Height)
    [System.Drawing.Graphics]::FromImage($picture).CopyFromScreen($area.Location, [System.Drawing.Point]::Empty, $area.Size)
    $picture.Save("$Report\$name.png")
}
function Ours { Get-Process Telenok -ErrorAction SilentlyContinue | Where-Object { $_.Path -like '*\WindowsApps\*' } }
function Wait-For([string]$what, [int]$seconds, [scriptblock]$check) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        $found = & $check
        if ($found) { Write-Host "ok: $what"; return $found }
        Start-Sleep -Milliseconds 500
    }
    $wrong.Add("no $what in $seconds s")
}
function Stop-Ours { Ours | Stop-Process -Force; Start-Sleep 2 }

# Installed: the app and the autostart belong to the package, the links of Telegram do not.
Import-Module Appx -UseWindowsPowerShell -WarningAction SilentlyContinue
Add-AppxPackage -Path $signed
$installed = Get-AppxPackage -Name $Identity
$app = "$($installed.PackageFamilyName)!Telenok.TelenokDesktop.Store"
Write-Host "installed: $($installed.PackageFullName)"
Start-Process "shell:AppsFolder\$app"
Wait-For 'the app of the package with its window' 60 { Ours | Where-Object MainWindowHandle -ne 0 } | Out-Null
Start-Sleep 4
Shot 'app'
$data = "$env:LOCALAPPDATA\Packages\$($installed.PackageFamilyName)"
Get-ChildItem $data -Recurse -Depth 4 -Directory | Where-Object Name -like 'Telenok*' | ForEach-Object { Write-Host "data: $($_.FullName.Replace($data, '<package>'))" }
Stop-Ours
$declared = (Get-Content "$($installed.InstallLocation)\AppxManifest.xml" -Raw) -match 'windows\.protocol'
if ($declared) { $wrong.Add('the package declares links') } else { Write-Host 'ok: the package declares no links' }
$task = "HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\$($installed.PackageFamilyName)\TelenokStartupTask"
Wait-For 'the startup task in Windows settings, off by itself' 20 { (Get-ItemProperty $task -ErrorAction SilentlyContinue).State -eq 0 } | Out-Null
Invoke-CommandInDesktopPackage -PackageFamilyName $installed.PackageFamilyName -AppId 'Telenok.TelenokDesktop.Store' `
    -Command "$($installed.InstallLocation)\StartupTask.exe"
Wait-For 'the app by its startup task' 40 { Ours } | Out-Null
Stop-Ours
Remove-AppxPackage -Package $installed.PackageFullName
if (Get-AppxPackage -Name $Identity) { $wrong.Add('the package stays after its removal') }

# The certification: the same kit that Store uses.
$kit = 'C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe'
& $kit reset | Out-Host
& $kit test -appxpackagepath $signed -reportoutputpath "$Report\wack.xml" | Out-Host
Write-Host "appcert ended with $LASTEXITCODE"
if (Test-Path "$Report\wack.xml") {
    $result = [xml](Get-Content "$Report\wack.xml" -Raw)
    Write-Host "overall: $($result.REPORT.OVERALL_RESULT)"
    foreach ($test in $result.SelectNodes('//TEST')) {
        $verdict = $test.RESULT.InnerText.Trim()
        $optional = $test.OPTIONAL -eq 'TRUE'
        Write-Host ('{0,-8} {1}{2}' -f $verdict, $test.NAME, $(if ($optional) { ' (optional)' }))
        if ($verdict -ne 'PASS') {
            $test.SelectNodes('.//MESSAGE') | Select-Object -First 12 | ForEach-Object { Write-Host "           $($_.TEXT)" }
        }
        if ($verdict -eq 'FAIL' -and -not $optional) { $wrong.Add("certification: $($test.NAME)") }
    }
    if ($result.REPORT.OVERALL_RESULT -notin 'PASS', 'WARNING') { $wrong.Add("certification as a whole: $($result.REPORT.OVERALL_RESULT)") }
} else { $wrong.Add('the kit left no report') }

if ($wrong.Count) { $wrong | ForEach-Object { Write-Host "::error::$_" }; exit 1 }
Write-Host 'the package is right'
