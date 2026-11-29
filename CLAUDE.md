# CLAUDE.md — SDR Jamming Control (gây nhiễu dải tần rộng qua gateway STM32 Ethernet)
# Tài liệu kỹ thuật cho AI assistant đọc lại. Tách ra từ UAV-Tracker (xem CLAUDE.md của UAV-Tracker §23).

---

## 1. TỔNG QUAN

```
Trình duyệt ──HTTP :8003──► [Service SdrJamming-Control, FastAPI]
                                  │  TCP 192.168.50.2:5000 (1 kết nối bền, tự nối lại)
                                  ▼
               Realtek 2.5GbE  ◄── cáp mạng ──►  STM32 NUCLEO-F767ZI (firmware gateway)
               PC 192.168.50.10/24                │  USART6 115200 8N1 (PG14 TX / PG9 RX)
                                                  ▼
                                      mô đun RS422↔TTL MAX490 ──► khối tạo nhiễu SDR (giao thức khung 7E 55…)
                                  GPIO: PC9 = chuyển mạch RF, PC11 = nguồn PA1, PC10 = nguồn PA2 (mức cao = 3.3V)
```
- Trước đây: PC ⇄ cổng COM RS422 trực tiếp (nằm trong UAV-Tracker, bản lưu ở `legacy-from-uav-tracker/`).
- Dự án gồm 4 phần: `firmware/` (STM32), `backend/` (FastAPI), `frontend/` (giao diện React + TS + Vite — **build ra** `backend/app/static/`), `service/` (cài Windows Service).

## 2. QUY TẮC AN TOÀN (BẤT BIẾN — đừng nới lỏng khi sửa code)
1. **Không bao giờ tự bật** RF/PA/phát xạ. Vòng poll của backend chỉ gửi lệnh ĐỌC (`GW_CMD_READ_STATE/PING/STATS`,
   `SDR get_status/get_version/get_frequency_range`). Test `test_status_and_readonly_poll` kiểm điều này.
2. Mọi lệnh **BẬT** (`gpio value=1`, `sdr/switch != 0`) cần `confirm:true` trong body + vai trò operator/admin + được ghi `command_log`.
   Lệnh TẮT (`value=0`, `/api/pa/off`, `/api/emergency-off`) không cần confirm.
3. Firmware kéo **PC11/PC10 (PA1/PA2) về LOW** khi: ngắt TCP / lỗi TCP / client mới thay thế client cũ / mất link Ethernet / HardFault / reset / IWDG.
   (PC9 chuyển mạch RF KHÔNG tự đổi — nó không phải nguồn công suất.) GPIO được đặt LOW ngay đầu `main()` trước khi cấu hình clock.
   Trước khi firmware chạy (vừa cấp nguồn) 3 chân ở trạng thái thả nổi → nên có điện trở pull-down ngoài trên mạch PA.
4. Khi phiên làm việc/AI test: chỉ test kết nối, trạng thái, cấu hình. Bật/tắt thật do NGƯỜI VẬN HÀNH quyết định.
   `tools/test_gateway.py` mặc định chỉ đọc; lệnh điều khiển cần `--set … --i-confirm-hardware-action`.

## 3. PORT / ĐỊA CHỈ
| Thành phần | Địa chỉ |
|---|---|
| Board STM32 (IP tĩnh, firmware) | 192.168.50.2 / 255.255.255.0 / gw 192.168.50.1, TCP :5000 |
| PC (card Realtek "Ethernet") | 192.168.50.10/24, KHÔNG gateway (`tools/setup_pc_network.ps1`, cần admin) |
| Dịch vụ + web UI | :8003 (`http://<ip-máy>:8003/`), mở tường lửa Domain/Private |
| Đăng nhập chung | UAV-Tracker :8000 (`/api/auth/me`), cookie `uav_session` — mở bằng CÙNG hostname/IP |
Cổng khác của hệ thống: 8000 tracker, 8001 SDR cũ, 8002 iq-stft-ai, 5173/5174 frontend, 8082 map-server.

