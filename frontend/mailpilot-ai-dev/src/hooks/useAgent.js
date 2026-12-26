import { useCallback, useEffect, useRef, useState } from "react";
import { apiUrl } from "../api/client";
import {
  getNotificationPermission,
  getNotificationsEnabled,
  requestNotificationPermission,
  sendDesktopNotification,
  setNotificationsEnabled,
} from "../utils/notifications";

/**
 * Manages proactive briefing, watch/schedule rules, watch checks,
 * and quick contextual chat state for AgentDrawer.
 */
export function useAgent({ email, appPassword, activeMail, isOpen, onIssueCountChange }) {
  const [briefing, setBriefing] = useState(null);
  const [briefingLoading, setBriefingLoading] = useState(false);
  const [rules, setRules] = useState([]);
  const [ruleInput, setRuleInput] = useState("");
  const [ruleSaving, setRuleSaving] = useState(false);
  const [watchAlerts, setWatchAlerts] = useState([]);
  const [checkingWatch, setCheckingWatch] = useState(false);
  const [timeline, setTimeline] = useState([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);
  const [statusError, setStatusError] = useState("");
  const [notificationsEnabled, setNotificationsEnabledState] = useState(() =>
    getNotificationsEnabled()
  );
  const [notificationPermission, setNotificationPermission] = useState(() =>
    getNotificationPermission()
  );
  const lastNotifiedRef = useRef("");

  const handleToggleNotifications = async () => {
    if (notificationsEnabled) {
      setNotificationsEnabled(false);
      setNotificationsEnabledState(false);
      return;
    }
    const perm = await requestNotificationPermission();
    setNotificationPermission(perm);
    if (perm === "granted") {
      setNotificationsEnabled(true);
      setNotificationsEnabledState(true);
      sendDesktopNotification("EM-Agent Alerts Enabled", {
        body: "You will be notified when Watch Rules or urgent briefings trigger.",
        tag: "em-agent-alerts-enabled",
      });
    } else if (perm === "unsupported") {
      setStatusError("Browser desktop notifications are not supported here.");
    } else {
      setStatusError("Notification permission was denied by the browser.");
    }
  };

  const fetchTimeline = useCallback(async () => {
    if (!email) return;
    try {
      const resp = await fetch(
        apiUrl(`/api/agent/messages?email=${encodeURIComponent(email)}&limit=30`),
        { credentials: "include" }
      );
      const data = await resp.json();
      if (resp.ok && data.success) {
        setTimeline(Array.isArray(data.messages) ? data.messages : []);
      }
    } catch {
      // Keep silent on background timeline load
    }
  }, [email]);

  const fetchBriefing = useCallback(async ({ useLlm = false, save = false } = {}) => {
    if (!email) return;
    setBriefingLoading(true);
    setStatusError("");
    try {
      const params = new URLSearchParams({ email });
      if (useLlm) params.set("use_llm", "true");
      if (save) params.set("save", "true");
      const resp = await fetch(
        apiUrl(`/api/agent/briefing?${params.toString()}`),
        { credentials: "include" }
      );
      const data = await resp.json();
      if (resp.ok && data.success) {
        setBriefing(data.briefing);
        if (typeof onIssueCountChange === "function") {
          onIssueCountChange((data.briefing?.issues || []).length);
        }
        if (save) {
          fetchTimeline();
        }
      } else {
        setStatusError(data.error || "Failed to load briefing.");
      }
    } catch (err) {
      setStatusError(err.message || "Unable to connect to agent service.");
    } finally {
      setBriefingLoading(false);
    }
  }, [email, fetchTimeline, onIssueCountChange]);

  const fetchRules = useCallback(async () => {
    if (!email) return;
    try {
      const resp = await fetch(
        apiUrl(`/api/agent/rules?email=${encodeURIComponent(email)}`),
        { credentials: "include" }
      );
      const data = await resp.json();
      if (resp.ok && data.success) {
        setRules(data.rules || []);
      }
    } catch {
      // Keep silent on background rule load
    }
  }, [email]);

  useEffect(() => {
    if (isOpen && email) {
      fetchBriefing();
      fetchRules();
      fetchTimeline();
    }
  }, [isOpen, email, fetchBriefing, fetchRules, fetchTimeline]);

  const handleAddRule = async (e) => {
    e.preventDefault();
    const cmd = ruleInput.trim();
    if (!cmd || !email || ruleSaving) return;
    setRuleSaving(true);
    setStatusError("");
    try {
      const resp = await fetch(apiUrl("/api/agent/rules"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, command: cmd }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.success) {
        throw new Error(data.error || "Failed to add rule");
      }
      setRules((prev) => [data.rule, ...prev]);
      setRuleInput("");
    } catch (err) {
      setStatusError(err.message);
    } finally {
      setRuleSaving(false);
    }
  };

  const handleUpdateRule = async (ruleId, command) => {
    const trimmed = (command || "").trim();
    if (!trimmed || !email) return false;
    setStatusError("");
    try {
      const resp = await fetch(apiUrl(`/api/agent/rules/${ruleId}`), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, command: trimmed }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.success) {
        throw new Error(data.error || "Failed to update rule");
      }
      setRules((prev) => prev.map((r) => (r.id === ruleId ? data.rule : r)));
      return true;
    } catch (err) {
      setStatusError(err.message || "Failed to update rule");
      return false;
    }
  };

  const handleToggleRule = async (rule) => {
    try {
      const resp = await fetch(apiUrl(`/api/agent/rules/${rule.id}`), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, enabled: !rule.enabled }),
      });
      const data = await resp.json();
      if (resp.ok && data.success) {
        setRules((prev) => prev.map((r) => (r.id === rule.id ? data.rule : r)));
      }
    } catch {
      // Ignore transient toggle error
    }
  };

  const handleDeleteRule = async (ruleId) => {
    try {
      const resp = await fetch(
        apiUrl(`/api/agent/rules/${ruleId}?email=${encodeURIComponent(email)}`),
        { method: "DELETE", credentials: "include" }
      );
      if (resp.ok) {
        setRules((prev) => prev.filter((r) => r.id !== ruleId));
      }
    } catch {
      // Ignore transient delete error
    }
  };

  const handleCheckWatchRules = async () => {
    if (!email || checkingWatch) return;
    setCheckingWatch(true);
    setStatusError("");
    try {
      const resp = await fetch(apiUrl("/api/agent/watch/check"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, save_alerts: true }),
      });
      const data = await resp.json();
      if (resp.ok && data.success) {
        const alerts = data.alerts || [];
        setWatchAlerts(alerts);
        if (alerts.length > 0 && notificationsEnabled) {
          const top = alerts[0];
          const dedupeKey = `watch-${top.rule_id}-${top.mail_id}-${alerts.length}`;
          if (lastNotifiedRef.current !== dedupeKey) {
            lastNotifiedRef.current = dedupeKey;
            sendDesktopNotification(`EM-Agent Watch Alert (${alerts.length})`, {
              body: `${top.subject || "Matching mail"} — ${top.reason || "Rule matched"}`,
              tag: dedupeKey,
            });
          }
        }
        fetchTimeline();
      } else {
        setStatusError(data.error || "Failed to check watch rules.");
      }
    } catch (err) {
      setStatusError(err.message || "Unable to evaluate watch rules.");
    } finally {
      setCheckingWatch(false);
    }
  };

  const handleSendChat = async (e) => {
    e.preventDefault();
    const prompt = chatInput.trim();
    if (!prompt || !email || chatLoading) return;

    const contextualPrompt =
      activeMail && activeMail.subject
        ? `[Context mail: "${activeMail.subject}" from ${activeMail.from || "unknown"}] ${prompt}`
        : prompt;

    setChatHistory((prev) => [...prev, { sender: "user", text: prompt }]);
    setChatInput("");
    setChatLoading(true);
    try {
      const resp = await fetch(apiUrl("/api/chatbot"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          email,
          app_password: appPassword,
          user_input: contextualPrompt,
        }),
      });
      const data = await resp.json();
      setChatHistory((prev) => [
        ...prev,
        {
          sender: "agent",
          text: resp.ok
            ? data.response || "Done."
            : data.error || "Unable to process request.",
        },
      ]);
    } catch {
      setChatHistory((prev) => [
        ...prev,
        { sender: "agent", text: "Connection error while contacting agent." },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  return {
    briefing,
    briefingLoading,
    rules,
    ruleInput,
    setRuleInput,
    ruleSaving,
    watchAlerts,
    checkingWatch,
    timeline,
    chatInput,
    setChatInput,
    chatLoading,
    chatHistory,
    statusError,
    notificationsEnabled,
    notificationPermission,
    fetchBriefing,
    handleAddRule,
    handleUpdateRule,
    handleToggleRule,
    handleDeleteRule,
    handleCheckWatchRules,
    handleToggleNotifications,
    handleSendChat,
  };
}
