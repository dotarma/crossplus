<p align="right">
  <a href="README.md">English</a> | <b>Tiếng Việt</b>
</p>

# Cross+ Invert

Bộ con trỏ chuột Windows tối giản chủ đề **chữ thập (`+`)**, hỗ trợ **hardware XOR invert thật** (1bpp monochrome), **animation `.ani` 60 FPS** (`JifRate = 1` — mức trần tối đa của chuẩn `.ani` Windows), kèm đủ **5 độ phân giải DPI** (`32, 48, 64, 96, 128 px`).

![Cross+ Invert 1920x1080 Preview](CrossPlus-Invert/previews/preview_1920x1080.gif)

<details>
<summary><b>Xem trước: Bản Outlined viền đen tương phản cao (CrossPlus-Invert-Outlined)</b></summary>

![Cross+ Invert Outlined 1920x1080 Preview](CrossPlus-Invert-Outlined/previews/preview_1920x1080.gif)

</details>

---

## Điểm nổi bật

- **Hardware XOR Invert thật** — Mã hóa chuẩn 1bpp monochrome (`AND=1, XOR=1`) của Windows, tự động đảo màu nền bên dưới theo thời gian thực (đen trên nền sáng, trắng trên nền tối, màu bù trên nền màu).
- **Animation `.ani` 60 FPS** — Chạy ở `JifRate = 1` (1/60 giây/frame, 48–60 frame/chu kỳ) — **mượt gấp 3 lần** con trỏ Aero mặc định của Windows 11 (`JifRate = 3`, 20 FPS).
- **Sắc nét mọi mức DPI** — Mỗi file `.cur` và từng frame trong `.ani` đều nhúng đủ 5 kích thước `32, 48, 64, 96, 128 px` được căn pixel chuẩn xác cho màn hình 100%–400% DPI Scaling.
- **2 phiên bản đi kèm**:
  1. **`CrossPlus-Invert/`** *(Khuyên dùng)* — Thuần 100% XOR invert, độ dày nét đồng nhất tuyệt đối giữa nền sáng và nền tối.
  2. **`CrossPlus-Invert-Outlined/`** — Lõi invert 1px kèm viền đen 1px (kiểu `cross_i.cur` gốc Windows), nhìn rõ ngay cả trên nền xám 50% (`#808080`, ví dụ Photoshop/Blender).

---

## Danh sách 17 con trỏ Windows

| File | Vai trò Windows | Định dạng | Mô tả |
|---|---|---|---|
| `normal.cur` | Normal Select | `.cur` | Chữ thập `+` tối giản cân đối, điểm click ngay tâm |
| `working.ani` | Working in Background | `.ani` | `+` cố định ở tâm + vòng cung xoay mượt (48f @ 60fps) |
| `busy.ani` | Busy | `.ani` | Chữ thập xoay mượt `+ ↔ ×` 90° kèm 4 chấm góc (48f @ 60fps) |
| `link.ani` | Link Select | `.ani` | `+` cố định + 4 góc khung `[+]` co giãn mượt (48f @ 60fps) |
| `help.ani` | Help Select | `.ani` | `+` cố định + dấu `?` nhún nhẹ (60f @ 60fps) |
| `precision.cur` | Precision Select | `.cur` | Tâm ngắm `+` mảnh 1px hở tâm có chấm chuẩn xác từng pixel |
| `text.cur` | Text Select | `.cur` | Con trỏ I-beam mảnh có gạch ngang `+` giữa thân |
| `move.cur` | Move | `.cur` | Chữ thập `+` 4 mũi tên di chuyển |
| `unavailable.cur` | Unavailable | `.cur` | Vòng tròn + chữ `×` tối giản |
| `vertical.cur` | Vertical Resize | `.cur` | Mũi tên dọc 2 chiều kết hợp thanh ngang `+` |
| `horizontal.cur` | Horizontal Resize | `.cur` | Mũi tên ngang 2 chiều kết hợp thanh dọc `+` |
| `diagonal1.cur` | Diagonal Resize 1 (`\`) | `.cur` | Mũi tên chéo 2 chiều kết hợp gạch chữ thập tâm |
| `diagonal2.cur` | Diagonal Resize 2 (`/`) | `.cur` | Mũi tên chéo 2 chiều kết hợp gạch chữ thập tâm |
| `alternate.cur` | Alternate Select | `.cur` | Mũi tên chữ thập hướng lên (điểm click tại đỉnh mũi tên) |
| `handwriting.cur` | Handwriting | `.cur` | Bút stylus tối giản kèm dấu `+` nhỏ |
| `pin.cur` | Location Select | `.cur` | `+` kèm biểu tượng ghim vị trí tối giản |
| `person.cur` | Person Select | `.cur` | `+` kèm biểu tượng người tối giản |

---

## Cách cài đặt

### Cách 1 — Cài & áp dụng ngay bằng PowerShell (không cần quyền Admin)

Chạy lệnh sau với phiên bản bạn muốn (`CrossPlus-Invert` hoặc `CrossPlus-Invert-Outlined`):

```powershell
powershell -ExecutionPolicy Bypass -File .\CrossPlus-Invert\Apply-Cursor.ps1
```

Khôi phục con trỏ mặc định của Windows bất cứ lúc nào:

```powershell
powershell -ExecutionPolicy Bypass -File .\CrossPlus-Invert\Apply-Cursor.ps1 -RestoreDefault
```

### Cách 2 — Cài chuẩn Windows qua `Install.inf`

1. Chuột phải vào **`Install.inf`** trong `CrossPlus-Invert/` (hoặc `CrossPlus-Invert-Outlined/`) → **Install** *(Windows 11: **Show more options** → **Install**)*.
2. Nhấn `Win + R`, gõ `main.cpl` → tab **Pointers** → chọn **Cross+ Invert** → **OK**.

---

## Phá trần 60 FPS của `.ani` — Engine VSync 144Hz / 240Hz ([CHRD](https://github.com/dotarma/CHRD))

Định dạng `.ani` của Windows khóa cứng ở `JifRate = 1` (**60 FPS**). Nếu muốn chạy animation con trỏ **144 / 240 / 360 FPS** đồng bộ VSync mà vẫn giữ nguyên **100% hardware XOR invert 1bpp**, hãy dùng công cụ đi kèm độc lập **[dotarma/CHRD](https://github.com/dotarma/CHRD)** (`DwmFlush()` + 1bpp `CreateCursor` + `SetSystemCursor`).

---

## Tùy chỉnh / Tự build lại

Yêu cầu Python 3.10+, `numpy` và `Pillow`:

```powershell
pip install numpy pillow
python generate_cursors.py --with-outline-variant
```

Các cờ tùy chọn:
- `--with-outline-variant` — Build thêm bản viền đen `CrossPlus-Invert-Outlined`.
- `--classic-fps` — Build ở tốc độ cổ điển 12–20 FPS (`JifRate 3–5`) thay vì 60 FPS (`JifRate = 1`).
- `--out <dir>` — Chỉ định thư mục xuất file.

---

## Giấy phép

Phát hành theo **Giấy phép MIT** — xem [LICENSE.vi.md](LICENSE.vi.md) (Bản tiếng Anh chính thức: [LICENSE.md](LICENSE.md)).
