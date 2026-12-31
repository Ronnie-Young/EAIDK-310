# shellcheck shell=sh
# Only interactive SSH login shells. Leave scp, SFTP and remote commands alone.
case $- in
    *i*) if [ -n "${SSH_TTY:-}" ] && [ -t 1 ] && [ ! -e "$HOME/.hushlogin" ]; then
             /usr/local/bin/board-status 2>/dev/null || :
         fi ;;
esac
