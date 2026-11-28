#!/usr/bin/env python3
"""CLI for the standalone CompressionProofSteganography module.

    cd backend
    python stego_cli.py embed --mode dct_robust -c cover.jpg -p secret.txt -o out.jpg -k password
    python stego_cli.py extract --mode dct_robust -f out.jpg -k password
    python stego_cli.py capacity -c cover.jpg
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from modules.image_stego.compression_proof_stego import (
    ARMOR_REPEAT,
    MODES,
    CompressionProofSteganography,
)


def _engine(args) -> CompressionProofSteganography:
    return CompressionProofSteganography(
        mode=getattr(args, "mode", "dct_robust"),
        encryption_key=getattr(args, "key", "") or "",
        bits_per_channel=getattr(args, "bits", 2),
        armor=getattr(args, "armor", "standard"),
        jpeg_quality=getattr(args, "jpeg_quality", 75),
    )


def _read_payload(path: str) -> bytes:
    return Path(path).read_bytes()


def cmd_embed(args) -> int:
    payload = _read_payload(args.payload)
    result = _engine(args).embed(args.cover, payload, args.output)
    print(json.dumps(result, indent=2, default=str))
    return 0


def cmd_extract(args) -> int:
    result = _engine(args).extract(args.file)
    payload = result["payload"]
    try:
        sys.stdout.write(payload.decode("utf-8"))
        if not payload.endswith(b"\n"):
            sys.stdout.write("\n")
    except UnicodeDecodeError:
        sys.stdout.buffer.write(payload)
    return 0


def cmd_capacity(args) -> int:
    print(json.dumps(_engine(args).get_capacity(args.cover), indent=2))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Compression-proof image steganography (standalone academic module)"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_common(p, *, mode_default="dct_robust"):
        p.add_argument(
            "--mode",
            choices=MODES,
            default=mode_default,
            help="lossless | dct_robust | fortress",
        )
        p.add_argument(
            "--armor",
            choices=tuple(ARMOR_REPEAT),
            default="standard",
            help="DCT repetition: lite=1, standard=2, max=4",
        )
        p.add_argument("--bits", type=int, default=2, choices=(1, 2, 3, 4))
        p.add_argument("--jpeg-quality", type=int, default=75, dest="jpeg_quality")

    p_embed = sub.add_parser("embed", help="Hide a payload in a cover image")
    add_common(p_embed)
    p_embed.add_argument("-c", "--cover", required=True)
    p_embed.add_argument("-p", "--payload", required=True)
    p_embed.add_argument("-o", "--output", required=True)
    p_embed.add_argument("-k", "--key", required=True)
    p_embed.set_defaults(func=cmd_embed)

    p_ex = sub.add_parser("extract", help="Recover a payload from a stego image")
    add_common(p_ex)
    p_ex.add_argument("-f", "--file", required=True)
    p_ex.add_argument("-k", "--key", required=True)
    p_ex.set_defaults(func=cmd_extract)

    p_cap = sub.add_parser("capacity", help="Print capacity JSON for a cover")
    add_common(p_cap, mode_default="lossless")
    p_cap.add_argument("-c", "--cover", required=True)
    p_cap.add_argument("-k", "--key", default="")
    p_cap.set_defaults(func=cmd_capacity)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
