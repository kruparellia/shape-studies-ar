# AR Christmas cards (one QR for everything)

Everyone gets the same printed sheet: "Merry Christmas" + a festive pattern with one QR code in the middle.
The QR opens the base site `https://kruparellia.github.io/shape-studies-ar/cards/`, where you pick a piece.
The AR page tracks the printed pattern in the phone browser (MindAR) and the piece rises out of the paper and
follows it as the card moves. `card.usdz` per piece is an iPhone AR Quick Look backup anchored to the same pattern.

## Add a piece (the printed sheet never changes)
1. Build the layered model with `build.py` / `build3d.py` (a `.glb` and a `.usdz`; artwork upright, front facing +Z, bottom at y = 0).
2. Put a menu picture in `tools/cards/art/<id>.jpg`.
3. Copy `specs/santa.json` to `specs/<id>.json` and edit it (title, blurb, paths, `art_width_m` = artwork width in the model).
4. `python tools/cards/make_cards.py <id>`  (updates `cards/p/<id>/` and `cards/pieces.json`)
5. Commit and merge to main.

`python tools/cards/make_cards.py --sheet` redraws the sheet and its tracking target; do that only if you are happy
to reprint, because old printed sheets stop tracking.

Needs Python (pillow, reportlab, qrcode, usd-core) and Node with Playwright Chromium (compiles the target).
