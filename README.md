# Image Stego And Basic Stego analysis

Steganography research platform: hide, extract, and analyze hidden data in images,
audio, and links. Python backend (classical stego library + metrics) and a
client-side React/TypeScript frontend sharing a byte-compatible wire format
(HSTG header + AES-256-GCM + CRC32 + LSB).

## Repository layout

```
Harpocrates/
├── backend/              Python stego library (LSB, adaptive, audio, link, steganalysis, metrics) + FastAPI scaffold
│   └── modules/          the working stego engines (image/audio/link/steganalysis)
│   └── tests/            pytest suite
├── frontend/             Replit pnpm workspace (React 19 + Vite + shadcn/ui)
│   ├── artifacts/harpocrates/   main client-side app (primary UI)
│   ├── artifacts/api-server/    Express 5 (currently GET /api/healthz only)
│   ├── artifacts/mockup-sandbox/ shadcn component sandbox
│   └── lib/              Orval-generated api clients + api-spec (OpenAPI) + Drizzle db client
├── message/              sample payload assets
└── evaluation/           synthetic corpus + benchmarks + results
```

## Remote

The git remote points at a GitHub repository whose name reflects an earlier project
name. The origin URL is configured in `.git/config`.

## Development

- **Backend:** `cd backend && python -m pytest` (Python 3.9, deps in `requirements.txt`).
- **Frontend:** `cd frontend && pnpm install && pnpm dev` (Node 24, pnpm workspace).

Analyze (`/analyze`) runs classical LSB detectors on decoded RGB: chi-square,
sample pair analysis, RS-analysis, primary sets, **sequential Weighted Stego**
(Ker), and a scan for this app’s unencrypted **HSTG v1 header** in the
sequential LSBs. Combined verdict is that header, WS, or two quantitative
detectors. Short typed messages often miss WS but still carry the header.
Offline paired evaluation (not default pytest):

```
python evaluation/generate_lsb_pairs.py
python evaluation/benchmark_sequential_ws.py
```

## Git hygiene

See `.gitignore` for what is intentionally excluded. Local-only by design:

- `.venv/`, `node_modules/`, `**/dist/`, build outputs, caches
- `.env*`, secrets, keys (never commit)
- OS/editor droppings (`.DS_Store`, `.idea/`, `.vscode/`)
- `references/` — external third-party repos, studied locally, never vendored (see below)

## References & credits

The `references/` directory contains third-party repositories cloned **locally for
algorithmic study only** and is **not** tracked in this repo (see `.gitignore`). Full
credit to their authors; license details govern any further use:

| Repo | Author / Org | License | Used for |
|---|---|---|---|
| [openstego](https://github.com/syvaidya/openstego) | The OpenStego Project | GPLv2 ⚠️ | DCT/DWT watermarking algorithms (ideas only — do not copy code) |
| [Steganalysis (GBRAS-Net)](https://github.com/BioAITeam/Steganalysis) | BioAITeam | None ⚠️ | CNN steganalysis research reproduction (study only) |
| [AlphaSteg](https://github.com/bennjordan/AlphaSteg) | bennjordan | None ⚠️ | Audio stego FastAPI app (study only) |
| [videoseal](https://github.com/facebookresearch/videoseal) | Meta / Facebook Research | MIT | Neural image/video watermarking (code-reusable patterns) |
| [javid-steganography](https://github.com/Iman/javid-steganography) | Iman | MIT | Image LSB + Hamming(7,4) ECC (code-reusable patterns) |
| [Aletheia](https://github.com/daniellerch/aletheia) | Daniel Lerch | MIT | Structural LSB detectors (SPA/RS/WS/Triples) — study / validation only; do not copy |
| [sealwatch](https://github.com/uibk-uncover/sealwatch) | UNCOVER / UIBK | MPL-2.0 | WS/SPA/χ²/SPAM/SRM reference — study only; optional future rich-model dependency after license audit |
| [StegExpose](https://github.com/b3dk7/StegExpose) | b3dk7 | Verify before use | Educational LSB-heuristic comparison; not the primary detector |
| [Phasm / phasmcore](https://github.com/cgaffga/phasmcore) | cgaffga | GPL-3.0 ⚠️ | JPEG STDM “Armor” / RS (ideas only — do not copy) |
| [SimpleSteganoDCT](https://github.com/MasonEdgar/DCT-Image-Steganography) | MasonEdgar | MIT | Simple JPEG DCT AC embedding (study) |
| [blind_watermark](https://github.com/guofei9987/blind_watermark) | guofei9987 | MIT | DWT-DCT-SVD blind watermark (study) |
| [StegoForge](https://github.com/Nour833/StegoForge) | Nour833 | Verify before use | Multi-carrier toolkit / JPEG DCT (study) |

**License hygiene policy:** openStego (GPLv2), Phasm (GPL-3.0), and the unlicensed repos may be read for
algorithmic inspiration and cited, but their code must never be copied into this
codebase. Aletheia (MIT) and sealwatch (MPL-2.0) are **reference implementations
only** in v1: sequential WS is reimplemented from Ker’s papers. Do not bundle
Aletheia’s external model repository or pretrained weights without auditing each
artifact. Only MIT-licensed references that we actually copy from (videoseal,
javid-steganography) are treated as code-reusable.

## Compression-proof image module (standalone)

Academic add-on, **not** wired into the live API, unified presets, or HSTG v2
container. Three modes: texture-ordered LSB (PNG), STDM+RS JPEG, BA-QIM fortress.

```bash
cd backend
python stego_cli.py embed --mode dct_robust -c cover.jpg -p secret.txt -o out.jpg -k password
python stego_cli.py extract --mode dct_robust -f out.jpg -k password
python stego_cli.py capacity -c cover.jpg
```

`--mode lossless|dct_robust|fortress`, `--armor lite|standard|max`, `--bits 1-4`.
Embed/capacity print JSON; extract writes payload bytes/text.

Crypto order: payload → CRC-32 → AES-GCM → RS(255,223) → interleave → [repeat] → embed.
Lossless skips RS (PNG is bit-exact). Capacity `raw_bytes` is RGB (`H*W*3*bpc/8`);
grayscale-sized figures in some papers are ~1/3 of that.

```
cd backend && python -m pytest tests/test_compression_proof.py -q
python evaluation/benchmark_compression_proof.py
```

PSNR/SSIM/capacity numbers in the literature column of the benchmark are cited
paper figures, not SLAs. Tests assert this module’s own floors.

## License

This project's own code is provided for academic/portfolio use. Third-party material
retains its upstream license (see table above).
