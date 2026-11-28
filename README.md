<p align="right">
  <b>English</b> | <a href="README.vi.md">Tiếng Việt</a>
</p>

# Cross+ Invert

Minimalist **cross (`+`)** Windows cursor pack featuring true **1bpp hardware XOR screen inversion**, **60 FPS `.ani` animations** (`JifRate = 1`, the native Windows maximum), and **5 embedded DPI sizes** (`32, 48, 64, 96, 128 px`).

![Cross+ Invert 1920x1080 Preview](CrossPlus-Invert/previews/preview_1920x1080.gif)

<details>
<summary><b>Preview: High-Contrast Outlined Variant (CrossPlus-Invert-Outlined)</b></summary>

![Cross+ Invert Outlined 1920x1080 Preview](CrossPlus-Invert-Outlined/previews/preview_1920x1080.gif)

</details>

---

## Features

- **True Hardware XOR Inversion** — Encoded as native Windows 1bpp monochrome (`AND=1, XOR=1`) masks, automatically inverting whatever color is beneath the cursor (black on light UI, white on dark UI, complementary colors on vivid backgrounds).
- **60 FPS Native `.ani` Animations** — Runs at `JifRate = 1` (1/60s per frame, 48–60 frames per loop) — **3× smoother** than Windows 11's default Aero cursors (`JifRate = 3`, 20 FPS).
- **Multi-DPI Razor Sharp** — Every `.cur` and every `.ani` frame embeds `32, 48, 64, 96, 128 px` analytical pixel-snapped bitmaps for crisp rendering at 100%–400% Windows DPI scaling.
- **2 Included Variants**:
  1. **`CrossPlus-Invert/`** *(Recommended)* — Pure 100% XOR invert with identical stroke weight on both light and dark themes.
  2. **`CrossPlus-Invert-Outlined/`** — 1px inverted core with a crisp 1px black outline (like native Windows `cross_i.cur`), remaining visible even over exact 50% mid-gray (`#808080`).

---

## Included Cursors (17 Windows Roles)

| File | Windows Role | Type | Description |
|---|---|---|---|
| `normal.cur` | Normal Select | `.cur` | Minimal symmetric `+` crosshair, hotspot at exact center |
| `working.ani` | Working in Background | `.ani` | Steady `+` with smooth sweeping orbital arc (48f @ 60fps) |
| `busy.ani` | Busy | `.ani` | Eased 90° rotating `+ ↔ ×` with 4 steady corner dots (48f @ 60fps) |
| `link.ani` | Link Select | `.ani` | Steady `+` framed by breathing corner focus brackets (48f @ 60fps) |
| `help.ani` | Help Select | `.ani` | Steady `+` with gently floating `?` badge (60f @ 60fps) |
| `precision.cur` | Precision Select | `.cur` | Razor-thin 1px surgical reticle `+` with open center & pixel dot |
| `text.cur` | Text Select | `.cur` | Clean I-beam with subtle central `+` tick |
| `move.cur` | Move | `.cur` | 4-way `+` directional arrows |
| `unavailable.cur` | Unavailable | `.cur` | Minimal circle with rotated `×` |
| `vertical.cur` | Vertical Resize | `.cur` | Vertical double arrow with horizontal `+` crossbar |
| `horizontal.cur` | Horizontal Resize | `.cur` | Horizontal double arrow with vertical `+` crossbar |
| `diagonal1.cur` | Diagonal Resize 1 (`\`) | `.cur` | NW–SE double arrow with perpendicular center cross tick |
| `diagonal2.cur` | Diagonal Resize 2 (`/`) | `.cur` | NE–SW double arrow with perpendicular center cross tick |
| `alternate.cur` | Alternate Select | `.cur` | Upward-pointing `+` arrow (hotspot at top tip) |
| `handwriting.cur` | Handwriting | `.cur` | Minimalist diagonal stylus pen with `+` accent |
| `pin.cur` | Location Select | `.cur` | Steady `+` with minimal geometric map pin |
| `person.cur` | Person Select | `.cur` | Steady `+` with minimal user silhouette |

---

## Installation

### Option 1 — One-Command PowerShell Install (No Admin Required, Instant Apply)

Run inside your preferred variant folder (`CrossPlus-Invert` or `CrossPlus-Invert-Outlined`):

```powershell
powershell -ExecutionPolicy Bypass -File .\CrossPlus-Invert\Apply-Cursor.ps1
```

To restore Windows default cursors at any time:

```powershell
powershell -ExecutionPolicy Bypass -File .\CrossPlus-Invert\Apply-Cursor.ps1 -RestoreDefault
```

### Option 2 — Standard Windows `Install.inf`

1. Right-click **`Install.inf`** inside `CrossPlus-Invert/` (or `CrossPlus-Invert-Outlined/`) → **Install** *(Windows 11: **Show more options** → **Install**)*.
2. Press `Win + R`, run `main.cpl` → **Pointers** tab → select **Cross+ Invert** → **OK**.

---

## Breaking the 60 FPS `.ani` Cap — 144Hz / 240Hz VSync Engine ([CHRD](https://github.com/dotarma/CHRD))

Windows' `.ani` binary format hard-caps frame rate at `JifRate = 1` (**60 FPS**). If you want true **144 / 240 / 360 FPS** VSync-locked hardware XOR cursor animations, check out the standalone companion daemon **[dotarma/CHRD](https://github.com/dotarma/CHRD)** (`DwmFlush()` + 1bpp `CreateCursor` + `SetSystemCursor`).

---

## Building / Customizing from Source

Requires Python 3.10+, `numpy`, and `Pillow`:

```powershell
pip install numpy pillow
python generate_cursors.py --with-outline-variant
```

Optional flags:
- `--with-outline-variant` — Also build the `CrossPlus-Invert-Outlined` pack.
- `--classic-fps` — Build with classic 12–20 FPS (`JifRate 3–5`) instead of 60 FPS (`JifRate = 1`).
- `--out <dir>` — Custom output directory.

---

## License

Licensed under the **MIT License** — see [LICENSE.md](LICENSE.md) ([Bản dịch Tiếng Việt](LICENSE.vi.md)).
