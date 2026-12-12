# AR Christmas cards

Each card is one flat sheet: greeting, the artwork, and a QR code. Scanning the code opens
`https://kruparellia.github.io/shape-studies-ar/cards/<id>/`; the phone tracks the printed artwork
(MindAR image tracking, in the browser) and the layered model rises out of the card and follows the paper.
`card.usdz` is an iPhone AR Quick Look backup anchored to the same picture.

## Make a new card
1. Put the flat artwork in `tools/cards/art/<id>.jpg` (this is what gets printed and tracked: busy, high-contrast art tracks best).
2. Build the layered model with `build.py` / `build3d.py` (a `.glb` and a `.usdz`, artwork standing upright, front facing +Z, bottom at y = 0).
3. Copy `specs/santa.json` to `specs/<id>.json` and edit it (greeting, paths, `art_width_m` = width of the artwork in the model).
4. `python tools/cards/make_card.py tools/cards/specs/<id>.json`
5. Commit `cards/<id>/` and merge to main. Print `cards/<id>/card-a4.pdf` (or `card-letter.pdf`) at 100%.

Needs Python (pillow, reportlab, qrcode, usd-core) and Node with Playwright Chromium (for compiling the target).
