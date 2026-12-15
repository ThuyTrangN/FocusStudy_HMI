import React, { useEffect, useState } from "react";
import { Bell, X } from "lucide-react";

const DELAY_MS = 30_000;
const COOLDOWN_MS = 3 * 60_000;
const recentReminders = new Map();
function claimReminder(sessionId) {
  const key = `focusstudy:away-reminder:${sessionId}`;
  const now = Date.now();
  let last = recentReminders.get(key) ?? null;
  try {
    const stored = localStorage.getItem(key);
    if (stored !== null && Number.isFinite(Number(stored))) last = Math.max(last ?? 0, Number(stored));
  } catch {}
  if (last !== null && now - last < COOLDOWN_MS) return false;
  recentReminders.set(key, now);
  try { localStorage.setItem(key, String(now)); } catch {}
  return true;
}
const permissionState = () => typeof Notification === "undefined" ? "unsupported" : Notification.permission;

// A page-visibility reminder only: no camera inference or attention claim.
export default function AwayReminder({ sessionId, active, sound = true }) {
  const [permission, setPermission] = useState(permissionState);
  const [notice, setNotice] = useState(false);
  const [permissionError, setPermissionError] = useState(false);

  useEffect(() => {
    setNotice(false);
    if (!active) return;
    let awaySince = null, timer = null, notified = false, notification = null;
    const closeNotification = () => { notification?.close(); notification = null; };
    const remind = () => {
      if (awaySince === null || notified || Date.now() - awaySince < DELAY_MS) return;
      notified = true;
      if (!claimReminder(sessionId)) return;
      setNotice(true);
      if (!document.hidden || permissionState() !== "granted") return;
      try {
        notification = new Notification("FocusStudy · Nhắc nhẹ cho phiên học", {
          body: "Bạn đã rời trang học ít nhất 30 giây. Bạn có muốn quay lại mục tiêu học?",
          tag: `focusstudy-away-${sessionId}`, silent: !sound,
        });
        notification.onclick = () => { window.focus(); closeNotification(); };
      } catch {
        // Unsupported desktop notifications still leave an in-page reminder.
      }
    };
    const visible = () => {
      setPermission(permissionState());
      if (document.hidden) {
        if (awaySince !== null) return;
        awaySince = Date.now(); notified = false; setNotice(false);
        timer = setTimeout(remind, DELAY_MS);
      } else {
        // Catch up after background timer throttling or device sleep.
        remind();
        clearTimeout(timer); timer = null; awaySince = null;
        closeNotification();
      }
    };
    document.addEventListener("visibilitychange", visible);
    visible();
    return () => { clearTimeout(timer); closeNotification(); document.removeEventListener("visibilitychange", visible); };
  }, [sessionId, active, sound]);

  async function allowNotifications() {
    setPermissionError(false);
    try { setPermission(await Notification.requestPermission()); }
    catch { setPermissionError(true); }
  }

  return <div className="away-reminder">
    <p className="camera-private-note">Khi học không camera, rời tab ít nhất 30 giây sẽ có lời nhắc quay lại mục tiêu, tối đa một lần mỗi 3 phút.</p>
    {permission === "default" && <button type="button" onClick={allowNotifications}><Bell size={16}/>Cho phép nhắc khi rời tab</button>}
    {permission === "granted" && <p className="camera-private-note">Đã cho phép thông báo khi rời tab. Lời nhắc chỉ hoạt động khi phiên đang học và thông báo đang bật.</p>}
    {permission === "denied" && <p className="camera-private-note">Thông báo trình duyệt đang bị chặn. Bạn sẽ thấy lời nhắc khi quay lại; có thể cấp quyền trong cài đặt trang.</p>}
    {permission === "unsupported" && <p className="camera-private-note">Trình duyệt này không hỗ trợ thông báo ngoài trang. Lời nhắc sẽ hiện khi bạn quay lại.</p>}
    {permissionError && <p role="alert">Chưa xin được quyền thông báo. Bạn vẫn có thể nhận lời nhắc khi quay lại trang.</p>}
    {active && notice && <aside className="support-prompt-v4" aria-label="Nhắc quay lại phiên học">
      <header><Bell size={20}/><div><small>Nhắc nhẹ cho phiên học</small><h3>Bạn có muốn quay lại mục tiêu học?</h3></div><button type="button" className="icon-button" aria-label="Đóng nhắc quay lại" onClick={() => setNotice(false)}><X size={17}/></button></header>
      <p>Bạn đã rời trang học ít nhất 30 giây khi không dùng camera. Nếu đang học ở nơi khác, bạn có thể tiếp tục công việc của mình.</p>
      <button type="button" onClick={() => setNotice(false)}>Tiếp tục học</button>
    </aside>}
  </div>;
}
