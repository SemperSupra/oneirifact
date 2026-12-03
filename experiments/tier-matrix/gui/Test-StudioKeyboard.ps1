# Independent actual Windows keyboard input; UI Automation is observation only.
param([Parameter(Mandatory=$true)][string]$Cli,[Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Text;
public static class R305Window {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
  private delegate bool WindowVisitor(IntPtr handle, IntPtr state);
  [DllImport("user32.dll")] private static extern bool EnumWindows(WindowVisitor visitor, IntPtr state);
  [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr handle, out uint pid);
  [DllImport("user32.dll")] private static extern IntPtr GetWindow(IntPtr handle, uint command);
  [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr handle, uint flags);
  [DllImport("user32.dll")] public static extern IntPtr GetLastActivePopup(IntPtr handle);
  [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr handle);
  [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr handle);
  [DllImport("user32.dll")] private static extern bool IsWindowEnabled(IntPtr handle);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] private static extern int GetWindowText(IntPtr handle, StringBuilder text, int capacity);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] private static extern int GetClassName(IntPtr handle, StringBuilder text, int capacity);

  public sealed class WindowInfo {
    public long Handle { get; set; }
    public uint ProcessId { get; set; }
    public uint ThreadId { get; set; }
    public long Owner { get; set; }
    public long RootOwner { get; set; }
    public string Title { get; set; }
    public string ClassName { get; set; }
    public bool Visible { get; set; }
    public bool Enabled { get; set; }
  }

  public static WindowInfo[] Observe(IntPtr app, int appProcessId) {
    var windows = new List<WindowInfo>();
    EnumWindows(delegate(IntPtr handle, IntPtr state) {
      uint pid;
      uint thread = GetWindowThreadProcessId(handle, out pid);
      IntPtr owner = GetWindow(handle, 4); // GW_OWNER
      IntPtr rootOwner = GetAncestor(handle, 3); // GA_ROOTOWNER
      if (handle != app && pid != (uint)appProcessId &&
          (app == IntPtr.Zero || (owner != app && rootOwner != app))) return true;
      var title = new StringBuilder(256);
      var className = new StringBuilder(128);
      GetWindowText(handle, title, title.Capacity);
      GetClassName(handle, className, className.Capacity);
      windows.Add(new WindowInfo {
        Handle = handle.ToInt64(), ProcessId = pid, ThreadId = thread,
        Owner = owner.ToInt64(), RootOwner = rootOwner.ToInt64(), Title = title.ToString(),
        ClassName = className.ToString(), Visible = IsWindowVisible(handle), Enabled = IsWindowEnabled(handle)
      });
      return windows.Count < 24;
    }, IntPtr.Zero);
    return windows.ToArray();
  }
}
'@
$Output=[IO.Path]::GetFullPath($Output);[IO.Directory]::CreateDirectory($Output)|Out-Null
$Cli=(Resolve-Path -LiteralPath $Cli).Path
$gui=Join-Path $PSScriptRoot 'StudioProbe.ps1'
$script:child=$null
$report=[ordered]@{scope='ORIGINAL_NATIVE_WINDOWS_KEYBOARD_CUSTODY_ONLY';result='FAIL';checks=[ordered]@{};canonical_graph_CAS='NOT_RUN';native_renderer='NOT_RUN';physical_workstation='NOT_RUN';other_OS_GUI='NOT_RUN'}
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
$script:focusTrace=[System.Collections.Generic.List[object]]::new()
function Send-Key([IntPtr]$owner,[string]$keys) {
  Assert ([R305Window]::GetForegroundWindow() -eq $owner) 'KEYBOARD_FOREGROUND_MISMATCH'
  [System.Windows.Forms.SendKeys]::SendWait($keys)
  Start-Sleep -Milliseconds 250
}
function Observe-Focus([IntPtr]$owner,[string]$step) {
  Assert ([R305Window]::GetForegroundWindow() -eq $owner) 'FOCUS_FOREGROUND_MISMATCH'
  $e=[System.Windows.Automation.AutomationElement]::FocusedElement
  Assert ($null -ne $e) 'NO_FOCUSED_ELEMENT'
  $c=$e.Current
  Assert ($c.ProcessId -eq $script:child.Id -and $c.HasKeyboardFocus -and $c.IsEnabled -and $c.IsKeyboardFocusable) 'FOCUS_NOT_ENABLED_APP_CONTROL'
  $script:focusTrace.Add([ordered]@{step=$step;name=$c.Name;automation_id=$c.AutomationId;control_type=$c.ControlType.ProgrammaticName;hwnd=$c.NativeWindowHandle;owner_hwnd=$owner.ToInt64();enabled=$c.IsEnabled;focusable=$c.IsKeyboardFocusable;focused=$c.HasKeyboardFocus})
  return $e
}
function Focus-Key($e) {
  $c=$e.Current
  return ('{0}|{1}|{2}|{3}' -f $c.Name,$c.AutomationId,$c.ControlType.ProgrammaticName,$c.NativeWindowHandle)
}
function Verify-Traversal([bool]$loaded) {
  $w=App-Window;$h=[IntPtr]$w.Current.NativeWindowHandle
  $start=Observe-Focus $h 'cycle-start';$key=Focus-Key $start
  $seen=[System.Collections.Generic.List[string]]::new()
  $names=[System.Collections.Generic.List[string]]::new()
  $seen.Add($key);$names.Add($start.Current.Name)
  $closed=$false
  for($i=0;$i -lt 12;$i++){
    Send-Key $h '{TAB}';$e=Observe-Focus $h 'tab';$k=Focus-Key $e
    if($k -ceq $key){$closed=$true;break}
    Assert (-not $seen.Contains($k)) 'TAB_CYCLE_DUPLICATE'
    $seen.Add($k);$names.Add($e.Current.Name)
  }
  Assert $closed 'TAB_CYCLE_NOT_CLOSED'
  foreach($name in @('Custody status','Envelope SHA-256','Raw source SHA-256','Open project')){Assert ($names.Contains($name)) "KEYBOARD_CONTROL_UNREACHABLE: $name"}
  Assert ($names.Contains('Export original') -eq $loaded) 'DISABLED_EXPORT_TRAVERSAL_MISMATCH'
  for($i=$seen.Count-1;$i -ge 0;$i--){
    Send-Key $h '+{TAB}';$e=Observe-Focus $h 'shift-tab'
    Assert ((Focus-Key $e) -ceq $seen[$i]) 'REVERSE_TAB_ORDER_MISMATCH'
  }
}
function Focus-Button([string]$name) {
  $w=App-Window;$h=[IntPtr]$w.Current.NativeWindowHandle
  for($i=0;$i -lt 12;$i++){
    $e=Observe-Focus $h "seek-$name"
    if($e.Current.Name -ceq $name -and $e.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button){return $h}
    Send-Key $h '{TAB}'
  }
  throw "KEYBOARD_BUTTON_UNREACHABLE: $name"
}
function Literal-Keys([string]$path) {
  $b=[Text.StringBuilder]::new()
  foreach($ch in $path.ToCharArray()){
    if('+^%~(){}[]'.Contains([string]$ch)){[void]$b.Append('{').Append($ch).Append('}')}else{[void]$b.Append($ch)}
  }
  return $b.ToString()
}
function Read-State {
  $w=App-Window
  return (@('Custody status','Envelope SHA-256','Raw source SHA-256')|ForEach-Object {Read-Value (Get-Named $w $_ ([System.Windows.Automation.ControlType]::Edit))}) -join '|'
}
function Assert-Reject([scriptblock]$probe,[string]$reason){
  $rejected=$false
  try {& $probe} catch {if($_.Exception.Message -ceq $reason){$rejected=$true}else{throw}}
  Assert $rejected "NEGATIVE_NOT_REJECTED: $reason"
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
  Start-Sleep -Milliseconds 500
  Assert ([R305Window]::GetForegroundWindow() -eq $handle) 'APP_NOT_FOREGROUND_FOR_SCREENSHOT'
  $r=$w.Current.BoundingRectangle;$bmp=[System.Drawing.Bitmap]::new([int]$r.Width,[int]$r.Height);$gfx=[System.Drawing.Graphics]::FromImage($bmp)
  try {$gfx.CopyFromScreen([int]$r.X,[int]$r.Y,0,0,$bmp.Size);$bmp.Save((Join-Path $Output ($name+'.png')),[System.Drawing.Imaging.ImageFormat]::Png)}
  finally {$gfx.Dispose();$bmp.Dispose()}
}
function Start-App([string]$tag) {
  $arglist=@('-NoProfile','-STA','-File',('"{0}"' -f $gui),'-Cli',('"{0}"' -f $Cli))
  $script:child=Start-Process -FilePath 'powershell.exe' -ArgumentList $arglist -PassThru -RedirectStandardOutput (Join-Path $Output "$tag-app-stdout.txt") -RedirectStandardError (Join-Path $Output "$tag-app-stderr.txt")
  $w=App-Window;[void][R305Window]::SetForegroundWindow([IntPtr]$w.Current.NativeWindowHandle);Start-Sleep -Milliseconds 500;Wait-Readout 'Custody status' 'No source loaded'
}
function Stop-App {
  if ($script:child -and -not $script:child.HasExited) {[void]$script:child.CloseMainWindow();if (-not $script:child.WaitForExit(5000)) {$script:child.Kill();$script:child.WaitForExit()}}
  $script:child=$null
}
function Read-ModalUiTree([IntPtr]$Handle,$Walker) {
  $root=[System.Windows.Automation.AutomationElement]::FromHandle($Handle)
  $queue=[System.Collections.Generic.Queue[object]]::new()
  $queue.Enqueue(@{element=$root;depth=0;parent=-1})
  $nodes=[System.Collections.Generic.List[object]]::new()
  while ($queue.Count -gt 0 -and $nodes.Count -lt 48) {
    $item=$queue.Dequeue()
    $element=$item.element
    $current=$element.Current
    $index=$nodes.Count
    $patterns=@($element.GetSupportedPatterns()|ForEach-Object {$_.ProgrammaticName})
    $nodes.Add([ordered]@{
      depth=$item.depth;parent=$item.parent;name=$current.Name;process_id=$current.ProcessId
      hwnd=$current.NativeWindowHandle;class=$current.ClassName;automation_id=$current.AutomationId
      control_type=$current.ControlType.ProgrammaticName;enabled=$current.IsEnabled;patterns=$patterns
    })
    if ($item.depth -lt 3) {
      $child=$Walker.GetFirstChild($element)
      while ($null -ne $child -and ($nodes.Count + $queue.Count) -lt 48) {
        $queue.Enqueue(@{element=$child;depth=$item.depth+1;parent=$index})
        if (($nodes.Count + $queue.Count) -lt 48) {$child=$Walker.GetNextSibling($child)}
      }
    }
  }
  return $nodes.ToArray()
}
function Capture-ModalTopology {
  $foreground=[R305Window]::GetForegroundWindow()
  if ($null -eq $script:dialogAppHandle) {return}
  $app=$script:dialogAppHandle
  $popup=[R305Window]::GetLastActivePopup($app)
  $windows=@([R305Window]::Observe($app,$script:child.Id))
  $snapshot=[ordered]@{
    action=$script:dialogAction;app_hwnd=$app.ToInt64();foreground_before_invoke=$script:dialogForegroundBefore
    foreground_at_failure=$foreground.ToInt64();last_active_popup=$popup.ToInt64()
    windows=$windows;uia=@()
  }
  $windowsPath=Join-Path $Output 'native-modal-windows.json'
  $snapshot|ConvertTo-Json -Depth 10|Set-Content -LiteralPath $windowsPath -Encoding UTF8
  foreach ($window in @($windows|Where-Object {
    $_.Handle -eq $app.ToInt64() -or ($_.Visible -and
      ($_.Owner -eq $app.ToInt64() -or $_.RootOwner -eq $app.ToInt64() -or
        $_.Title -ceq $script:dialogTitle -or ($_.Handle -eq $popup.ToInt64() -and $_.ProcessId -eq $script:child.Id)))
  }|Select-Object -First 4)) {
    $views=[ordered]@{hwnd=$window.Handle}
    foreach ($view in @('RawViewWalker','ControlViewWalker')) {
      try {
        $walker=if ($view -eq 'RawViewWalker') {
          [System.Windows.Automation.TreeWalker]::RawViewWalker
        } else {
          [System.Windows.Automation.TreeWalker]::ControlViewWalker
        }
        $views[$view]=@(Read-ModalUiTree ([IntPtr]$window.Handle) $walker)
      } catch {$views[$view]=@{error=$_.Exception.Message}}
    }
    $snapshot.uia+=,$views
    $snapshot|ConvertTo-Json -Depth 10|Set-Content -LiteralPath $windowsPath -Encoding UTF8
  }
  $report.modal_topology='native-modal-windows.json'
}
function File-Dialog([string]$action,[string]$title,[string]$confirm,[string]$path) {
  $w=App-Window
  $button=Wait-Until {Get-Named $w $action ([System.Windows.Automation.ControlType]::Button)} "button $action"
  $script:dialogAppHandle=[IntPtr]$w.Current.NativeWindowHandle
  $script:dialogAction=$action
  $script:dialogTitle=$title
  $script:dialogForegroundBefore=[R305Window]::GetForegroundWindow().ToInt64()
  $h=Focus-Button $action
  Send-Key $h ' '
  $dialog=Wait-Until {
    $matches=@([R305Window]::Observe($script:dialogAppHandle,$script:child.Id)|Where-Object {
      $_.Visible -and $_.Enabled -and $_.ProcessId -eq $script:child.Id -and
      $_.Owner -eq $script:dialogAppHandle.ToInt64() -and $_.ClassName -ceq '#32770' -and $_.Title -ceq $title
    })
    if ($matches.Count -eq 1) {
      [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$matches[0].Handle)
    }
  } "native dialog $title"
  $dialogHandle=[IntPtr]$dialog.Current.NativeWindowHandle
  Assert ($dialogHandle -ne [IntPtr]::Zero) 'NATIVE_DIALOG_HANDLE_MISSING'
  $edit=Wait-Until {
    $c=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
    $m=@($dialog.FindAll([System.Windows.Automation.TreeScope]::Descendants,$c)|Where-Object {$_.Current.AutomationId -in @('1001','1148') -or $_.Current.Name -in @('File name:','File name')})
    if ($m.Count -eq 1) {return $m[0]};return $null
  } 'native file name edit'
  if ($confirm -ceq 'Cancel' -and [string]::IsNullOrEmpty($path)) {
    Send-Key $dialogHandle '{ESC}'
  } else {
    $f=Observe-Focus $dialogHandle 'dialog-initial'
    if ((Focus-Key $f) -cne (Focus-Key $edit)) {
      Send-Key $dialogHandle '%n'
      $f=Observe-Focus $dialogHandle 'dialog-filename'
    }
    Assert ((Focus-Key $f) -ceq (Focus-Key $edit)) 'FILENAME_NOT_KEYBOARD_FOCUSED'
    Send-Key $dialogHandle '^a'
    Send-Key $dialogHandle (Literal-Keys $path)
    Assert ((Read-Value $edit) -ceq $path) 'KEYBOARD_FILENAME_MISMATCH'
    if ($confirm -ceq 'Cancel') {Send-Key $dialogHandle '{ESC}'} else {Send-Key $dialogHandle '{ENTER}'}
  }
  Wait-Until {-not [R305Window]::IsWindow($dialogHandle)} "dismissed native $title"|Out-Null
  $restored=Observe-Focus $script:dialogAppHandle 'dialog-dismissed'
  Assert ($restored.Current.Name -ceq $action) 'DIALOG_FOCUS_NOT_RESTORED'
  $script:dialogAppHandle=$null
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
  Verify-Traversal $false
  $report.checks.disabled_export_skipped_and_reverse_tab='PASS'
  $before=Read-State
  File-Dialog 'Open project' 'Open portable source' 'Cancel' ''
  Assert ((Read-State) -ceq $before) 'EMPTY_CANCEL_CHANGED_STATE'
  $report.checks.empty_open_escape='PASS'
  Assert-Reject {Assert ((Observe-Focus ([IntPtr](App-Window).Current.NativeWindowHandle) 'negative-focus').Current.Name -ceq 'not-an-actual-control') 'WRONG_FOCUS'} 'WRONG_FOCUS'
  Assert-Reject {Assert ((Sha $source) -ceq ('0'*64)) 'WRONG_DIGEST'} 'WRONG_DIGEST'
  $report.checks.focus_and_digest_negative_controls='PASS'
  File-Dialog 'Open project' 'Open portable source' 'Open' $source
  Wait-Readout 'Custody status' 'READ_ONLY; immutable snapshot captured';Wait-Readout 'Envelope SHA-256' $expected;Wait-Readout 'Raw source SHA-256' $rawHash
  Capture-App '01-import';$report.checks.actual_open_dialog_readonly='PASS'
  Verify-Traversal $true
  $report.checks.loaded_export_and_readouts_keyboard_reachable='PASS'
  $before=Read-State
  File-Dialog 'Open project' 'Open portable source' 'Cancel' ''
  Assert ((Read-State) -ceq $before) 'LOADED_OPEN_CANCEL_CHANGED_STATE'
  File-Dialog 'Export original' 'Export immutable snapshot' 'Cancel' $dest
  Assert ((Read-State) -ceq $before) 'SAVE_CANCEL_CHANGED_STATE'
  Assert (-not (Test-Path -LiteralPath $dest)) 'SAVE_CANCEL_CREATED_OUTPUT'
  $report.checks.loaded_open_and_save_escape_preserve_snapshot='PASS'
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
} catch {$report.error=$_.Exception.ToString();if ($script:child) {try {Capture-ModalTopology} catch {$report.modal_topology_error=$_.Exception.Message};try {Capture-App 'failure'} catch {$report.failure_screenshot_error=$_.Exception.Message}};throw}
finally {Stop-App;@($script:focusTrace.ToArray())|ConvertTo-Json -Depth 6|Set-Content -LiteralPath (Join-Path $Output 'keyboard-focus-trace.json') -Encoding UTF8;$report|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $Output 'native-keyboard-receipt.json') -Encoding UTF8}