## 4. CẤU TRÚC
```
D:\sdr-jamming-control
├── firmware/                     STM32F767ZI bare-metal + HAL + lwIP (NO_SYS, raw API)
│   ├── src/  main.c gateway.c rs422.c ethernetif.c dbg.c stm32f7xx_it.c
│   ├── include/ config.h (chân, IP, giao thức) lwipopts.h stm32f7xx_hal_conf.h …
│   ├── vendor/ hal/ cmsis/ lwip/     (bản sao ST HAL/CMSIS + lwIP từ STM32CubeF7 — không cần CubeMX)
│   ├── STM32F767ZI.ld  Makefile  build.ps1
├── backend/
│   ├── app/ main.py (API) gateway.py (client TCP) protocol.py auth.py config.py db.py
│   ├── app/static/                                  (KẾT QUẢ BUILD của frontend/ — đừng sửa tay, sẽ bị xoá khi build lại)
│   ├── tests/ fake_board.py (board giả lập) test_api.py test_protocol.py   → `pytest` (19 test, không cần phần cứng)
│   └── requirements.txt / requirements-dev.txt / requirements.lock.txt
├── frontend/  React 18 + TS + Vite + Zustand (cùng stack UAV-Tracker/iq-stft-ai), build.ps1, src/ — xem §7b
├── legacy-static-vanilla/    giao diện vanilla JS cũ (bản lưu, không dùng)
├── service/ install-service.ps1 uninstall-service.ps1   (NSSM)
├── tools/   flash_msd.py monitor.py test_gateway.py board_stats.py setup_pc_network.ps1 setup_env.ps1
├── runtime/python/  Python 3.12.10 độc lập (lấy từ cache bộ cài UavSuite)  — venv\ tạo từ đây
├── data/    config.json (cấu hình sửa qua UI), jamming.db (nhật ký lệnh SQLite)   — tạo khi chạy
└── legacy-from-uav-tracker/  bản lưu code cũ (COM RS422) — không import
```

## 5. GIAO THỨC (cùng 1 kết nối TCP, 2 loại khung)
**Khung SDR** (chuyển NGUYÊN KHỐI qua RS422, không đụng tới nội dung): `7E 55 | mod | cmd | lenH lenL | data | crcL crcH | 55 7E`,
CRC-16/Modbus tính từ `7E 55` đến hết data. Lệnh: 0x02 version, 0x03 status, 0x04 bật/tắt phát (0 OFF,1 CH1+2,2 CH1,3 CH2),
0x38 đọc code, 0x39 đặt code, 0x3B dải tần, 0x3C đặt tần số, 0x3D đọc gain, 0x3E đặt gain (1..35), 0x44/0x45 lưu mặc định. (`backend/app/protocol.py`)

**Khung gateway** (GPIO/trạng thái board): `AA 55 | CMD | LEN | VALUE.. | XOR`, **XOR = CMD ^ LEN ^ VALUE..** (không gồm 2 byte header).
| CMD | Ý nghĩa | Yêu cầu | Trả lời |
|---|---|---|---|
| 0x10 / 0x20 / 0x21 | RF(PC9) / PA1(PC11) / PA2(PC10) | LEN=1, VALUE=0/1 | cùng CMD, LEN=1, VALUE=giá trị đọc lại từ chân |
| 0x30 | đọc trạng thái | LEN=1, VALUE=0 | LEN=3: RF,PA1,PA2 |
| 0x31 | ping/phiên bản (mở rộng) | LEN=1 | LEN=2: major,minor |
| 0x32 | thống kê (mở rộng) | LEN=1 | LEN=16: uptime_ms, rs422_tx, rs422_rx, rs422_err (u32 BE) |
| lỗi | | | CMD\|0x80, LEN=1, mã: 1 sai XOR, 2 sai LEN/giá trị, 3 lệnh lạ |
Phân tích luồng trong firmware (`gateway.c::feed`) là **máy trạng thái theo từng byte, không phụ thuộc cách TCP cắt đoạn**:
byte `AA` + `55` mở khung gateway; byte `7E` + `55` mở khung SDR và được chuyển hết theo trường độ dài (nên `AA 55` tình cờ nằm trong
data/CRC của khung SDR KHÔNG bị hiểu thành lệnh GPIO); byte khác chuyển thẳng xuống RS422. Khung gateway dở dang quá 300 ms thì bỏ;
khung SDR dở dang quá 1,5 s thì về IDLE. Phản hồi gateway chỉ được chèn vào luồng TCP khi đường RS422→TCP đang rảnh (tránh chen giữa 1 khung SDR).
Backend tách luồng ngược bằng `protocol.StreamDemux` (cùng quy tắc).

