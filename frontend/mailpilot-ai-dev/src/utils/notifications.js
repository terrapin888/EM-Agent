/**
 * Lightweight browser Web Notification helper for Proactive Agent alerts.
 * Safely degrades when Notification API or localStorage is unavailable.
 */

const STORAGE_KEY = "em_agent_notifications_enabled";

export function isNotificationSupported() {
  return typeof window !== "undefined" && typeof window.Notification === "function";
}

export function getNotificationPermission() {
  if (!isNotificationSupported()) return "unsupported";
  return window.Notification.permission || "default";
}

export function getNotificationsEnabled() {
  try {
    return window.localStorage?.getItem(STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function setNotificationsEnabled(enabled) {
  try {
    window.localStorage?.setItem(STORAGE_KEY, enabled ? "true" : "false");
  } catch {
    // Ignore storage errors in private/restricted browsing contexts
  }
}

export async function requestNotificationPermission() {
  if (!isNotificationSupported()) return "unsupported";
  if (window.Notification.permission === "granted") return "granted";
  if (typeof window.Notification.requestPermission !== "function") {
    return window.Notification.permission || "denied";
  }
  try {
    return await window.Notification.requestPermission();
  } catch {
    return "denied";
  }
}

export function sendDesktopNotification(title, options = {}) {
  if (!isNotificationSupported()) return null;
  if (window.Notification.permission !== "granted") return null;
  if (!getNotificationsEnabled()) return null;
  try {
    return new window.Notification(title, {
      body: options.body || "",
      tag: options.tag || undefined,
    });
  } catch {
    return null;
  }
}
