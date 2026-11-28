#!/usr/bin/env bash
# Dev-only stand-in for /usr/sbin/asterisk.
# The real bin/chilemon-rpt wrapper calls `asterisk -rx "rpt ..."`; this answers
# those commands with fake data so the dashboard works without a radio node.

[[ "${1:-}" == "-rx" ]] || { echo "asterisk-mock: only -rx is supported" >&2; exit 1; }

case "${2:-}" in
    "rpt stats "*)
        printf 'System...........................................: ENABLED\n'
        printf 'Nodes currently connected to us..................: 1000, 2000, 3001234\n'
        printf 'Signal on input..................................: %s\n' "$( ((RANDOM % 2)) && echo YES || echo NO )"
        printf 'Keyups today.....................................: %d\n' $((RANDOM % 50))
        printf 'TX time today....................................: %02d:%02d\n' $((RANDOM % 6)) $((RANDOM % 60))
        ;;
    "rpt nodes "*)
        printf 'T1000\nT2000\n*3333\nE3001234\nE3054614\n<NONE>\n'
        ;;
    "rpt fun "*)
        ;;
    *)
        echo "No such command '${2:-}'" >&2
        exit 1
        ;;
esac
