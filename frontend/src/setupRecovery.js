const prefix = "focusstudy:setup:";
export function recoveryKey(userId) { return prefix + userId; }
export function readSetup(userId) {
  try { const value = JSON.parse(sessionStorage.getItem(recoveryKey(userId))); return value && typeof value === "object" && Array.isArray(value.documents) ? value : null; } catch { return null; }
}
export function saveSetup(userId, value) {
  try { if (value) sessionStorage.setItem(recoveryKey(userId), JSON.stringify(value)); else sessionStorage.removeItem(recoveryKey(userId)); } catch { /* Recovery remains available through the server session list. */ }
}
export function clearSetupRecovery() {
  try { Object.keys(sessionStorage).filter(key => key.startsWith(prefix)).forEach(key => sessionStorage.removeItem(key)); } catch {}
}
