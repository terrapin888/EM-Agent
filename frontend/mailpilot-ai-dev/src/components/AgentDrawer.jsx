import React, { useState } from "react";
import { apiUrl } from "../api/client";
import { useAgent } from "../hooks/useAgent";
import "./AgentDrawer.css";

const AgentDrawer = ({
  email,
  appPassword,
  activeMail,
  isOpen,
  onClose,
  onIssueCountChange,
  onOpenReplyDraft,
  watchPollIntervalMs,
}) => {
  const {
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
    actionFeedback,
    notificationsEnabled,
    fetchBriefing,
    handleAddRule,
    handleUpdateRule,
    handleToggleRule,
    handleDeleteRule,
    handleCheckWatchRules,
    handleToggleNotifications,
    handleCreateTodoFromText,
    handleCreateRuleFromText,
    handleSendChat,
  } = useAgent({
    email,
    appPassword,
    activeMail,
    isOpen,
    onIssueCountChange,
    watchPollIntervalMs,
  });

  const [editingRuleId, setEditingRuleId] = useState(null);
  const [editingRuleText, setEditingRuleText] = useState("");
  const [editingSaving, setEditingSaving] = useState(false);

  const startEditRule = (rule) => {
    setEditingRuleId(rule.id);
    setEditingRuleText(rule.name || "");
  };

  const cancelEditRule = () => {
    setEditingRuleId(null);
    setEditingRuleText("");
  };

  const submitEditRule = async (e) => {
    e.preventDefault();
    if (!editingRuleId || editingSaving) return;
    setEditingSaving(true);
    const ok = await handleUpdateRule(editingRuleId, editingRuleText);
    setEditingSaving(false);
    if (ok) {
      setEditingRuleId(null);
      setEditingRuleText("");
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

      {statusError && <div className="agent-error-banner" role="alert">{statusError}</div>}
      {actionFeedback && (
        <div className="agent-action-feedback" role="status">
          ✅ {actionFeedback}
        </div>
      )}

      <section className="agent-section">
        <div className="agent-section-head">
          <h4>Today's Briefing</h4>
          <div className="agent-rule-actions">
            <button
              type="button"
              className="agent-mini-btn"
              onClick={() => fetchBriefing({ useLlm: true, save: true })}
              disabled={briefingLoading}
            >
              AI Summary
            </button>
            <button
              type="button"
              className="agent-mini-btn"
              onClick={() => fetchBriefing()}
              disabled={briefingLoading}
            >
              {briefingLoading ? "Scanning..." : "Refresh"}
            </button>
          </div>
        </div>

        <p className="agent-headline">
          {briefing?.headline || "Click Refresh to inspect inbox issues."}
        </p>
        {briefing?.llm_used && briefing?.summary_text && (
          <p className="agent-llm-summary">{briefing.summary_text}</p>
        )}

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

        {email && (
          <div className="agent-rule-actions" style={{ marginTop: "6px" }}>
            <a
              className="agent-action-chip"
              href={apiUrl(`/api/agent/export?email=${encodeURIComponent(email)}&format=csv`)}
              download="em-agent-report.csv"
              style={{ textDecoration: "none" }}
            >
              📊 Export CSV
            </a>
            <a
              className="agent-action-chip"
              href={apiUrl(`/api/agent/export?email=${encodeURIComponent(email)}&format=xlsx`)}
              download="em-agent-report.xlsx"
              style={{ textDecoration: "none" }}
            >
              📑 Export Excel
            </a>
          </div>
        )}
      </section>

      <section className="agent-section">
        <div className="agent-section-head">
          <h4>Watch & Schedule Rules</h4>
          <div className="agent-rule-actions">
            <button
              type="button"
              className="agent-mini-btn"
              onClick={handleToggleNotifications}
              aria-pressed={notificationsEnabled}
            >
              {notificationsEnabled ? "🔔 Alerts On" : "🔕 Alerts Off"}
            </button>
            <button
              type="button"
              className="agent-mini-btn"
              onClick={handleCheckWatchRules}
              disabled={checkingWatch}
            >
              {checkingWatch ? "Checking..." : "Check Rules"}
            </button>
          </div>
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

        {watchAlerts.length > 0 && (
          <ul className="agent-alert-list" aria-label="Watch rule alerts">
            {watchAlerts.map((alert, idx) => (
              <li key={`${alert.rule_id}-${alert.mail_id}-${idx}`} className="agent-alert-item">
                <strong>{alert.subject}</strong>
                <span>{alert.reason}</span>
              </li>
            ))}
          </ul>
        )}

        {rules.length === 0 ? (
          <p className="agent-empty-note">No active watch or schedule rules yet.</p>
        ) : (
          <ul className="agent-rule-list">
            {rules.map((rule) => (
              <li key={rule.id} className="agent-rule-item">
                {editingRuleId === rule.id ? (
                  <form onSubmit={submitEditRule} className="agent-rule-form">
                    <input
                      type="text"
                      value={editingRuleText}
                      onChange={(e) => setEditingRuleText(e.target.value)}
                      aria-label="Edit agent rule"
                    />
                    <div className="agent-rule-actions">
                      <button type="submit" className="agent-mini-btn" disabled={editingSaving}>
                        {editingSaving ? "..." : "Save"}
                      </button>
                      <button type="button" className="agent-mini-btn" onClick={cancelEditRule}>
                        Cancel
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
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
                        onClick={() => startEditRule(rule)}
                      >
                        Edit
                      </button>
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
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="agent-section">
        <h4>Activity Timeline</h4>
        {timeline.length === 0 ? (
          <p className="agent-empty-note">No saved briefings or watch alerts yet.</p>
        ) : (
          <ul className="agent-timeline-list" aria-label="Agent activity timeline">
            {timeline.slice(-5).reverse().map((item) => (
              <li key={item.id} className="agent-timeline-item">
                <span className={`agent-rule-badge ${item.kind}`}>{item.kind}</span>
                <span>{item.content}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="agent-section agent-chat-section">
        <h4>Quick Agent Chat</h4>
        <div className="agent-chat-log">
          {chatHistory.map((item, idx) => (
            <div key={item.id ?? idx} className={`agent-chat-msg ${item.sender}`}>
              <div>{item.text}</div>
              {item.sender === "agent" && item.text && (
                <div className="agent-msg-actions">
                  <button
                    type="button"
                    className="agent-action-chip"
                    onClick={() => handleCreateTodoFromText(item.text)}
                  >
                    + Todo
                  </button>
                  <button
                    type="button"
                    className="agent-action-chip"
                    onClick={() => handleCreateRuleFromText(item.text)}
                  >
                    Save Rule
                  </button>
                  {typeof onOpenReplyDraft === "function" && (
                    <button
                      type="button"
                      className="agent-action-chip"
                      onClick={() =>
                        onOpenReplyDraft({
                          to: activeMail?.from || "",
                          subject: activeMail?.subject
                            ? activeMail.subject.startsWith("Re:")
                              ? activeMail.subject
                              : `Re: ${activeMail.subject}`
                            : "",
                          body: item.text,
                          isAIGenerated: true,
                        })
                      }
                    >
                      Reply Draft
                    </button>
                  )}
                </div>
              )}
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
