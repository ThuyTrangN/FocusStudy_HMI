// Deliberately inert: participation-demo-v1 is a conditional notice, not an
// approved measurement protocol. Do not add an enable flag or infer permission
// from consent=true. No listeners, event buffer, timer, POST or persistent data.
export function useInteractionTracking({ sessionId, snapshot }) {
  const linked = snapshot?.id === sessionId && Boolean(snapshot?.evaluation_id);
  return {
    active: false,
    status: linked ? "awaiting_scope_approval" : "not_applicable",
    message: linked
      ? "Chưa bật thu tương tác: cần chốt phạm vi đo và xác nhận consent phù hợp."
      : "Không thu tương tác tự động trong phiên này.",
  };
}