## 6. FIRMWARE — điểm kỹ thuật cần nhớ
- Bộ nhớ: **DTCM không DMA được** (stack chỉ). Mọi thứ DMA đặt trong `.ethram` = 64 KB cuối RAM `0x20070000–0x2007FFFF`:
  descriptor ETH (1 KB đầu, MPU Device), RX pool ETH, heap lwIP (payload TX), vòng TX + đệm DMA RX của USART6. MPU cấu hình vùng này
  **Normal non-cacheable**, cache I/D vẫn bật cho phần còn lại (đúng yêu cầu "tắt cache vùng đệm Ethernet").
  Thêm bộ đệm DMA mới → PHẢI đặt `__attribute__((section(".ethram")))`; `tcp_write` luôn `TCP_WRITE_FLAG_COPY`.
- Clock 216 MHz từ HSE 8 MHz (bypass, MCO của ST-Link) + Over-drive. PHY LAN8742 tự quét địa chỉ (addr=0), tự viết (không dùng driver lan8742).
  Link/tốc độ được poll mỗi 100 ms; mất link → `HAL_ETH_Stop_IT` + ngắt client + PA=LOW.
- **Hoán đổi TX/RX (`CFG_RS422_SWAP_PINS=1` trong config.h, bit CR2.SWAP):** dây TTL đang đấu PG9→chân "TXD", PG14→chân "RXD" của MAX490
  ⇒ USART6 TX ra ở **PG9**, RX vào ở **PG14** (ngược với tên chân). Đặt 0 nếu đấu lại PG14=TX, PG9=RX. Đã kiểm chứng ở nối vòng Y–A, Z–B (RX +30 byte).
- RS422: USART6 AF8 PG14/PG9; RX = DMA2 Stream1 Ch5 vòng + ngắt IDLE (`HAL_UARTEx_ReceiveToIdle_DMA`); TX = DMA2 Stream6 Ch5 từ ring.
  **Bẫy đã gặp**: HAL báo 1 sự kiện giả `Size=1024` lúc khởi động (RX đếm 1024 byte rác dù chưa có dữ liệu). `HAL_UARTEx_RxEventCallback`
  nay bỏ qua `Size` và tự tính vị trí = `1024 − NDTR`. Đừng quay lại dùng `Size`.
- Chỉ 1 client TCP; client mới **thay thế** client cũ (cũ có thể đã chết) và kéo PA xuống LOW. TCP keepalive 4 s/1 s/3 lần → cáp rút cũng ngắt trong ~7 s.
- IWDG ~1 s (đóng băng khi debug). Fault handler → PA=LOW rồi `NVIC_SystemReset`.
- Đổi chân (từ PB0/PB7/PB14, nơi LD1/LD2/LD3 của NUCLEO phản ánh trạng thái): giờ 3 đầu ra là PC9/PC11/PC10 nên LED NUCLEO KHÔNG còn phản ánh. Người dùng yêu cầu PC5 cho RF nhưng PC5 là ETH_RMII_RXD1 (không remap được) → đã chuyển sang PC9. Chân định nghĩa ở `firmware/include/config.h`.
- Log debug: USART3 (PD8/PD9) → cổng COM ảo của ST-Link (hiện COM8, 115200): `python tools\monitor.py COM8 30`.
- Xung đột chân đã kiểm: ETH RMII dùng PA1/PA2/PA7/PC1/PC4/PC5/PG11/PG13/PB13 — không đụng PG14/PG9/PC9/PC10/PC11 (tuyệt đối không dùng PC1/PC4/PC5 làm GPIO).

