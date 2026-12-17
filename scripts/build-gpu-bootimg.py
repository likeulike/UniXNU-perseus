#!/usr/bin/env python3
"""Download GitHub Actions GPU plugin artifact (or use local dir), merge 20H392 trustcache, build payload + bootimg."""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

UNIXNU = Path('/home/unixnu/work/UniXNU')
PERSEUS = Path('/home/unixnu/work/UniXNU-perseus')
UEFI = Path('/home/unixnu/work/uefi-perseus')
OS_PROFILE = 'ios-16.7.16-20H392-unixnu'
OUT_WORK = UNIXNU / 'out/perseus' / OS_PROFILE / 'perseus_ios16_mainline'
BASE_TC = UNIXNU / 'out/ipsw/20H392/20H392-all.darwinboot.trustcache'
KERNELCACHE = UNIXNU / 'out/ipsw/20H392/kernelcache.decompressed'
DTB = Path('/mnt/e/myios/extracted_dtb/boot_dtb_1.dtb')
FD = OUT_WORK / 'firmware/SILICIUM_UEFI.fd'
BOOT_OUT = Path('/mnt/e/myios/perseus-unixnu-ios16-mainline-boot.img')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run-id', help='GitHub Actions run ID to download artifact from')
    p.add_argument('--artifact-dir', type=Path, default=PERSEUS / 'build/gh-gpu-artifact')
    p.add_argument('--reset-data', action='store_true')
    args = p.parse_args()

    art = args.artifact_dir.resolve()
    if args.run_id:
        if art.exists():
            shutil.rmtree(art)
        art.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            'gh', 'run', 'download', args.run_id,
            '--repo', 'likeulike/UniXNU-perseus',
            '-n', 'perseus-gpu-plugin-ios16.7',
            '-D', str(art),
        ], check=True)

    trust_json = next(art.rglob('trust.json'))
    gpu_addon = next(art.rglob('gpu-addon.bin'))
    trust = json.loads(trust_json.read_text())
    hashes = [trust['cdhash'], trust['daemon_cdhash'], trust['turnip_cdhash']]

    merged_tc = art / '20H392-owner-gpu.trustcache'
    subprocess.run([
        'python3', str(UNIXNU / 'scripts/trust-append-module.py'),
        str(BASE_TC), str(merged_tc), *hashes,
    ], check=True)

    import tomllib
    bt = tomllib.loads((PERSEUS / 'board.toml').read_text())
    kline = ' '.join(['gpu-metal=1', 'gpu-addon=1', *[str(x) for x in bt['payload']['kernel_args']]])
    assert len(kline) <= 607, f'kernel_args ({len(kline)} bytes) exceeds XNU BOOT_LINE_LENGTH 607!'
    payload_cmd = [
        'python3', str(UNIXNU / 'unixnu'), 'build', 'payload',
        '--os', OS_PROFILE,
        '--kernelcache', str(KERNELCACHE),
        '--owner-trust-cache', str(merged_tc),
        '--gpu-addon', str(gpu_addon),
        '--kernel-arg', 'gpu-metal=1',
        '--kernel-arg', 'gpu-addon=1',
    ]
    if args.reset_data:
        payload_cmd += ['--kernel-arg', 'data-reset=1']
    subprocess.run(payload_cmd, cwd=str(UNIXNU), check=True)

    boot_cmd = [
        'python3', str(UNIXNU / 'unixnu'), 'bootimg',
        '--os', OS_PROFILE,
        '--uefi', str(UEFI),
        '--fd', str(FD),
        '--dtb', str(DTB),
        '-o', str(BOOT_OUT),
    ]
    subprocess.run(boot_cmd, cwd=str(UNIXNU), check=True)
    print(f'READY: {BOOT_OUT} ({BOOT_OUT.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
