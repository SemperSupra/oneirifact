# Source-free WinForms prototype. The unchanged native Go CLI is sole custody authority.
param([Parameter(Mandatory=$true)][string]$Cli)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
if (-not [Environment]::UserInteractive) {throw 'NONINTERACTIVE_WINDOWS_SESSION'}
$Cli=(Resolve-Path -LiteralPath $Cli).Path
$scratch=Join-Path ([IO.Path]::GetTempPath()) ('oneirifact-studio-'+[Guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($scratch)|Out-Null
$script:active=$null
function Digest([string]$Path) {(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()}
function Invoke-Custody([string[]]$Arguments) {
  $lines=& $Cli @Arguments
  $code=$LASTEXITCODE
  $r=($lines -join [Environment]::NewLine)|ConvertFrom-Json
  if ($code -ne 0 -or $r.state -ne 'READ_ONLY' -or $r.renderer -ne 'NOT_QUALIFIED' -or $r.graph_cas -ne 'NOT_IMPLEMENTED') {throw 'NATIVE_CUSTODY_REJECTED'}
  return $r
}
[System.Windows.Forms.Application]::EnableVisualStyles()
$form=[System.Windows.Forms.Form]::new()
$form.Text='Oneirifact Native Studio Custody Probe'
$form.ClientSize=[System.Drawing.Size]::new(700,300)
$form.StartPosition='CenterScreen'
$form.MinimumSize=[System.Drawing.Size]::new(720,340)
$form.MaximizeBox=$false
$heading=[System.Windows.Forms.Label]::new()
$heading.Text='Original source custody - read only'
$heading.Font=[System.Drawing.Font]::new('Segoe UI',15,[System.Drawing.FontStyle]::Bold)
$heading.SetBounds(18,16,650,32)
$form.Controls.Add($heading)
$disclaimer=[System.Windows.Forms.Label]::new()
$disclaimer.Text='No graph editing, renderer, or remote execution authority.'
$disclaimer.SetBounds(18,57,665,25)
$form.Controls.Add($disclaimer)
function Add-Readout([string]$Name,[int]$Y,[string]$Value) {
  $label=[System.Windows.Forms.Label]::new();$label.Text=$Name;$label.SetBounds(18,$Y,150,22);$form.Controls.Add($label)
  $box=[System.Windows.Forms.TextBox]::new();$box.ReadOnly=$true;$box.AccessibleName=$Name;$box.Text=$Value;$box.SetBounds(173,$Y,490,25);$form.Controls.Add($box)
  return $box
}
$status=Add-Readout 'Custody status' 95 'No source loaded'
$hash=Add-Readout 'Envelope SHA-256' 132 ''
$sourceHash=Add-Readout 'Raw source SHA-256' 169 ''
$open=[System.Windows.Forms.Button]::new();$open.Text='Open project';$open.AccessibleName='Open project';$open.SetBounds(18,217,180,40);$form.Controls.Add($open)
$export=[System.Windows.Forms.Button]::new();$export.Text='Export original';$export.AccessibleName='Export original';$export.SetBounds(218,217,180,40);$export.Enabled=$false;$form.Controls.Add($export)
$open.Add_Click({
  $dlg=[System.Windows.Forms.OpenFileDialog]::new();$dlg.Title='Open portable source';$dlg.Filter='JSON files (*.json)|*.json|All files (*.*)|*.*';$dlg.CheckFileExists=$true
  $candidate=$null
  try {
    if ($dlg.ShowDialog($form) -ne [System.Windows.Forms.DialogResult]::OK) {return}
    $candidate=Join-Path $scratch ([Guid]::NewGuid().ToString('N')+'.json')
    $r=Invoke-Custody @('-input',$dlg.FileName,'-export',$candidate)
    if (-not $r.exported -or (Digest $candidate) -ne $r.envelope_sha256) {throw 'SNAPSHOT_MISMATCH'}
    $previous=$script:active
    $script:active=[PSCustomObject]@{Path=$candidate;Digest=$r.envelope_sha256}
    $candidate=$null
    if ($null -ne $previous) {Remove-Item -LiteralPath $previous.Path -Force -ErrorAction SilentlyContinue}
    $hash.Text=$r.envelope_sha256;$sourceHash.Text=[string]$r.source_sha256
    $status.Text='READ_ONLY; immutable snapshot captured';$export.Enabled=$true
  } catch {$status.Text='Import rejected; previous snapshot retained';[Console]::Error.WriteLine($_.Exception.Message)}
  finally {if ($candidate -and (Test-Path -LiteralPath $candidate)) {Remove-Item -LiteralPath $candidate -Force -ErrorAction SilentlyContinue};$dlg.Dispose()}
})
$export.Add_Click({
  if ($null -eq $script:active) {return}
  $dlg=[System.Windows.Forms.SaveFileDialog]::new();$dlg.Title='Export immutable snapshot';$dlg.Filter='JSON files (*.json)|*.json';$dlg.AddExtension=$true;$dlg.DefaultExt='json';$dlg.OverwritePrompt=$false
  try {
    if ($dlg.ShowDialog($form) -ne [System.Windows.Forms.DialogResult]::OK) {return}
    if ((Digest $script:active.Path) -ne $script:active.Digest) {throw 'SNAPSHOT_TAMPERED'}
    $r=Invoke-Custody @('-input',$script:active.Path,'-export',$dlg.FileName)
    if (-not $r.exported -or $r.envelope_sha256 -ne $script:active.Digest -or (Digest $dlg.FileName) -ne $script:active.Digest) {throw 'EXPORT_MISMATCH'}
    $status.Text='Original snapshot exported'
  } catch {$status.Text='Export rejected; snapshot retained';[Console]::Error.WriteLine($_.Exception.Message)}
  finally {$dlg.Dispose()}
})
try {[System.Windows.Forms.Application]::Run($form)}
finally {$form.Dispose();Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue}
