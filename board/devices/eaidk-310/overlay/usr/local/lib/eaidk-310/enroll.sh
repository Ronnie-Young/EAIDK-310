#!/bin/bash
# Invoked only by the two local getty services, before agetty displays login.
set -eu
case "$1" in
    tty1|ttyS2) tty="/dev/$1" ;;
    *) exit 1 ;;
esac
state=/var/lib/eaidk-310
ready=$state/password-set
[[ ! -e "$ready" ]] || exit 0
install -d -m 0700 "$state"
if id ubuntu >/dev/null 2>&1; then
    account=ubuntu
elif id debian >/dev/null 2>&1; then
    account=debian
else
    echo "Cannot find the image account" >&2
    exit 1
fi

[[ -c "$tty" ]] || exit 1
exec 0<>"$tty" 1>&0 2>&1
exec 9>"$state/console.lock"
printf '\nEAIDK-310 | Press Enter to set the password for %s on this console.\n' "$account"
while [[ ! -e "$ready" ]]; do
    if ! IFS= read -r -t 2; then
        sleep 1
        continue
    fi
    if ! flock -n 9; then
        echo 'Setup is in progress on the other console.'
        continue
    fi
    [[ ! -e "$ready" ]] || exit 0
    if passwd "$account"; then
        if [[ -f /etc/lightdm/lightdm.conf.d/80-eaidk-310.conf ]]; then
            systemctl set-default graphical.target
        fi
        touch "$ready"
        echo 'Password set. Log in with the password you chose.'
        if [[ -f /etc/lightdm/lightdm.conf.d/80-eaidk-310.conf ]]; then
            systemctl --no-block start lightdm.service
        fi
        exit 0
    fi
    flock -u 9
    echo 'Password unchanged. Press Enter to retry.'
done
