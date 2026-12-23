param([Parameter(Mandatory=$true)][string]$g)
$m="$g\Overcooked2_Data\Managed"
Set-Location $PSScriptRoot
& C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe /nologo /nostdlib /noconfig "/r:$m\mscorlib.dll" "/r:$m\System.dll" "/r:$m\System.Core.dll" /target:library /out:StateProbe.dll "/r:$g\BepInEx\core\BepInEx.dll" "/r:$m\UnityEngine.dll" "/r:$m\UnityEngine.CoreModule.dll" "/r:$m\UnityEngine.JSONSerializeModule.dll" "/r:$m\UnityEngine.PhysicsModule.dll" StateProbe.cs Telemetry.cs FastProbe.cs Terrain.cs
if ($LASTEXITCODE) { throw "Build failed" }

