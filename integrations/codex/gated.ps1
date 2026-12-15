# Run a command only if its KeptWord gate passes (Windows PowerShell).
#
#   .\gated.ps1 <action> [--param name=value]... [--override REASON] --run <command> [args...]
#   .\gated.ps1 send-mailing --param campaign=spring --run python send_mailing.py spring
#
# Inside PowerShell, `--` is consumed by the parser, so the separator here is `--run`
# (`--` still works when the script is started with powershell -File).
#
# Any non-zero exit of the gate stops here with that code; the command does not run.
# Other options are refused: --help or --dry-run would exit 0 without a real gate run.
# Set $env:KEPTWORD to the gate command if `kept-word` is not on PATH, for example
# "python -m keptword". It is split at spaces unless the whole value is an existing command.

function Stop-Gated([string]$message) {
    [Console]::Error.WriteLine("gated: $message; nothing was run")
    [Console]::Error.WriteLine("gated: usage: gated.ps1 <action> [--param name=value]... [--override REASON] --run <command> [args...]")
    exit 1
}

if ($args.Count -lt 1 -or "$($args[0])" -match '^(-|$)') { Stop-Gated 'the first word must be the action' }
$action = "$($args[0])"
$gateArgs = @($action)
$i = 1
while ($i -lt $args.Count -and $args[$i] -cne '--run' -and $args[$i] -cne '--') {
    $option = "$($args[$i])"
    if ($option -cne '--param' -and $option -cne '--override') { Stop-Gated "unexpected '$option' before --run" }
    $value = if ($i + 1 -lt $args.Count) { "$($args[$i + 1])" } else { '' }
    if ($value -match '^(-|$)') { Stop-Gated "$option needs a value" }
    $gateArgs += $option, $value
    $i += 2
}
if ($i -ge $args.Count - 1) { Stop-Gated "missing '--run <command>'" }
# Windows PowerShell does not escape quotes for programs: such a value could turn into extra options.
foreach ($word in $gateArgs) {
    if ($word.Contains('"') -or $word.EndsWith('\')) { Stop-Gated 'a value must not contain a double quote or end with a backslash' }
}
$command = $args[$i + 1]
$commandArgs = @()
if ($args.Count -gt $i + 2) { $commandArgs = $args[($i + 2)..($args.Count - 1)] }

$gate = @(if ($env:KEPTWORD) { $env:KEPTWORD } else { 'kept-word' })
if (-not (Get-Command $gate[0] -ErrorAction SilentlyContinue)) { $gate = @(-split $gate[0]) }
if ($gate.Count -eq 0 -or -not (Get-Command $gate[0] -ErrorAction SilentlyContinue)) {
    Stop-Gated 'the gate command was not found (install kept-word or set KEPTWORD)'
}
$gateArgs = @($gate | Select-Object -Skip 1) + 'before' + $gateArgs

# Forget the exit code of whatever ran earlier in this session: only the gate's own answer counts.
$global:LASTEXITCODE = $null
& $gate[0] @gateArgs
$code = $global:LASTEXITCODE
if ($null -eq $code -or $code -ne 0) {
    if ($null -eq $code) { $code = 1 }
    [Console]::Error.WriteLine("gated: gate '$action' did not pass (exit $code); '$command' was not run")
    exit $code
}

$global:LASTEXITCODE = $null
& $command @commandArgs
$succeeded = $?
if ($null -ne $global:LASTEXITCODE) { exit $global:LASTEXITCODE }
if ($succeeded) { exit 0 } else { exit 1 }