### Build & nạp (không cần CubeMX/STM32CubeProgrammer/driver)
```powershell
cd D:\sdr-jamming-control\firmware
.\build.ps1                       # arm-none-eabi-gcc 15.2.1 (xPack) + make, cài ở D:\stm32-tools → build\jamming_gateway.bin
..\venv\Scripts\python.exe ..\tools\flash_msd.py build\jamming_gateway.bin    # chép .bin vào ổ đĩa ST-Link (STLINKV2-1)
```
- **Nạp bằng ổ đĩa mass-storage của ST-Link** (kéo-thả `.bin`): ST-Link V2-1 firmware 0221 trên máy này KHÔNG có driver libusb/WinUSB cho
  giao diện debug (Device Manager "ST-Link Debug" lỗi) nên OpenOCD (`D:\stm32-tools\openocd`) không mở được (`LIBUSB_ERROR_NOT_FOUND`).
  Muốn dùng OpenOCD/STM32_Programmer_CLI cần cài driver ST-Link (quyền admin) — không bắt buộc.
- Toolchain portable ở `D:\stm32-tools\` (arm-gcc, openocd, make, cubef7 = bản gốc ST để tham khảo). Nguồn vendor đã được chép vào `firmware/vendor/`.
- Đổi IP/cổng/baud/chân: sửa `firmware/include/config.h` (và `backend/app/config.py` cho phía PC) → build → nạp.

## 7. BACKEND
- `gateway.py::GatewayClient`: 1 kết nối bền, tự nối lại (backoff 1→10 s), một `asyncio.Lock` tuần tự hoá mọi yêu cầu; poll GPIO mỗi `poll_interval_s` (2 s),
  thống kê board 10 s, trạng thái SDR `sdr_poll_interval_s` (5 s). Mất kết nối ⇒ `gpio` = `null` (không biết) — firmware đã tắt PA.
  **Chỉ 1 client được phép**: chạy `tools\test_gateway.py` hoặc 1 instance thứ hai sẽ đá service ra (PA bị tắt) rồi service tự nối lại đá ngược lại.
  Khi cần test tay: `Stop-Service SdrJamming-Control` trước (hoặc dùng chính giao diện web).
- Auth (`auth.py`): giống sdr-iq-stft-ai — xác minh bằng `GET {tracker}/api/auth/me`, nhớ 20 s, ân hạn 10 phút nếu tracker tắt, proxy `/api/auth/login|session|logout`,
  chống CSRF theo Origin. viewer = xem; operator/admin = điều khiển; admin = đổi cấu hình (`PUT /api/config`). `JAM_AUTH_REQUIRED=0` chỉ để dev/test.
- API chính: `GET /api/status`, `POST /api/gateway/refresh`, `POST /api/gpio/{rf|pa1|pa2}` `{value,confirm}`, `POST /api/pa/off`, `POST /api/emergency-off`,
  `GET /api/sdr/{status|version|frequency-range|codes}`, `POST /api/sdr/{switch|code|frequency|gain}`, `GET|PUT /api/config`, `GET /api/comm-log`, `GET /api/command-log`.
- **Chế độ nhấp nháy PA1 (PC11)** — `backend/app/blink.py`: `POST /api/gpio/pa1/blink {period_s=2, confirm:true}` (operator/admin, ghi `command_log` `pa1_blink_start/stop`),
  `POST /api/blink/stop` (không cần confirm), trạng thái ở `/api/status → blink`. BẬT/TẮT luân phiên mỗi `period_s` (1–60 s) tới khi người vận hành dừng; chỉ chân trong `BLINKABLE` (hiện chỉ `pa1`).
  An toàn: mỗi lần đổi đọc lại, sai khác/lỗi/mất kết nối (kể cả ngắt-rồi-nối-lại nhanh) ⇒ dừng + gửi TẮT, KHÔNG tự chạy lại; `/api/pa/off`, `/api/emergency-off`, lệnh `/api/gpio/pa1` tay và tắt dịch vụ đều dừng nhấp nháy trước.
  Không có hẹn giờ tự dừng (theo yêu cầu "tới khi người dùng dừng"). UI: nút "Nhấp nháy 2 s" ở hàng PA 1 (tab Chuyển mạch & nguồn PA); `deriveTxState` coi đang nhấp nháy là "ĐANG PHÁT".
- Lệnh SDR trả 504 = board sống nhưng khối SDR im lặng trên RS422 (xem bên dưới); 502 = lỗi gateway/CRC.
- Cấu hình (`data/config.json`, mặc định ở `config.py`): `board_host/port`, `module_num` (=1, khớp module cũ trong DB tracker), poll intervals, `tracker_url`.
  Biến môi trường `JAM_BOARD_HOST/JAM_BOARD_PORT/JAM_DATA_DIR/JAM_AUTH_REQUIRED`.
  Thêm `tracker_ui_url` / `iq_ui_url` (để trống = giao diện tự suy `<giao-thức>//<hostname-đang-mở>:5173` / `:5174`): link điều hướng trên header, chỉ để hiển thị.

