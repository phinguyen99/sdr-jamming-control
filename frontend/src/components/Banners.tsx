import { useStatus } from "../store/statusStore";

/* Chi bao mat lien lac voi DICH VU dieu khien. Trang thai ket noi toi mach dieu khien: chip tren header
   (tom tat) va tab "Mach dieu khien" (chi tiet: host:port, loi gan nhat). */
export function Banners() {
  const fetchFailed = useStatus((s) => s.fetchFailed);
  const error = useStatus((s) => s.error);
  return (
    <>
      {fetchFailed && (
        <div className="banner banner-bad" role="alert">
          Mất liên lạc với dịch vụ điều khiển: {error}. Dữ liệu hiển thị có thể đã cũ — các nút BẬT bị khoá.
        </div>
      )}
    </>
  );
}
