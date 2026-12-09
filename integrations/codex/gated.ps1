# Run a command only if its KeptWord gate passes (Windows PowerShell).
#
#   .\gated.ps1 <action> [kept-word before options...] --run <command> [args...]
#   .\gated.ps1 send-mailing --param campaign=spring --run python send_mailing.py spring
#
# Inside PowerShell, `--` is consumed by the parser, so the separator here is `--run`
# (`--` still works when the script is started with powershell -File).
#
# Any non-zero exit of the gate stops here with that code; the command does not run.
# Set $env:KEPTWORD to the gate executable if `kept-word` is not on PATH.

$sep = [Array]::IndexOf($args, '--run')
if ($sep -lt 0) { $sep = [Array]::IndexOf($args, '--') }
if ($args.Count -lt 3 -or $sep -lt 1 -or $sep -ge ($args.Count - 1)) {
    [Console]::Error.WriteLine("gated: usage: gated.ps1 <action> [options] --run <command> [args...]; nothing was run")
    exit 1
}

$keptword = if ($env:KEPTWORD) { $env:KEPTWORD } else { 'kept-word' }
$action = $args[0]
$gateArgs = @()
if ($sep -gt 1) { $gateArgs = $args[1..($sep - 1)] }
$command = $args[$sep + 1]
$commandArgs = @()
if ($args.Count -gt $sep + 2) { $commandArgs = $args[($sep + 2)..($args.Count - 1)] }

& $keptword before $action @gateArgs
$code = $LASTEXITCODE
if ($null -eq $code -or $code -ne 0) {
    if ($null -eq $code) { $code = 1 }
    [Console]::Error.WriteLine("gated: gate '$action' did not pass (exit $code); '$command' was not run")
    exit $code
}

& $command @commandArgs
exit $LASTEXITCODE