## 7b. FRONTEND (`frontend/`)
- Stack: React 18 + TS + Vite 7 + Zustand, CSS thuần (token màu/font **sao từ UAV-Tracker** `frontend/src/index.css`: sáng mặc định, tối bằng `data-theme="dark"`, khoá riêng `jam_theme`; localStorage theo origin nên không đọc được theme của app khác cổng).
- **Build**: `cd frontend; .\build.ps1` (npm ci + vitest + tsc + `vite build`) → ghi thẳng `backend/app/static/` (`emptyOutDir`). Node chỉ cần lúc build; dịch vụ Windows chỉ phục vụ file đã build
  (tải lại trang là thấy, không cần `Restart-Service`). **Phải commit/giữ bản build** vì máy chạy dịch vụ có thể không có Node.
- Dev: `npm run dev` (cổng 5175, proxy `/api` → `127.0.0.1:8003`; KHÔNG bật `changeOrigin` vì backend chống CSRF bằng cách so hostname Origin với Host). Khi thử, chạy **một backend riêng + board giả lập**
  (`JAM_BOARD_PORT=… JAM_DATA_DIR=… JAM_AUTH_REQUIRED=0`, cổng khác 8003) — KHÔNG nối vào board thật: board chỉ nhận 1 client và client mới đá service thật ra (PA bị tắt).
- **Chân GPIO hiển thị chỉ khai báo ở `frontend/src/config/hardware.ts`** (`PINS`: RF=PC9, PA1=PC11, PA2=PC10) — phải khớp `firmware/include/config.h`; đổi chân ở firmware thì sửa đúng 1 chỗ này rồi build lại.
- Bố cục: header 52px (đồng hồ · tiêu đề · chip Gateway/SDR · link tracker/IQ · đổi theme · **TẮT KHẨN CẤP cố định** · menu tài khoản), dải trạng thái phát xạ (`utils/txState.ts`),
  nav trái (tab ngang ở ≤900px), thứ tự: **Điều khiển** · Nhật ký · Cấu hình[admin] · Gateway STM32 (hash `#log|#config|#gateway`; `#hardware` cũ rơi về Điều khiển).
  **Màn chính (Điều khiển)** gồm 2 hàng: (1) khối SDR — trạng thái phát lớn, Bật CH1+CH2 / CH1 / CH2, TẮT phát xạ, cấu hình (mã sóng, tần số, gain); (2) chuyển mạch RF + nguồn PA1/PA2 (`GpioCard`, gồm nhấp nháy PA1) cạnh sơ đồ SVG — người xem chỉ thấy trạng thái.
  Thông tin board + nút "Đọc lại trạng thái" ở tab "Gateway STM32". Sơ đồ **không** khẳng định PA nào cấp cho kênh nào (tài liệu chưa nêu) và ẩn ở ≤560px.
  Backend đọc lại trạng thái SDR NGAY sau `POST /api/sdr/switch` và `/api/emergency-off` (chỉ lệnh ĐỌC) để giao diện không hiện trạng thái cũ tới 1 chu kỳ poll.
- An toàn trong UI (không thay thế kiểm tra ở backend): lệnh BẬT đi qua `ConfirmDialog` tự viết (nút Xác nhận khoá 1,5 s, focus mặc định ở Huỷ, Esc = Huỷ, click ngoài không đóng) rồi mới gửi `confirm:true`;
  lệnh TẮT/khẩn cấp dùng `runCommand(..., {force:true})` nên không bị chặn bởi lệnh khác đang treo; dữ liệu cũ (`/api/status` lỗi hoặc `gpio.age_s > 15s`) → trạng thái "CHƯA RÕ", nút BẬT khoá.
  Dải trạng thái chỉ báo "ĐANG TẮT" khi PA1=PA2=0 **và** khối SDR xác nhận đang tắt; PA tắt mà SDR không phản hồi → "PA ĐÃ TẮT — khối SDR chưa rõ" (không coi là an toàn).
