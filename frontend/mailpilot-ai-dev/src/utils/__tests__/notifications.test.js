import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getNotificationPermission,
  getNotificationsEnabled,
  isNotificationSupported,
  requestNotificationPermission,
  sendDesktopNotification,
  setNotificationsEnabled,
} from "../notifications";

describe("notifications utility", () => {
  const originalNotification = window.Notification;

  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    if (originalNotification === undefined) {
      delete window.Notification;
    } else {
      window.Notification = originalNotification;
    }
    vi.restoreAllMocks();
  });

  it("handles unsupported Notification environments safely", async () => {
    delete window.Notification;
    expect(isNotificationSupported()).toBe(false);
    expect(getNotificationPermission()).toBe("unsupported");
    expect(await requestNotificationPermission()).toBe("unsupported");
    expect(sendDesktopNotification("Hello")).toBeNull();
  });

  it("persists enabled flag and sends notification only when granted and enabled", async () => {
    const instances = [];
    class FakeNotification {
      static permission = "default";
      static requestPermission = vi.fn(async () => {
        FakeNotification.permission = "granted";
        return "granted";
      });
      constructor(title, opts) {
        this.title = title;
        this.opts = opts;
        instances.push(this);
      }
    }
    window.Notification = FakeNotification;

    expect(isNotificationSupported()).toBe(true);
    expect(getNotificationsEnabled()).toBe(false);

    // Not granted yet -> does not send
    expect(sendDesktopNotification("Test", { body: "Wait" })).toBeNull();

    const perm = await requestNotificationPermission();
    expect(perm).toBe("granted");

    // Still disabled in localStorage -> does not send
    expect(sendDesktopNotification("Test", { body: "Disabled" })).toBeNull();

    setNotificationsEnabled(true);
    expect(getNotificationsEnabled()).toBe(true);

    const n = sendDesktopNotification("EM-Agent Alert", { body: "Quote updated", tag: "watch-1" });
    expect(n).not.toBeNull();
    expect(instances).toHaveLength(1);
    expect(instances[0].title).toBe("EM-Agent Alert");
    expect(instances[0].opts).toEqual({ body: "Quote updated", tag: "watch-1" });
  });
});
