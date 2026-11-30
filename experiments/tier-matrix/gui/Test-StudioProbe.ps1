# Independent actual Windows UI Automation; no app-specific test hooks.
param([Parameter(Mandatory=$true)][string]$Cli,[Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class R305Window {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
}
'@
$Output=[IO.Path]::GetFullPath($Output);[IO.Directory]::CreateDirectory($Output)|Out-Null
$Cli=(Resolve-Path -LiteralPath $Cli).Path
$gui=Join-Path $PSScriptRoot 'StudioProbe.ps1'
$script:child=$null
$report=[ordered]@{scope='ORIGINAL_NATIVE_WINDOWS_GUI_CUSTODY_ONLY';result='FAIL';checks=[ordered]@{};canonical_graph_CAS='NOT_RUN';native_renderer='NOT_RUN';physical_workstation='NOT_RUN';other_OS_GUI='NOT_RUN'}
function Assert([bool]$condition,[string]$reason) {if (-not $condition) {throw $reason}}
function Sha([string]$path) {(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()}
function Wait-Until([scriptblock]$probe,[string]$what,[int]$seconds=35) {
  $clock=[Diagnostics.Stopwatch]::StartNew()
  while ($clock.Elapsed.TotalSeconds -lt $seconds) {
    try {$v=& $probe;if ($null -ne $v -and -not ($v -is [bool] -and -not $v)) {return $v}}
    catch [System.Windows.Automation.ElementNotAvailableException] {}
    Start-Sleep -Milliseconds 350
  }
  throw "UI_TIMEOUT: $what"
}
function Get-Window([string]$title) {
  $root=[System.Windows.Automation.AutomationElement]::RootElement
  $c=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ProcessIdProperty,[int]$script:child.Id)
  foreach ($w in $root.FindAll([System.Windows.Automation.TreeScope]::Children,$c)) {if ($w.Current.Name -eq $title) {return $w}}
  return $null
}
function Get-Named($root,[string]$name,$type) {
  $c=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$name)
  $m=@($root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$c)|Where-Object {$_.Current.ControlType -eq $type})
  if ($m.Count -eq 1) {return $m[0]};return $null
}
function Read-Value($e) {$e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value}
function Invoke-Control($e) {
  Assert ($e.Current.IsEnabled) 'ACTUAL_CONTROL_DISABLED'
  $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function App-Window {Wait-Until {Get-Window 'Oneirifact Native Studio Custody Probe'} 'main window'}
function Wait-Readout([string]$name,[string]$expected) {
  Wait-Until {
    $w=Get-Window 'Oneirifact Native Studio Custody Probe'
    if ($w) {$e=Get-Named $w $name ([System.Windows.Automation.ControlType]::Edit);if ($e -and (Read-Value $e) -eq $expected) {return $true}}
    return $false
  } "readout $name"|Out-Null
}
function Capture-App([string]$name) {
  $w=App-Window;$handle=[IntPtr]$w.Current.NativeWindowHandle
  [void][R305Window]::SetForegroundWindow($handle);Start-Sleep -Milliseconds 500
  Assert ([R305Window]::GetForegroundWindow() -eq $handle) 'APP_NOT_FOREGROUND_FOR_SCREENSHOT'
  $r=$w.Current.BoundingRectangle;$bmp=[System.Drawing.Bitmap]::new([int]$r.Width,[int]$r.Height);$gfx=[System.Drawing.Graphics]::FromImage($bmp)
  try {$gfx.CopyFromScreen([int]$r.X,[int]$r.Y,0,0,$bmp.Size);$bmp.Save((Join-Path $Output ($name+'.png')),[System.Drawing.Imaging.ImageFormat]::Png)}
  finally {$gfx.Dispose();$bmp.Dispose()}
}
function Start-App([string]$tag) {
  $arglist=@('-NoProfile','-STA','-File',('"{0}"' -f $gui),'-Cli',('"{0}"' -f $Cli))
  $script:child=Start-Process -FilePath 'powershell.exe' -ArgumentList $arglist -PassThru -RedirectStandardOutput (Join-Path $Output "$tag-app-stdout.txt") -RedirectStandardError (Join-Path $Output "$tag-app-stderr.txt")
  App-Window|Out-Null;Wait-Readout 'Custody status' 'No source loaded'
}
function Stop-App {
  if ($script:child -and -not $script:child.HasExited) {[void]$script:child.CloseMainWindow();if (-not $script:child.WaitForExit(5000)) {$script:child.Kill();$script:child.WaitForExit()}}
  $script:child=$null
}
function File-Dialog([string]$action,[string]$title,[string]$confirm,[string]$path) {
  $w=App-Window
  $button=Wait-Until {Get-Named $w $action ([System.Windows.Automation.ControlType]::Button)} "button $action"
  Invoke-Control $button
  $dialog=Wait-Until {Get-Window $title} "native dialog $title"
  $edit=Wait-Until {
    $c=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
    $m=@($dialog.FindAll([System.Windows.Automation.TreeScope]::Descendants,$c)|Where-Object {$_.Current.AutomationId -in @('1001','1148') -or $_.Current.Name -in @('File name:','File name')})
    if ($m.Count -eq 1) {return $m[0]};return $null
  } 'native file name edit'
  $edit.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue($path)
  $ok=Wait-Until {Get-Named $dialog $confirm ([System.Windows.Automation.ControlType]::Button)} "native dialog button $confirm"
  Invoke-Control $ok;Wait-Until {-not (Get-Window $title)} "dismissed native $title"|Out-Null
}
try {
  Assert ([Environment]::UserInteractive) 'NONINTERACTIVE_WINDOWS_SESSION'
  $raw=[Text.Encoding]::UTF8.GetBytes('{"a":1,"a":2,"name":"Deutsch / ไทย"}'+[char]10)
  $sha256=[Security.Cryptography.SHA256]::Create()
  try {$rawHash=([BitConverter]::ToString($sha256.ComputeHash($raw))).Replace('-','').ToLowerInvariant()} finally {$sha256.Dispose()}
  $envObj=[ordered]@{schema='oneirifact.synthetic-portable/v1';encoding='base64';source_b64=[Convert]::ToBase64String($raw);sha256=$rawHash;required_ops=@('future-tool')}
  $original=[Text.Encoding]::UTF8.GetBytes(($envObj|ConvertTo-Json -Compress)+[char]10)
  $source=Join-Path $Output 'original source.json';$bad=Join-Path $Output 'invalid utf8.json';$dest=Join-Path $Output 'exported exact.json';$occupied=Join-Path $Output 'occupied.json'
  [IO.File]::WriteAllBytes($source,$original);[IO.File]::WriteAllBytes($bad,[byte[]]@(255,254));[IO.File]::WriteAllBytes($occupied,[Text.Encoding]::UTF8.GetBytes('must not change'))
  $expected=Sha $source;$occupiedHash=Sha $occupied;$report.source_sha256=$rawHash;$report.envelope_sha256=$expected
  Start-App 'first';$w=App-Window
  $empty=Get-Named $w 'Export original' ([System.Windows.Automation.ControlType]::Button)
  Assert ($null -ne $empty -and -not $empty.Current.IsEnabled) 'EMPTY_EXPORT_ENABLED'
  File-Dialog 'Open project' 'Open portable source' 'Open' $source
  Wait-Readout 'Custody status' 'READ_ONLY; immutable snapshot captured';Wait-Readout 'Envelope SHA-256' $expected;Wait-Readout 'Raw source SHA-256' $rawHash
  Capture-App '01-import';$report.checks.actual_open_dialog_readonly='PASS'
  [IO.File]::WriteAllBytes($source,[Text.Encoding]::UTF8.GetBytes('{"schema":"changed"}'))
  File-Dialog 'Open project' 'Open portable source' 'Open' $bad
  Wait-Readout 'Custody status' 'Import rejected; previous snapshot retained';Wait-Readout 'Envelope SHA-256' $expected
  Capture-App '02-invalid-preserved';$report.checks.invalid_import_preserves_snapshot='PASS'
  File-Dialog 'Export original' 'Export immutable snapshot' 'Save' $occupied
  Wait-Readout 'Custody status' 'Export rejected; snapshot retained';Assert ((Sha $occupied) -eq $occupiedHash) 'OVERWROTE_EXISTING_DESTINATION'
  $report.checks.occupied_destination_preserved='PASS'
  File-Dialog 'Export original' 'Export immutable snapshot' 'Save' $dest
  Wait-Readout 'Custody status' 'Original snapshot exported';Assert ((Sha $dest) -eq $expected) 'EXPORTED_HASH_MISMATCH'
  Assert ([Convert]::ToBase64String([IO.File]::ReadAllBytes($dest)) -ceq [Convert]::ToBase64String($original)) 'EXPORTED_BYTES_MISMATCH'
  Capture-App '03-export';$report.checks.external_source_mutation_does_not_change_export='PASS';$report.checks.actual_save_dialog_byte_equality='PASS';$report.export_sha256=Sha $dest
  Stop-App;Start-App 'reopen';File-Dialog 'Open project' 'Open portable source' 'Open' $dest
  Wait-Readout 'Custody status' 'READ_ONLY; immutable snapshot captured';Wait-Readout 'Envelope SHA-256' $expected
  Capture-App '04-separate-process-reopen';$report.checks.separate_native_process_reopen='PASS';$report.result='PASS'
} catch {$report.error=$_.Exception.ToString();if ($script:child) {try {Capture-App 'failure'} catch {$report.failure_screenshot_error=$_.Exception.Message}};throw}
finally {Stop-App;$report|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $Output 'native-gui-receipt.json') -Encoding UTF8}
