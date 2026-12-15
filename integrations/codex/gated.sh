#!/bin/sh
# Run a command only if its KeptWord gate passes.
#
#   gated <action> [--param name=value]... [--override REASON] -- <command> [args...]
#   gated send-mailing --param campaign=spring -- python send_mailing.py spring
#
# Any non-zero exit of the gate stops here with that code; the command does not run.
# Other options are refused: --help or --dry-run would exit 0 without a real gate run.
# Set KEPTWORD to the gate command if `kept-word` is not on PATH, for example
# KEPTWORD="python -m keptword". It is split at spaces, so a path must not contain any.

usage() {
  echo "gated: $1; nothing was run" >&2
  echo "gated: usage: gated <action> [--param name=value]... [--override REASON] -- <command> [args...]" >&2
  exit 1
}

# Count the words that belong to the gate (the action and its options) into gate_words.
count_gate_words() {
  case "${1-}" in ""|-*) usage "the first word must be the action" ;; esac
  gate_words=1
  shift
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --) [ "$#" -ge 2 ] || usage "no command after --"
          return ;;
      --param|--override)
          case "${2-}" in ""|-*) usage "$1 needs a value" ;; esac
          gate_words=$((gate_words + 2))
          shift 2 ;;
      *) usage "unexpected '$1' before --" ;;
    esac
  done
  usage "missing '-- <command>'"
}

# run_gate N word...: call the gate with the first N words only. The words stay
# separate arguments all the way, so nothing in them is ever read as shell code.
run_gate() {
  keep="$1"
  shift
  i=0
  total="$#"
  while [ "$i" -lt "$total" ]; do
    [ "$i" -ge "$keep" ] || set -- "$@" "$1"
    shift
    i=$((i + 1))
  done
  set -f
  # shellcheck disable=SC2086  # KEPTWORD may be a command with arguments
  ${KEPTWORD:-kept-word} before "$@"
}

count_gate_words "$@"
action="$1"
run_gate "$gate_words" "$@"
code=$?
shift "$((gate_words + 1))"
if [ "$code" -ne 0 ]; then
  echo "gated: gate '$action' did not pass (exit $code); '$1' was not run" >&2
  exit "$code"
fi

exec "$@"
