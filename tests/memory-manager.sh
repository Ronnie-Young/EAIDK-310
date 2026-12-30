#!/bin/bash
# Bash/awk fixtures, including simulated sysfs files in a private temporary directory.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=board/devices/eaidk-310/overlay/usr/local/bin/set-memory
source board/devices/eaidk-310/overlay/usr/local/bin/set-memory
ram=1048576
expect() {
    if [[ $1 != "$2" ]]; then
        echo "Expected '$2', got '$1' at line ${BASH_LINENO[0]}" >&2
        exit 1
    fi
}
settings() { defaults; options "$@"; resolve; }
reject() {
    if (settings "$@") >/dev/null 2>&1; then die "Accepted invalid settings $*"; fi
}
settings
expect "$mode $zbytes $limit_bytes $tendency" 'zram 536870912 0 100'
settings --mode hybrid --swap 75% --zram 256MiB --zram-limit 128M --swappiness 120
expect "$has_disk $has_zram $disk_mib $zbytes $limit_bytes $tendency" '1 1 768 268435456 134217728 120'
settings --mode disk --swap 1GiB
expect "$disk_mib $has_zram $tendency" '1024 0 60'
settings --mode zswap --zswap 128MiB --swap 50%
expect "$has_disk $has_zram $pool_pct $disk_mib" '1 0 12 512'
settings --mode off
expect "$has_disk $has_zram" '0 0'
ram=983040
settings --mode zswap --zswap 128M --disk 1G
expect "$pool_pct $disk_mib" '13 1024'
settings --mode zswap --zswap 10% --swap 50%
expect "$pool_pct $disk_mib" '10 480'
settings --mode zram --zram 75% --zram-limit 25%
expect "$zbytes $limit_bytes" '754974720 251658240'
expect "$(plan | grep 'logical')" '  ZRAM      75% -> 720.00 MiB logical, LZ4, priority 100'
for invalid in 0 0% -1M 1.5GiB 100000G 12TB 01M "\$(false)" '1+1M' $'50%\nmode=off'; do
    reject --zram "$invalid"
done
reject --mode zswap --zswap 51%
reject --zswap 1M
reject --mode zswap --zswap 0%
reject --zram 201%
reject --zram 16M --zram-limit 24M
reject --swap 5G
reject --swap /dev/mmcblk0
reject --swappiness 201
reject --swappiness 'a[1]'
reject --mode unknown
reject --mode
reject --typo 50%
input='104857600 41943040 62914560 0 0 0 0 33 0'
report=$(stats <<< "$input")
[[ $report == *'Compression 2.50:1'* && $report == *'saving 40.00 MiB (+40.0%)'* ]]
[[ $(stats <<< '0 0 0 0') == *'ratio unavailable'* ]]
[[ $(stats <<< '1048576 1048576 2097152 0') == *'saving -1.00 MiB'* ]]
settings --mode hybrid --zram 60% --swap 768MiB --zram-limit 300M --zswap 18% --swappiness 42
saved=$(write_settings)
defaults
read_settings <<< "$saved"
resolve
expect "$(write_settings)" "$saved"
expect "$disk_mib $tendency $pool_pct" '768 42 18'
if (read_settings <<< 'bad_key=128M') 2>/dev/null; then die 'Unknown key accepted'; fi
original='KERNEL_CMDLINE="rootwait quiet console=ttyS2,1500000 cma=384M"'
updated=$(rewrite_cma 128M <<< "$original")
expect "$updated" 'KERNEL_CMDLINE="rootwait quiet console=ttyS2,1500000 cma=128M"'
expect "$(rewrite_cma default <<< "$updated")" 'KERNEL_CMDLINE="rootwait quiet console=ttyS2,1500000"'
if rewrite_cma 128M <<< 'KERNEL_CMDLINE="quiet"' >/dev/null; then die 'Unsafe boot edit accepted'; fi
# Explicit presets and destructive-operation interlocks.
settings --mode A
expect "$mode $has_zram $has_disk" 'hybrid 1 1'
settings --mode B
expect "$mode $has_zram $has_disk" 'zswap 0 1'
id1=aa11bb22-0000-4444-a123-0123456789ab
id2=aa11bb22-0000-4444-a123-0123456789ac
reject --mode C
reject --mode C --backing /dev/mmcblk0
reject --mode C --backing "$id1" --budget 0M
reject --mode C --backing "$id1" --budget 5GiB
reject --mode C --backing "$id1" --swap 128M
reject --mode A --backing "$id1"
settings --mode C --backing "$id1" --budget 10%
expect "$mode $has_zram $has_disk $wb_pages" 'writeback 1 0 24576'
[[ $(plan) == *'EXPERIMENTAL'* ]]
if (confirm_writeback) 2>/dev/null; then die 'Missing confirmation accepted'; fi
confirmation=$id2
if (confirm_writeback) 2>/dev/null; then die 'Wrong PARTUUID accepted'; fi
settings --mode C --backing "$id1" --confirm-writeback "$id1"
confirm_writeback
expect "$wb_pages $approved" "16384 $id1"
saved=$(write_settings)
defaults
read_settings <<< "$saved"
resolve
expect "$approved $backing $mode" "$id1 $id1 writeback"
if (confirm_writeback) 2>/dev/null; then die 'Previous approval reused on save'; fi
expect "$(partition_for_uuid <<< "/dev/test1 part $id1")" '/dev/test1'
if partition_for_uuid <<< "/dev/test1 disk $id1"; then die 'Accepted whole disk'; fi
if partition_for_uuid <<< "/dev/test1 part $id1
/dev/test2 part $id1"; then die 'Accepted duplicate UUID'; fi
blank="part 0 EAIDK-ZRAM $id1 134217728"
validate_partition "$blank" '' '' ''
expect_rejection() {
    if (validate_partition "$@") 2>/dev/null; then die "Accepted unsafe partition $*"; fi
}
expect_rejection "$blank" /boot '' ''
expect_rejection "$blank" '' claimed ''
expect_rejection "$blank" '' '' ext4
expect_rejection "$blank" '' '' swap
expect_rejection "part 1 EAIDK-ZRAM $id1 134217728" '' '' ''
expect_rejection "part 0 other-label $id1 134217728" '' '' ''
expect_rejection "part 0 EAIDK-ZRAM $id2 134217728" '' '' ''
expect_rejection "part 0 EAIDK-ZRAM $id1 67108864" '' '' ''
[[ $(stats 1 <<< "$input") != *"estimated saving"* ]]

