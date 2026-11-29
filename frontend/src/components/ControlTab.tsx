import { useAuth } from "../store/authStore";
import { useStatus } from "../store/statusStore";
import { deriveFlow, linkLive } from "../utils/flowState";
import { FlowStep } from "./FlowStep";
import { PaPanel, RfSwitchPanel } from "./GpioCard";
import { SdrAdvanced } from "./SdrAdvanced";
import { SdrCard } from "./SdrCard";
import { Tip } from "./Tip";

/* Man hinh chinh: luong dieu khien TUAN TU, doc tu tren xuong:
   1 Cau hinh khoi SDR -> 2 Chuyen mach RF -> 3 Nguon khuech dai PA -> 4 Bat/tat khoi tao nhieu SDR.
   Moi buoc co huy hieu trang thai + mau/nhap nhay khi dang hoat dong (xem utils/flowState.ts). Thu tu chi la goi y van hanh,
   backend/firmware khong rang buoc thu tu. */
export function ControlTab() {
  const canControl = useAuth((s) => s.canControl);
  const status = useStatus((s) => s.status);
  const stale = useStatus((s) => s.stale);
  const f = deriveFlow(status, stale);
  const moduleNum = status?.sdr.module_num ?? "?";

  return (
    <div className="flow">
      <FlowStep
        n={1} title="Cấu hình khối SDR" sub="chỉ đặt tham số — không bật phát xạ" state={f.cfg} linkLive={linkLive(f.cfg, f.rf)}
        tip={<>
          <p>Đặt mã sóng, tần số và gain cho khối SDR qua RS422.</p>
          <p>Bước này <b>không</b> bật phát xạ — việc bật chỉ xảy ra ở bước 4 và cần xác nhận.</p>
          <p>Trạng thái “Sẵn sàng” nghĩa là khối SDR đang trả lời lệnh đọc trạng thái.</p>
        </>}
      >
        {canControl ? <SdrAdvanced /> : <p className="muted">Chỉ vận hành viên / quản trị mới đổi được cấu hình khối SDR.</p>}
      </FlowStep>

      <FlowStep
        n={2} title="Chuyển mạch RF" state={f.rf} linkLive={linkLive(f.rf, f.pa)}
        tip={<>
          <p>Chuyển mạch RF (chân PC9 của mạch điều khiển). Đây không phải nguồn công suất nên <b>không</b> tự đổi khi mất kết nối.</p>
          <p>Mọi lệnh BẬT đều cần xác nhận và được ghi nhật ký; lệnh TẮT không cần xác nhận.</p>
        </>}
      >
        <RfSwitchPanel />
      </FlowStep>

      <FlowStep
        n={3} title="Nguồn khuếch đại (PA)" state={f.pa} linkLive={linkLive(f.pa, f.tx)}
        tip={<>
          <p>Cấp nguồn cho bộ khuếch đại công suất PA 1 (PC11) và PA 2 (PC10).</p>
          <p>Khi ngắt kết nối mạng/TCP hoặc mất link Ethernet, firmware tự kéo PA 1 &amp; PA 2 về mức thấp (tắt).</p>
          <p>Mọi lệnh BẬT đều cần xác nhận và được ghi nhật ký. “Nhấp nháy” bật/tắt luân phiên PA 1 cho tới khi bạn bấm dừng.</p>
        </>}
      >
        <PaPanel />
      </FlowStep>

      <FlowStep
        n={4} last title="Khối tạo nhiễu SDR"
        sub={<Tip className="tip-text" tip={`Khối SDR số ${moduleNum} nối với mạch điều khiển qua RS422. Lệnh bật/tắt phát xạ được gửi nguyên khối qua mạch điều khiển.`}>module #{moduleNum} qua RS422</Tip>}
        state={f.tx}
        tip={<>
          <p>Bật/tắt phát xạ của khối SDR (CH1 + CH2, chỉ CH1 hoặc chỉ CH2).</p>
          <p>Phát xạ thực tế còn phụ thuộc chuyển mạch RF và nguồn PA ở các bước trước. Lệnh BẬT cần xác nhận; lệnh TẮT không cần.</p>
        </>}
      >
        <SdrCard />
      </FlowStep>
    </div>
  );
}
