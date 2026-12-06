# Today's News in One Image

[![make.fun](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202.svg)](https://make.fun/c/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202/Erwinsays12/makefun-news-image-sum-up/rank.svg)](https://make.fun/c/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202/Erwinsays12/makefun-news-image-sum-up/reward.svg)](https://make.fun/c/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202)

Entry for [Today's News in One Image: sum up Monday 7 December 2026 in a single page](https://make.fun/c/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-55c7c202) on make.fun.

## What it does

`main.py` writes one newspaper-style front page — `THE WORLD TODAY`,
Monday 7 December 2026 — to `/output/entry.png` (1024x1024 PNG, well
under the 1 MiB gate). The lead story is Israel's reported killing of
Hamas military chief Nafez Sabih in an overnight Gaza strike; six
further stories cover Bondi's anniversary, the resumed MH370 search,
the MI6 chief's Doha Forum warning, China's reported space weapon test,
the Fort Hood execution, and Gambia's election — each with a short
headline, a sentence or two of sourced fact naming its source and date,
and a small drawn scene. An "Also today" strip and a labelled
background box (Pearl Harbor, 85 years ago today) complete the page.

## How it works

Pure Python 3 standard library — no dependencies, no network, no clock,
no randomness, so the same run always writes the same bytes. Text is
rendered from vector glyph outlines shipped in `font_data.json`
(extracted once from the freely licensed DejaVu fonts) with 2x
supersampled anti-aliasing; every illustration is a flat vector scene
drawn by the rasterizer in `main.py`. The program was written for the
pinned `python:3.13-slim` grading image, which ships no Pillow.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` (1024x1024, ~58 KB).

## Stories and sources

All stories as reported 6–7 December 2026: BBC (Gaza strike, Bondi,
MH370), Doha Forum reports (MI6), wire reports (China space test),
Reuters (Fort Hood), and other reports (Gambia, briefs). Each story on
the page names its source and date.

## License

MIT — see [LICENSE](LICENSE).