- Test: `npm test` (vitest: phân tích tần số, link, suy ra trạng thái phát xạ).

## 8. DỊCH VỤ WINDOWS (tự khởi động khi bật máy)
- `service\install-service.ps1` (tự xin UAC): NSSM dùng chung `C:\ProgramData\UAV-SDR-Services\nssm.exe`; service **`SdrJamming-Control`**,
  Automatic (Delayed Start), tự chạy lại sau 5 s, chạy `venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8003` (KHÔNG `--reload`),
  log `C:\ProgramData\UAV-SDR-Services\logs\SdrJamming-Control.{out,err}.log`, tắt bằng Ctrl+C (uvicorn đóng TCP sạch → board tắt PA).
- Chạy bằng **LocalSystem** (không cần mật khẩu) — khả thi vì venv dựa trên `runtime\python` độc lập. (Các service UAV/IQ chạy bằng `.\Admin` vì dùng Python của Microsoft Store.)
- Sau khi sửa backend: `Restart-Service SdrJamming-Control` (không có reload). Sửa giao diện: sửa trong `frontend/src/` rồi `frontend\build.ps1`, chỉ cần tải lại trang (xem §7b).
- IP máy: `tools\setup_pc_network.ps1` (đặt 192.168.50.10/24 cho card "Ethernet" Realtek; Windows lưu qua khởi động).

## 9. CHẨN ĐOÁN NHANH
| Triệu chứng | Nguyên nhân thường gặp |
|---|---|
| Không ping được 192.168.50.2 | IP máy chưa đặt (setup_pc_network.ps1), cáp, card sai, board chưa nạp firmware |
| Gateway "mất kết nối" liên tục | có client thứ hai (test_gateway/phiên khác) đá nhau; board reset (IWDG/fault) — xem log `monitor.py` |
| Gateway OK nhưng khối SDR "không phản hồi" (504) | phía RS422: dây DI/RO hoặc cặp A/B–Y/Z đảo/hở, MAX490 chưa cấp nguồn, sai `module_num`, sai baud. Dấu hiệu: thống kê board `RS422 TX` tăng mà `RX` đứng yên = byte đã ra USART6 nhưng không có gì trả về |
| `RS422 RX` tăng ngay khi khởi động khi chưa nối gì | (đã sửa — xem bẫy `Size` ở §6) |
| Đăng nhập báo 503 | UAV-Tracker (:8000) tắt/chưa lên; phiên mới không xác minh được |
| Cổng 8003 bị chiếm | `Get-NetTCPConnection -LocalPort 8003`; Windows cho phép nhiều tiến trình cùng bind (như bẫy §19 của UAV-Tracker) |
Kiểm tra vòng USART6 độc lập khối SDR: nối tạm PG14↔PG9 (TX↔RX) rồi gửi byte qua TCP → `RS422 RX` phải tăng đúng số byte.

## 10. TRẠNG THÁI KIỂM THỬ (11/2026)
- ✔ Firmware build sạch (≈50 KB), nạp qua MSD, chạy: PHY nhận LAN8742, link 100M full, ping/TCP OK, các lệnh gateway đọc OK, sai XOR/lệnh lạ bị từ chối đúng,
  byte ra USART6 qua DMA khớp (+30 byte cho 3 khung đọc).
- ✔ Backend: 15 test với board giả lập; frontend: 8 test vitest + đã duyệt tay trên trình duyệt headless (board + tracker giả lập: đăng nhập, 3 vai trò, modal xác nhận, tắt khẩn cấp, mất liên lạc, sáng/tối, di động); service cài + chạy, auth qua tracker (401 khi chưa đăng nhập), truy cập từ LAN.
- ✘ **Chưa kiểm**: khối SDR thật trả lời qua RS422/MAX490 (chưa có phản hồi lúc test — cần kiểm tra đấu dây/nguồn MAX490); bật/tắt RF/PA/phát xạ thật
  (cố ý không thử); đăng nhập thật qua cookie tracker; khởi động lại máy để xem service tự lên (cấu hình giống các service hiện có).