# Fake every sysfs node in a private temporary directory. Never activate swap.
(
    zdev=$(mktemp -d)
    wb_mark=$zdev/marker
    trap 'rm -f -- "$zdev"/*; rmdir "$zdev"' EXIT
    for knob in backing_dev compressed_writeback writeback_limit_enable writeback_limit idle writeback; do
        : > "$zdev/$knob"
    done
    check_backing() { wb_node=/dev/test1; }
    systemctl() { expect "$*" '--no-block stop eaidk-memory-writeback.timer'; }
    boot_seconds() { echo "$simulated_time"; }
    if (approved=$id2 setup_writeback) 2>/dev/null; then die 'Accepted changed UUID at boot'; fi
    [[ ! -s $zdev/backing_dev ]]
    setup_writeback
    expect "$(cat "$zdev/compressed_writeback")" 1
    expect "$(cat "$zdev/writeback_limit")" 16384
    simulated_time=300
    mark_idle
    expect "$(cat "$zdev/idle")" all
    simulated_time=1199
    writeback_tick
    [[ ! -s $zdev/writeback ]]
    simulated_time=1200
    echo 0 > "$zdev/writeback_limit_enable"
    if (writeback_tick) 2>/dev/null; then die 'Disabled budget accepted'; fi
    echo 1 > "$zdev/writeback_limit_enable"
    echo /dev/test2 > "$zdev/backing_dev"
    if (writeback_tick) 2>/dev/null; then die 'Device changed during boot'; fi
    echo /dev/test1 > "$zdev/backing_dev"
    writeback_tick
    expect "$(cat "$zdev/writeback")" type=idle
    : > "$zdev/writeback"
    simulated_time=2100
    echo 0 > "$zdev/writeback_limit"
    writeback_tick
    [[ ! -f $wb_mark && ! -s $zdev/writeback ]]
)
options --mode zram
resolve
expect "$backing$approved" ''
[[ $(write_settings) != *'approved='* ]]
echo 'PASS  A/B/C selection, device checks, consent, idle window and writeback budget'
# Drive both menu layouts with synthetic state. Stub all writes, hardware
# queries and locks, including the partition check on C's review screen.
(
    config=/dev/null/missing
    board=/dev/null/missing
    disabled=/dev/null/missing
    zdev=/dev/null
    pool=/dev/null
    lock_board() { :; }
    save() {
        if [[ $mode == writeback ]]; then confirm_writeback; fi
        printf 'SAVED %s %s %s %s %s %s\n' "$mode" "$zram" "$limit" "$disk" "$pool_pct" "$tendency"
    }
    set_cma() { echo "CMA-SAVED $1"; }
    check_backing() { wb_node=/dev/test1; }
    lsblk() { echo 'Test partition'; }
    status() { echo 'Test statistics'; }
    snapshot() {
        meters <<< $'MemTotal: 983040\nMemAvailable: 589824\nSwapTotal: 491520\nSwapFree: 442368\nCmaTotal: 131072\nCmaFree: 117760'
        printf '\n  Active     %s\n' "$(active_policy <<< "Filename Type Size Used Priority
/dev/zram0 partition 491520 49152 100
$swapfile file 524288 0 10")"
    }
    expect "$(active_policy <<< Filename)" Off
    expect "$(active_policy <<< $'Filename\n/dev/other partition')" 'External or mixed'
    menu() { TERM=dumb NO_COLOR=1 COLUMNS=$1 interactive <<< "$2"; }
    for width in 40 80; do
        screen=$(menu "$width" Q)
        [[ $screen == *'SET MEMORY'*'384'*'40%'*'10%'*'Active     A / Hybrid'*'Next boot  ZRAM 50%'* ]]
        [[ $screen == *'* [1] ZRAM only'*'[C] Writeback'*'EXPERIMENTAL'* && $screen != *$'\033'* ]]
        awk -v max="$width" 'length>max || NR>24 {exit 1}' <<< "$screen"
    done
    compact=1 accent='' normal=''
    [[ $(meters <<< $'MemTotal: 983040\nMemAvailable: 983040\nSwapTotal: 0') == *'SWAP  Off'* ]]
    screen=$(menu 80 $'x\n?\n\ns\n\na\n75%\nq\n1\n\n\n\nno\nm\n2\nno\nr\n\nq')
    [[ $screen == *'Unknown key'*'Quick guide'*'Test statistics'*'ZRAM logical size [50%]'* ]]
    [[ $screen == *'Proposed   ZRAM 50%'* && $screen != *'SAVED'* ]]
    screen=$(menu 80 $'A\n201%\n75%\nnone\n1GiB\n201\nauto\nyes\nq')
    [[ $screen == *'Error: ZRAM'*'Error: Swappiness'*'SAVED hybrid 75% none 1GiB 10 60'* ]]
    screen=$(menu 40 $'b\n50%\n128MiB\n70\nyes\nM\nbad\n128M\nyes\nq')
    [[ $screen == *'SAVED zswap 50% none 50% 13 70'*'CMA-SAVED 128M'* ]]
    screen=$(menu 40 $'5\nyes\nr\nyes\nq')
    [[ $screen == *'SAVED off'*'SAVED zram 50% none 512MiB 10 100'* ]]
    draft=$'C\n'"$id1"$'\n\n\n\n\n'
    screen=$(menu 80 "$draft$id2"$'\nyes\nq')
    [[ $screen == *'EXPERIMENTAL / DATA LOSS'*'UUID mismatch'* && $screen != *'SAVED'* ]]
    screen=$(menu 80 "$draft$id1"$'\nno\nq')
    [[ $screen != *'SAVED'* ]]
    screen=$(menu 80 "$draft$id1"$'\nyes\nq')
    [[ $screen == *'DATA LOSS on /dev/test1'*'SAVED writeback'* ]]
    keys=1 index=0 focus=1
    ui_choice <<< $'\033[A'
    expect "$index" 5
    ui_choice <<< $'\033[B'
    expect "$index" 0
    ui_choice <<< ''
    expect "$choice" 1
    saved_settings='stale settings'
    if (ui_commit) >/dev/null 2>&1; then die 'Stale menu overwrote changed settings'; fi
)
overlay=board/devices/eaidk-310/overlay
units=$overlay/etc/systemd/system
[[ -x $overlay/usr/local/bin/set-memory ]] || die 'The built-in set-memory command must be executable'
grep -Fxq 'Wants=eaidk-memory.service' "$units/multi-user.target.d/30-eaidk-memory.conf"
grep -Fxq 'ExecStart=/usr/local/bin/set-memory boot' "$units/eaidk-memory.service"
grep -Fxq 'ExecStart=/usr/local/bin/set-memory writeback-tick' "$units/eaidk-memory-writeback.service"
echo 'PASS  set-memory menu, arrows, 40/80 columns, retry, cancel, confirmation and service paths'
if (( $# )); then
    [[ $# == 1 && -s $1 ]] || die 'Expected one rootfs manifest'
    for installed in usr/local/bin/set-memory etc/systemd/system/eaidk-memory.service \
        etc/systemd/system/eaidk-memory-writeback.service etc/systemd/system/eaidk-memory-writeback.timer \
        etc/systemd/system/multi-user.target.d/30-eaidk-memory.conf; do
        grep -Fq "$installed" "$1" || die "Image missing $installed"
    done
    echo 'PASS  image includes memory utility, service and activation drop-in'
fi
echo 'PASS  memory profiles, bounds, status accounting and CMA text fixtures'
(
    swapdev=/dev/test-swap
    partition_mib=768
    settings --mode A
    expect "$disk $disk_mib" '768MiB 768'
    [[ $(plan) == *'/dev/test-swap'*'Dedicated swap partition'* ]]
    reject --mode A --swap 1G
    settings --mode B --zswap 10%
    expect "$has_disk $pool_pct" '1 10'
    settings --mode off
    expect "$has_disk" 0
)
echo 'PASS  dedicated swap keeps installation size and respects policy'
