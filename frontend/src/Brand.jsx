import React from "react";
import { Home, BookOpen, FileText, History, ClipboardList, ShieldCheck, Settings, CircleHelp, Plus, Play, Clock3, CalendarDays, Search, ChevronDown, ChevronRight, X, Menu, LogOut, Mail, LockKeyhole, UserRound, Eye, EyeOff, ArrowRight, RefreshCw, Check, CircleAlert, Target, Layers, ExternalLink } from "lucide-react";
export const iconNames = ["home", "book", "pdf", "history", "evaluation", "admin", "settings", "help", "plus", "play", "clock", "calendar", "search", "down", "right", "close", "menu", "logout", "mail", "lock", "user", "eye", "eyeOff", "arrow", "refresh", "check", "alert", "target", "layers", "external"];
const icons = [Home, BookOpen, FileText, History, ClipboardList, ShieldCheck, Settings, CircleHelp, Plus, Play, Clock3, CalendarDays, Search, ChevronDown, ChevronRight, X, Menu, LogOut, Mail, LockKeyhole, UserRound, Eye, EyeOff, ArrowRight, RefreshCw, Check, CircleAlert, Target, Layers, ExternalLink];
export function Icon({ name, size = 19, ...props }) {
  const Component = icons[iconNames.indexOf(name)] || CircleHelp;
  return <Component size={size} strokeWidth={1.7} aria-hidden="true" focusable="false" {...props} />;
}
// Reconstructed leaf inspired by the reference, not an original brand asset.
export function Logo() {
  return <span className="fs-logo"><svg width="33" height="36" viewBox="0 0 36 40" aria-hidden="true" focusable="false"><path d="M32 2C31 14 35 26 16 29C9 30 5 26 6 21C8 11 22 12 32 2Z" fill="currentColor"/><path d="M3 38C8 25 20 25 29 11" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/><path d="M8 28C15 25 23 20 29 11" fill="none" stroke="#f7f8f5" strokeWidth="1.2" strokeLinecap="round"/></svg><span>FocusStudy</span></span>;
}
