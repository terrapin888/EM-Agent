import React, { useEffect, useState } from "react";
import "./AgentDrawer.css";

const API = "http://localhost:5001/api";

const AgentDrawer = ({ email, appPassword, activeMail, isOpen, onClose }) => {
  const [briefing, setBriefing] = useState(null);
  const [briefingLoading, setBriefingLoading] = useState(false);
  const [rules, setRules] = useState([]);
  const [ruleInput, setRuleInput] = useState("");
  const [ruleSaving, setRuleSaving] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);
  const [statusError, setStatusError] = useState("");

  useEffect(() => {
    if (isOpen && email) {
      fetchBriefing();
      fetchRules();
    }
  }, [isOpen, email]);

  const fetchBriefing = async () => {
    if (!email) return;
    setBriefingLoading(true);
    setStatusError("");
    try {
      const resp = await fetch(
        `${API}/agent/briefing?email=${encodeURIComponent(email)}`,
        { credentials: "include" }
      );
      const data = await resp.json();
      if (resp.ok && data.success) {
        setBriefing(data.briefing);
      } else {
        setStatusError(data.error || "Failed to load briefing.");
      }
    } catch (err) {
      setStatusError(err.message || "Unable to connect to agent service.");
    } finally {
      setBriefingLoading(false);
    }
  };

  const fetchRules = async () => {
    if (!email) return;
    try {
      const resp = await fetch(
        `${API}/agent/rules?email=${encodeURIComponent(email)}`,
        { credentials: "include" }
      );
      const data = await resp.json();
      if (resp.ok && data.success) {
        setRules(data.rules || []);
      }
    } catch {
      // Keep silent on background rule load
    }
  };

  const handleAddRule = async (e) => {
    e.preventDefault();
    const cmd = ruleInput.trim();
    if (!cmd || !email || ruleSaving) return;
    setRuleSaving(true);
    setStatusError("");
    try {
      const resp = await fetch(`${API}/agent/rules`, {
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

  const handleToggleRule = async (rule) => {
    try {
      const resp = await fetch(`${API}/agent/rules/${rule.id}`, {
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
        `${API}/agent/rules/${ruleId}?email=${encodeURIComponent(email)}`,
        { method: "DELETE", credentials: "include" }
      );
      if (resp.ok) {
        setRules((prev) => prev.filter((r) => r.id !== ruleId));
      }
    } catch {
      // Ignore transient delete error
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
      const resp = await fetch(`${API}/chatbot`, {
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

  if (!isOpen) return null;

  const issues = briefing?.issues || [];
  const categories = briefing?.categories || {};

  return (
    <aside className="agent-drawer" aria-label="Proactive AI Agent">
      <div className="agent-drawer-header">
        <div>
          <h3>Proactive Agent</h3>
          {activeMail?.subject && (
            <span className="agent-context-pill">Context: {activeMail.subject}</span>
          )}
        </div>
        <button
          type="button"
          className="agent-close-btn"
          aria-label="Close AI Agent Drawer"
          onClick={onClose}
        >
          ✕
        </button>
      </div>

      {statusError && <div className="agent-error-banner">{statusError}</div>}

      <section className="agent-section">
        <div className="agent-section-head">
          <h4>Today's Briefing</h4>
          <button
            type="button"
            className="agent-mini-btn"
            onClick={fetchBriefing}
            disabled={briefingLoading}
          >
            {briefingLoading ? "Scanning..." : "Refresh"}
          </button>
        </div>

        <p className="agent-headline">
          {briefing?.headline || "Click Refresh to inspect inbox issues."}
        </p>

        {Object.keys(categories).length > 0 && (
          <div className="agent-category-row">
            {Object.entries(categories).map(([tag, count]) => (
              <span key={tag} className="agent-category-chip">
                {tag}: {count}
              </span>
            ))}
          </div>
        )}

        {issues.length > 0 && (
          <ul className="agent-issue-list">
            {issues.slice(0, 5).map((issue, idx) => (
              <li key={`${issue.type}-${idx}`} className="agent-issue-item">
                <strong>{issue.title}</strong>
                <span>{issue.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="agent-section">
        <div className="agent-section-head">
          <h4>Watch & Schedule Rules</h4>
        </div>

        <form onSubmit={handleAddRule} className="agent-rule-form">
          <input
            type="text"
            value={ruleInput}
            onChange={(e) => setRuleInput(e.target.value)}
            placeholder="e.g. Every morning at 09:00 send briefing"
            aria-label="New agent rule"
          />
          <button type="submit" className="agent-mini-btn" disabled={ruleSaving}>
            {ruleSaving ? "..." : "Add Rule"}
          </button>
        </form>

        {rules.length === 0 ? (
          <p className="agent-empty-note">No active watch or schedule rules yet.</p>
        ) : (
          <ul className="agent-rule-list">
            {rules.map((rule) => (
              <li key={rule.id} className="agent-rule-item">
                <div className="agent-rule-meta">
                  <span className={`agent-rule-badge ${rule.rule_type}`}>
                    {rule.rule_type}
                  </span>
                  <span className="agent-rule-name">{rule.name}</span>
                </div>
                <div className="agent-rule-actions">
                  <button
                    type="button"
                    className="agent-mini-btn"
                    onClick={() => handleToggleRule(rule)}
                  >
                    {rule.enabled ? "Pause" : "Resume"}
                  </button>
                  <button
                    type="button"
                    className="agent-mini-btn danger"
                    onClick={() => handleDeleteRule(rule.id)}
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="agent-section agent-chat-section">
        <h4>Quick Agent Chat</h4>
        <div className="agent-chat-log">
          {chatHistory.map((item, idx) => (
            <div key={idx} className={`agent-chat-msg ${item.sender}`}>
              {item.text}
            </div>
          ))}
        </div>
        <form onSubmit={handleSendChat} className="agent-rule-form">
          <input
            type="text"
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            placeholder="Ask agent about mails or rules..."
            aria-label="Quick agent message"
          />
          <button type="submit" className="agent-mini-btn" disabled={chatLoading}>
            {chatLoading ? "..." : "Send"}
          </button>
        </form>
      </section>
    </aside>
  );
};

export default AgentDrawer;
