param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$project = Join-Path $PSScriptRoot "PerfBench/PerfBench.csproj"
$results = Join-Path $PSScriptRoot "results"
New-Item -ItemType Directory -Force -Path $results | Out-Null

function Invoke-BenchmarkSet([int]$SerialSteps, [string]$Name, [bool]$Scaled) {
    $env:PERFBENCH_SERIAL_STEPS = [string]$SerialSteps
    dotnet build $project -c Release | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Build failed for serial phase $SerialSteps." }
    $output = Join-Path $results $Name
    Remove-Item -LiteralPath $output -ErrorAction SilentlyContinue
    foreach ($p in @(1, 2, 4, 8, 16)) {
        if ($Scaled) {
            dotnet run --no-build -c Release --project $project -- $p $p | Out-File -Append -Encoding ascii $output
        } else {
            dotnet run --no-build -c Release --project $project -- $p 1 | Out-File -Append -Encoding ascii $output
        }
        if ($LASTEXITCODE -ne 0) { throw "Benchmark failed at p=$p for $Name." }
    }
}

try {
    Invoke-BenchmarkSet 12000000 "fixed.txt" $false
    Invoke-BenchmarkSet 12000000 "fixed_repeat.txt" $false
    Invoke-BenchmarkSet 48000000 "fixed48.txt" $false
    Invoke-BenchmarkSet 96000000 "fixed96.txt" $false
    Invoke-BenchmarkSet 12000000 "scaled.txt" $true

    & $Python (Join-Path $PSScriptRoot "scaling_analysis.py") (Join-Path $results "fixed.txt") (Join-Path $results "scaled.txt") -o (Join-Path $results "analysis")
    if ($LASTEXITCODE -ne 0) { throw "Analysis failed." }
} finally {
    Remove-Item Env:PERFBENCH_SERIAL_STEPS -ErrorAction SilentlyContinue
}
