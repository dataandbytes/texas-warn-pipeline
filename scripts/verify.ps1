# Opens the report in its own Power BI Desktop window, refreshes it, compares Power BI's answers with
# powerbi/expected.json (worked out separately in Python), and photographs every page.
# Only the window started here is closed. Run setup-tools.ps1 once first.
# -Root checks another build, such as one made by: texas-warn flip <folder>
param([string]$Shots, [string]$Root = (Split-Path $PSScriptRoot))
$root = (Resolve-Path $Root).Path
if (-not $Shots) { $Shots = "$root\docs\images" }
$tools = "$(Split-Path $PSScriptRoot)\.tools"; $project = "$root\powerbi\TexasWARN.pbip"; $report = "$root\powerbi\TexasWARN.Report"
$cli = "$tools\node_modules\@microsoft\powerbi-report-authoring-cli\dist\cli.js"
if (-not (Test-Path $cli)) { throw 'Run scripts\setup-tools.ps1 first' }
[void][Reflection.Assembly]::LoadFrom("$tools\Microsoft.PowerBI.AdomdClient.dll")
$fail = 0; $desktop = $null
$before = @((Get-Process PBIDesktop -EA SilentlyContinue).Id)
if (Get-CimInstance Win32_Process -Filter "Name='PBIDesktop.exe'" | Where-Object { $_.CommandLine -like "*$project*" }) { throw 'The report is open in Power BI Desktop. Save and close it first.' }
try {
    # Parse the model first: Desktop shows a dialog and waits for ever if the text is not valid.
    $bin = @((Get-AppxPackage *PowerBIDesktop* | ForEach-Object InstallLocation), "$env:ProgramFiles\Microsoft Power BI Desktop") | Where-Object { $_ } |
        ForEach-Object { Join-Path $_ 'bin' } | Where-Object { Test-Path "$_\Microsoft.PowerBI.Tabular.dll" } | Select-Object -First 1
    if (-not $bin) { throw 'Power BI Desktop was not found' }
    [AppDomain]::CurrentDomain.add_AssemblyResolve([ResolveEventHandler] { param($s, $e) $p = "$bin\" + ($e.Name -split ',')[0] + '.dll'; if (Test-Path $p) { [Reflection.Assembly]::LoadFrom($p) } })
    $tmdl = [Reflection.Assembly]::LoadFrom("$bin\Microsoft.PowerBI.Tabular.dll").GetType('Microsoft.AnalysisServices.Tabular.TmdlSerializer')
    $parsed = $tmdl.GetMethod('DeserializeDatabaseFromFolder', [type[]]@([string])).Invoke($null, @("$root\powerbi\TexasWARN.SemanticModel\definition"))
    "Model text: ok, $($parsed.Model.Tables.Count) tables"

    Start-Process $project
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do { Start-Sleep 2; $status = node $cli preview $report --host desktop --status } while ("$status" -notmatch 'hasUnsavedChanges' -and $clock.Elapsed.TotalSeconds -lt 60)
    $desktop = Get-CimInstance Win32_Process -Filter "Name='PBIDesktop.exe'" | Where-Object { $before -notcontains $_.ProcessId -and $_.CommandLine -like "*$project*" } | Select-Object -First 1
    if (-not $desktop) { throw 'Power BI Desktop did not open the project' }
    $engine = Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe'" | Where-Object ParentProcessId -eq $desktop.ProcessId | Select-Object -First 1
    if (-not $engine) { throw 'The model did not load. Open the project by hand to read the error message.' }
    $port = (Get-NetTCPConnection -OwningProcess $engine.ProcessId -State Listen | Select-Object -First 1).LocalPort
    $link = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection("Data Source=localhost:$port"); $link.Open()
    function Invoke-Dax($query) {
        $k = $link.CreateCommand(); $k.CommandText = $query; $r = $k.ExecuteReader()
        while ($r.Read()) { $h = [ordered]@{}; 0..($r.FieldCount - 1) | ForEach-Object { $h[$r.GetName($_)] = $r.GetValue($_) }; [pscustomobject]$h }
        $r.Close()
    }
    $db = (Invoke-Dax 'select [CATALOG_NAME] from $SYSTEM.DBSCHEMA_CATALOGS').CATALOG_NAME; $link.ChangeDatabase($db)
    $k = $link.CreateCommand(); $k.CommandText = '{"refresh":{"type":"full","objects":[{"database":"' + $db + '"}]}}'; [void]$k.ExecuteNonQuery(); 'Refresh: ok'

    $errors = @(Invoke-Dax 'SELECT [Name],[ErrorMessage] FROM $SYSTEM.TMSCHEMA_MEASURES WHERE [State]<>1')
    "Measures in error: $($errors.Count)"; if ($errors.Count) { $fail++; $errors | ForEach-Object { "  $($_.Name): $($_.ErrorMessage)" } }

    $wanted = Get-Content "$root\powerbi\expected.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $i = 0; $cells = foreach ($w in $wanted) { "`"$i`", $($w.dax)"; $i++ }
    $row = Invoke-Dax "EVALUATE ROW($($cells -join ', '))"
    $got = @($row.PSObject.Properties.Value); $wrong = 0
    for ($i = 0; $i -lt $wanted.Count; $i++) { if ([long]$got[$i] -ne [long]$wanted[$i].expected) { $wrong++; "  WRONG $($wanted[$i].name): Power BI $($got[$i]), Python $($wanted[$i].expected)" } }
    "Figures matching Python: $($wanted.Count - $wrong) of $($wanted.Count)"; if ($wrong) { $fail++ }

    foreach ($m in (Invoke-Dax 'SELECT [Name] FROM $SYSTEM.TMSCHEMA_MEASURES' | Where-Object Name -like 'Check *').Name) {
        $text = @((Invoke-Dax "EVALUATE ROW(`"r`", [$m])").PSObject.Properties.Value)[0]
        "$m`: $text"; if ("$text"[0] -ne [char]9679) { $fail++ }
    }
    $link.Close()

    New-Item -ItemType Directory -Force $Shots | Out-Null; Start-Sleep 5  # visuals redraw after the refresh
    $start = Get-Date; $n = 0
    do { $n++; $r = node $cli preview $report --host desktop --screenshot $Shots --all-pages --scale 1; if ("$r" -match '"error"') { Start-Sleep 4 } } while ("$r" -match '"error"' -and $n -lt 5)
    $images = @(Get-ChildItem $Shots -Filter *.png | Where-Object LastWriteTime -gt $start); $pages = @(Get-ChildItem "$report\definition\pages" -Directory).Count
    Add-Type -AssemblyName System.Drawing
    foreach ($f in $images) {  # keep only the 16:9 page, without Desktop's filter pane
        $all = [Drawing.Bitmap]::FromFile($f.FullName); $w = $all.Width - 41; $h = [int]($w * 9 / 16); $y = [int](($all.Height - $h) / 2)
        if ($y -ge 0) { $page = $all.Clone([Drawing.Rectangle]::new(0, $y, $w, $h), $all.PixelFormat) } else { $page = $all.Clone() }
        $all.Dispose(); Remove-Item $f.FullName
        $page.Save((Join-Path $Shots (($f.BaseName.ToLower() -replace '[^a-z]+', '-') + '.png'))); $page.Dispose()
    }
    "Page images: $($images.Count) of $pages"; if ($images.Count -lt $pages) { $fail++; "$r" }
}
catch { $fail++; "STOPPED: $($_.Exception.Message)" }
finally { if ($desktop) { Stop-Process -Id $desktop.ProcessId -Force -Confirm:$false } }
if ($fail) { "RESULT: $fail problem(s)"; exit 1 } else { 'RESULT: all checks passed. Now look at the page images.' }
