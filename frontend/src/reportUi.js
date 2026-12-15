export const HISTORY_ZONE = "Asia/Ho_Chi_Minh";
export const dateTime = value => value ? new Date(value).toLocaleString("vi-VN", { timeZone:HISTORY_ZONE }) : "Chưa có";
export const shortTime = value => value ? new Date(value).toLocaleTimeString("vi-VN", { timeZone:HISTORY_ZONE, hour:"2-digit",minute:"2-digit",second:"2-digit" }) : "Chưa có";
export function measuredTime(ms) {
  if (ms == null || !Number.isFinite(ms) || ms < 0) return "Chưa có dữ liệu";
  if (ms > 0 && ms < 1000) return "dưới 1 giây";
  const seconds = Math.floor(ms/1000), hours = Math.floor(seconds/3600), minutes = Math.floor(seconds%3600/60), rest = seconds%60;
  return [hours ? `${hours} giờ` : "", minutes ? `${minutes} phút` : "", rest || !hours && !minutes ? `${rest} giây` : ""].filter(Boolean).join(" ");
}
export const cameraUsed = camera => camera?.used === true ? "Đã sử dụng camera" : camera?.used === false ? "Không sử dụng camera" : "Chưa có thông tin";
export const endReasons = { off:"Người dùng tắt camera", user_or_session:"Camera đã tắt", disconnected:"Mất kết nối", disconnect:"Mất kết nối", connection_timeout:"Hết thời gian chờ kết nối", stream_replaced:"Thay kết nối camera", pause:"Tạm dừng phiên", break:"Bắt đầu nghỉ", finish:"Kết thúc phiên", cancel:"Hủy phiên" };
export function historyParams(filter) {
  const p=new URLSearchParams({page:String(filter.page),limit:String(filter.limit),tz:HISTORY_ZONE,date_field:"created_at",sort_by:"created_at",sort_order:"desc"});
  if(filter.q) p.set("q",filter.q); (filter.status ? [filter.status] : ["completed","cancelled"]).forEach(status=>p.append("status",status)); if(filter.from) p.set("date_from",filter.from); if(filter.to) p.set("date_to",filter.to); if(filter.asOf) p.set("as_of",filter.asOf); return p;
}
export function exportFilename(header, sid, ext = "xlsx") {
  let name=header?.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  try { if(name) name=decodeURIComponent(name); } catch { name=null; }
  name ||= header?.match(/filename="([^"]+)"/i)?.[1] || header?.match(/filename=([^;]+)/i)?.[1];
  name=name?.split(/[\\/]/).at(-1)?.replace(/[<>:"|?*\x00-\x1f]/g,"_").trim().slice(0,150);
  return name?.toLowerCase().endsWith(`.${ext}`) ? name : `focusstudy-${sid}.${ext}`;
}
export const csvFilename = (header, sid) => exportFilename(header, sid, "csv");
export const xlsxFilename = (header, sid) => exportFilename(header, sid, "xlsx");
export function timelineSegments(report, events) {
  const start=Date.parse(report.started_at), end=Date.parse(report.as_of), span=end-start;
  if(!Number.isFinite(span) || span<=0) return [];
  return events.filter(e=>["session_active","session_paused","session_break","session_calibration"].includes(e.type)&&e.source==="sessions").map(e=>{
    const a=Math.max(start,Date.parse(e.start)), b=Math.min(end,Date.parse(e.end || report.as_of));
    return {...e, duration:b-a,left:(a-start)/span*100,width:(b-a)/span*100};
  }).filter(e=>Number.isFinite(e.duration)&&e.duration>=0);
}
export function compactTimeline(segments, { shortThresholdMs = 30000, gapToleranceMs = 2000 } = {}) {
  if (!segments?.length) {
    return { items: [], summary: { calibrationCount: 0, calibrationMs: 0, pauseCount: 0, pauseMs: 0 }, compacted: false };
  }
  const merged = [];
  for (const seg of segments) {
    const prev = merged[merged.length - 1];
    const prevEnd = prev ? Date.parse(prev.end || prev.start) : NaN;
    const curStart = Date.parse(seg.start);
    if (prev && prev.type === seg.type && Number.isFinite(prevEnd) && Number.isFinite(curStart) && Math.abs(curStart - prevEnd) <= gapToleranceMs) {
      prev.end = seg.end || prev.end;
      prev.duration += seg.duration;
      prev.count += 1;
    } else {
      merged.push({
        id: seg.id,
        type: seg.type,
        start: seg.start,
        end: seg.end,
        duration: seg.duration,
        count: 1,
        shortCalibrations: 0,
        shortCalibrationMs: 0,
        shortPauses: 0,
        shortPauseMs: 0,
      });
    }
  }
  const hasMainBlocks = merged.some(item => item.type === "session_active" || item.type === "session_break");
  const summary = { calibrationCount: 0, calibrationMs: 0, pauseCount: 0, pauseMs: 0 };
  if (!hasMainBlocks) {
    return { items: merged, summary, compacted: merged.length < segments.length };
  }
  const items = [];
  let pendingShort = [];
  const recordShort = list => {
    for (const item of list) {
      if (item.type === "session_calibration") {
        summary.calibrationCount += item.count;
        summary.calibrationMs += item.duration;
      } else if (item.type === "session_paused") {
        summary.pauseCount += item.count;
        summary.pauseMs += item.duration;
      }
    }
  };
  for (const block of merged) {
    const isShortInterruption = (block.type === "session_calibration" || block.type === "session_paused") && block.duration < shortThresholdMs;
    if (isShortInterruption) {
      pendingShort.push(block);
      continue;
    }
    const prev = items[items.length - 1];
    if (block.type === "session_active" && prev?.type === "session_active" && pendingShort.length > 0) {
      recordShort(pendingShort);
      for (const s of pendingShort) {
        if (s.type === "session_calibration") {
          prev.shortCalibrations += s.count;
          prev.shortCalibrationMs += s.duration;
        } else if (s.type === "session_paused") {
          prev.shortPauses += s.count;
          prev.shortPauseMs += s.duration;
        }
      }
      prev.end = block.end || prev.end;
      prev.duration += block.duration;
      prev.count += block.count;
      pendingShort = [];
      continue;
    }
    if (pendingShort.length > 0) {
      recordShort(pendingShort);
      pendingShort = [];
    }
    items.push(block);
  }
  if (pendingShort.length > 0) {
    recordShort(pendingShort);
  }
  return { items, summary, compacted: items.length < segments.length };
}
export function compactActivityItems(report, events, filter = "") {
  if (!events?.length) return [];
  if (filter) {
    return events
      .filter(e => e.category === "observation" && e.type === filter)
      .map(e => ({ ...e, kind: "observation" }));
  }
  const linksById = new Map((report?.support_history?.links || []).map(link => [String(link.prompt_id), link]));
  const items = [];
  const prompts = [];
  for (const e of events) {
    if (e.source === "sessions") continue;
    if (e.category === "observation") {
      items.push({ ...e, kind: "observation" });
      continue;
    }
    if (e.type === "support_prompt_sent" || e.type === "support_prompt_shown") {
      const startMs = Date.parse(e.start);
      const reason = e.quality?.reason || null;
      const existing = prompts.find(p =>
        String(p.id) === String(e.id) ||
        (Number.isFinite(startMs) && Number.isFinite(p._startMs) && Math.abs(startMs - p._startMs) <= 2000 && (p.reason === reason || !p.reason || !reason))
      );
      const link = linksById.get(String(e.id));
      if (existing) {
        if (e.type === "support_prompt_shown") existing.shown = true;
        if (!existing.reason && (reason || link?.reason)) existing.reason = reason || link?.reason;
        if (!existing.quality && e.quality) existing.quality = e.quality;
        if (!existing.feedback && link?.feedback) existing.feedback = link.feedback;
        if (existing.helpful == null && link?.helpful != null) existing.helpful = link.helpful;
        continue;
      }
      const entry = {
        id: e.id,
        kind: "prompt",
        type: "support_prompt",
        source: "support",
        start: e.start,
        end: e.start,
        _startMs: startMs,
        shown: e.type === "support_prompt_shown" || Boolean(link?.shown_at),
        reason: reason || link?.reason || null,
        quality: e.quality || (link?.reason ? { reason: link.reason } : null),
        feedback: link?.feedback || null,
        feedbackAt: link?.feedback_at || null,
        helpful: link?.helpful ?? null,
      };
      prompts.push(entry);
      items.push(entry);
      continue;
    }
    if (e.type?.startsWith("support_feedback_")) {
      const choice = e.type.slice("support_feedback_".length);
      const fbMs = Date.parse(e.start);
      const target = [...prompts].reverse().find(p =>
        Number.isFinite(fbMs) && Number.isFinite(p._startMs) && fbMs >= p._startMs - 2000 && fbMs - p._startMs <= 300000 &&
        (!p.feedback || p.feedback === choice)
      );
      if (target) {
        target.feedback = choice;
        target.feedbackAt = target.feedbackAt || e.start;
        continue;
      }
      items.push({
        id: e.id,
        kind: "feedback",
        type: e.type,
        source: "support",
        start: e.start,
        end: e.start,
        feedback: choice,
      });
    }
  }
  return items;
}
