#!/bin/sh
# Run a command only if its KeptWord gate passes.
#
#   gated <action> [kept-word before options...] -- <command> [args...]
#   gated send-mailing --param campaign=spring -- python send_mailing.py spring
#
# Any non-zero exit of the gate stops here with that code; the command does not run.
# Set KEPTWORD to the gate command if `kept-word` is not on PATH
# (for example KEPTWORD="python -m keptword").

if [ "$#" -lt 3 ]; then
  echo "gated: usage: gated <action> [options] -- <command> [args...]" >&2
  exit 1
fi

KEPTWORD="${KEPTWORD:-kept-word}"
action="$1"
shift

gate_args=""
found_separator=0
while [ "$#" -gt 0 ]; do
  if [ "$1" = "--" ]; then
    found_separator=1
    shift
    break
  fi
  gate_args="$gate_args $(printf '%s' "$1" | sed "s/'/'\\\\''/g; s/^/'/; s/\$/'/")"
  shift
done

if [ "$found_separator" -ne 1 ] || [ "$#" -eq 0 ]; then
  echo "gated: missing '-- <command>'; nothing was run" >&2
  exit 1
fi

eval "$KEPTWORD before \"\$action\" $gate_args"
code=$?
if [ "$code" -ne 0 ]; then
  echo "gated: gate '$action' did not pass (exit $code); '$1' was not run" >&2
  exit "$code"
fi

exec "$@"
