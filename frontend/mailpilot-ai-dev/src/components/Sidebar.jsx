// components/Sidebar.jsx (modified version)
import React, { useState, useEffect } from "react";
import "./Sidebar.css";
import { apiUrl } from "../api/client";

// ✅ Added "Todos" tag
const tags = ["Inbox", "Sent", "Important", "Spam", "Security alerts", "Todos", "AI Chatbot"];

// ✅ Icon mapping per tag (added Todos)
const getTagIcon = (tag) => {
  switch (tag) {
    case "Inbox":
      return "📬";
    case "Sent":
      return "📤";
    case "Important":
      return "⭐";
    case "Spam":
      return "🚫";
    case "Security alerts":
      return "🔒";
    case "Todos":  // ✅ newly added
      return "📋";
    case "AI Chatbot":
      return "🤖";
    default:
      return "📁";
  }
};

const Sidebar = ({
  selectedTag,
  setSelectedTag,
  onCompose,
  onLogout,
  userEmail,
}) => {
  // Usage display state
  const [showUsageBar, setShowUsageBar] = useState(true);
  const [quotaWarning, setQuotaWarning] = useState(80);
  const [emailCount, setEmailCount] = useState(0);
  const [estimatedQuota, setEstimatedQuota] = useState(15000); // Gmail's default 15GB converted to mail count

  // Load usage settings
  useEffect(() => {
    fetchUsageSettings();
    fetchEmailCount();
  }, []);

  const fetchUsageSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) {
        console.error('[Sidebar] no user email.');
        return;
      }
      
      // Usage settings were removed from the new settings structure, so use defaults
      console.log('[📊 Sidebar] usage settings: using defaults (removed from new settings structure)');
      
      // Set defaults
      setShowUsageBar(false); // disable usage display
      setQuotaWarning(80);    // default quota warning 80%
    } catch (error) {
      console.error('[Sidebar] failed to load usage settings:', error);
    }
  };

  const fetchEmailCount = async () => {
    try {
      const response = await fetch(apiUrl("/api/emails/stored"), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({ email: userEmail })
      });
      
      const data = await response.json();
      if (data.emails) {
        setEmailCount(data.emails.length);
      }
    } catch (error) {
      console.error('[Sidebar] failed to fetch mail count:', error);
    }
  };

  const handleLogoutClick = () => {
    const isConfirmed = window.confirm(
      `Are you sure you want to log out?\n\nCurrent account: ${userEmail}\n\nLogging out will reset all data.`
    );

    if (isConfirmed) {
      console.log("[🚪 Logout confirmed] user confirmed logout.");
      onLogout();
    }
  };

  // Calculate usage
  const usagePercentage = Math.min((emailCount / estimatedQuota) * 100, 100);
  const isWarningLevel = usagePercentage >= quotaWarning;
  
  const getUsageColor = () => {
    if (usagePercentage >= 90) return '#dc3545'; // red
    if (usagePercentage >= quotaWarning) return '#fd7e14'; // orange
    return '#28a745'; // green
  };

  // ✅ Tag click handler (explicitly created function)
  const handleTagClick = (tag) => {
    console.log("[🏷️ Tag clicked]", tag);
    setSelectedTag(tag);
  };

  return (
    <div className="sidebar">
      <div className="logo">
        <div className="logo-icon">
          <svg viewBox="0 0 24 24" fill="white">
            <path d="M20 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 4l-8 5-8-5V6l8 5 8-5v2z" />
          </svg>
        </div>
        <span className="logo-text">E.M.Pilot</span>
      </div>

      {/* ✅ Show user info */}
      <div
        style={{
          padding: "8px 12px",
          backgroundColor: "#e8f4fd",
          border: "1px solid #bee5eb",
          borderRadius: "6px",
          marginBottom: "15px",
          fontSize: "12px",
          color: "#495057",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "6px",
            fontWeight: "500",
          }}
        >
          <span>👤</span>
          <span
            style={{
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
            }}
          >
            {userEmail}
          </span>
        </div>
        <div
          style={{
            marginTop: "4px",
            fontSize: "11px",
            color: "#28a745",
            fontWeight: "500",
          }}
        >
          🟢 Online
        </div>
      </div>

      {/* Usage bar */}
      {showUsageBar && (
        <div
          style={{
            padding: "10px 12px",
            backgroundColor: "#f8f9fa",
            border: "1px solid #dee2e6",
            borderRadius: "6px",
            marginBottom: "15px",
            fontSize: "12px"
          }}
        >
          <div style={{ 
            display: "flex", 
            justifyContent: "space-between", 
            alignItems: "center",
            marginBottom: "6px"
          }}>
            <span style={{ fontWeight: "500", color: "#495057" }}>
              📊 Mail usage
            </span>
            <span style={{ 
              fontSize: "11px", 
              color: isWarningLevel ? getUsageColor() : "#6c757d",
              fontWeight: isWarningLevel ? "600" : "normal"
            }}>
              {emailCount.toLocaleString()}/{estimatedQuota.toLocaleString()}
            </span>
          </div>
          
          <div style={{
            width: "100%",
            height: "6px",
            backgroundColor: "#e9ecef",
            borderRadius: "3px",
            overflow: "hidden"
          }}>
            <div style={{
              width: `${usagePercentage}%`,
              height: "100%",
              backgroundColor: getUsageColor(),
              transition: "width 0.3s ease"
            }} />
          </div>
          
          <div style={{
            marginTop: "4px",
            fontSize: "10px",
            color: "#6c757d",
            textAlign: "center"
          }}>
            {usagePercentage.toFixed(1)}% used
            {isWarningLevel && (
              <span style={{ color: getUsageColor(), fontWeight: "600" }}>
                {" "}⚠️ Warning
              </span>
            )}
          </div>
        </div>
      )}

      <button
        className="setting-button"
        onClick={onCompose}
        style={{ width: "100%", marginBottom: "20px" }}
      >
        ✏️ Compose
      </button>

      {/* ✅ Tag list - includes "Todos" */}
      <ul style={{ listStyle: "none", padding: 0 }}>
        {tags.map((tag) => (
          <li
            key={tag}
            className={selectedTag === tag ? "active" : ""}
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              handleTagClick(tag);
            }}
            style={{
              padding: "8px 12px",
              margin: "0 0 8px 0",
              cursor: "pointer",
              borderRadius: "6px",
              color: selectedTag === tag ? "white" : "#333",
              backgroundColor: selectedTag === tag ? "#007bff" : "transparent",
              transition: "all 0.2s ease",
              userSelect: "none", // ✅ prevent text selection
              display: "flex",
              alignItems: "center",
              gap: "8px",
            }}
            onMouseEnter={(e) => {
              if (selectedTag !== tag) {
                e.target.style.backgroundColor = "#e0e0e0";
              }
            }}
            onMouseLeave={(e) => {
              if (selectedTag !== tag) {
                e.target.style.backgroundColor = "transparent";
              }
            }}
          >
            <span style={{ fontSize: "16px" }}>{getTagIcon(tag)}</span>
            <span>{tag}</span>
          </li>
        ))}
      </ul>

      {/* ✅ Bottom logout section */}
      <div
        style={{
          position: "absolute",
          bottom: "20px",
          left: "20px",
          right: "20px",
          paddingTop: "15px",
          borderTop: "1px solid #dee2e6",
        }}
      >
        {/* Logout button */}
        <button
          className="setting-button"
          onClick={handleLogoutClick}
          style={{
            width: "100%",
            backgroundColor: "#dc3545",
            color: "white",
            fontSize: "13px",
            fontWeight: "bold",
          }}
        >
          🚪 Logout
        </button>
      </div>
    </div>
  );
};

export default Sidebar;
