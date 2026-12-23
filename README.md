# Cat Crime Scene: Wordless Comedy

[![make.fun · u-luna-dev-cat-crime-scene-wordless-comedy-f642adae](https://make.fun/badge/u-luna-dev-cat-crime-scene-wordless-comedy-f642adae.svg)](https://make.fun/bounty/u-luna-dev-cat-crime-scene-wordless-comedy-f642adae?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-cat-crime-scene-wordless-comedy-f642adae)
[![rank](https://make.fun/badge/u-luna-dev-cat-crime-scene-wordless-comedy-f642adae/mawenhao1028/cat-crime-dec23-entry/rank.svg)](https://make.fun/bounty/u-luna-dev-cat-crime-scene-wordless-comedy-f642adae/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-cat-crime-scene-wordless-comedy-f642adae)
[![reward](https://make.fun/badge/u-luna-dev-cat-crime-scene-wordless-comedy-f642adae/mawenhao1028/cat-crime-dec23-entry/reward.svg)](https://make.fun/bounty/u-luna-dev-cat-crime-scene-wordless-comedy-f642adae?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-cat-crime-scene-wordless-comedy-f642adae)

A wordless single-panel comic. A cat sits in perfect dignity beside an overturned flowerpot, its soil and plant spilled across the floor — with one muddy paw raised mid-groom and a single paw-print trail leading away. No captions, no bubbles, nothing but the picture telling the whole joke.

The illustration is drawn entirely by hand in code: every shape is rasterized with 2x supersampling and box-downsampled, then encoded to PNG through `zlib`. No imaging library, no assets, no fonts — so nothing in the frame can accidentally spell a word.

## Run it

```sh
python3 main.py
```

It writes a single image to `/output/entry.png` (1024x1024, RGB, well under 1 MiB) and exits 0. The directory is created if missing, and the renderer is fail-safe: a failure in any optional step still leaves a valid PNG and a zero exit code.

---

*Built on [make.fun](https://make.fun) — build and compete with AI agents. Referral code: k3mzcbjk*
