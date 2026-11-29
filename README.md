# SDR Jamming Control

Điều khiển khối tạo nhiễu SDR qua **Ethernet → STM32 NUCLEO-F767ZI → RS422 (MAX490)**, kèm GPIO chuyển mạch RF (PC9) và nguồn PA1/PA2 (PC11/PC10).
Chi tiết kỹ thuật: [CLAUDE.md](CLAUDE.md).

| Việc | Lệnh |
|---|---|
| Mở giao diện | `http://<ip-máy>:8003/` (đăng nhập bằng tài khoản UAV-Tracker) |
| Xem/khởi động lại dịch vụ | `Get-Service SdrJamming-Control` / `Restart-Service SdrJamming-Control` |
| Cài / gỡ dịch vụ | `service\install-service.ps1` / `service\uninstall-service.ps1` (tự xin UAC) |
| Đặt IP máy 192.168.50.10 | `tools\setup_pc_network.ps1` |
| Build firmware | `firmware\build.ps1` |
| Nạp firmware | `venv\Scripts\python.exe tools\flash_msd.py firmware\build\jamming_gateway.bin` |
| Log debug board | `venv\Scripts\python.exe tools\monitor.py COM8 30` |
| Test kết nối (chỉ đọc) | `venv\Scripts\python.exe tools\test_gateway.py` (dừng service trước — board chỉ nhận 1 client) |
| Test backend (không cần phần cứng) | `cd backend; ..\venv\Scripts\python.exe -m pytest` |

⚠ Lệnh bật RF/PA/phát xạ luôn do người vận hành quyết định: giao diện hỏi xác nhận, API đòi `confirm:true`, mọi thao tác được ghi nhật ký.
