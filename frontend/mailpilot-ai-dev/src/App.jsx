// App.jsx (version with TodoDashboard integrated)
import React, { useState, useEffect, useRef } from "react";
import Sidebar from "./components/Sidebar";
import SearchBar from "./components/SearchBar";
import MailList from "./components/MailList";
import MailDetail from "./components/MailDetail";
import BackendTestButton from "./components/BackendTestButtons";
import GmailSummaryForm from "./components/GmailSummaryForm";
import Login from "./components/Login";
import WriteMail from "./components/WriteMail";
import Chatbot from "./components/Chatbot";
import TodoDashboard from "./components/TodoDashboard";  // ✅ newly added
import DetailedSettings from "./components/DetailedSettings";  // detailed settings component
import AgentDrawer from "./components/AgentDrawer";
import { useLanguage } from "./contexts/LanguageContext";
import { apiUrl } from "./api/client";

// ✅ Move date parsing to the App level for consistency
const parseDate = (dateStr) => {
  const parsed = new Date(dateStr);
  if (!isNaN(parsed)) return parsed;

  const koreanMatch = dateStr.match(
    /(?:(\d{4})[./-])?(\d{1,2})[./-](\d{1,2})/
  );
  if (koreanMatch) {
    const year = koreanMatch[1] || new Date().getFullYear();
    const month = koreanMatch[2].padStart(2, "0");
    const day = koreanMatch[3].padStart(2, "0");
    return new Date(`${year}-${month}-${day}`);
  }

  return new Date();
};

const App = ({ email, appPassword, onLogout }) => {
  const { t, changeLanguage } = useLanguage();
  const [emails, setEmails] = useState([]);
  const [selectedTag, setSelectedTag] = useState("Inbox");
  const [selectedEmail, setSelectedEmail] = useState(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [isComposing, setIsComposing] = useState(false);
  const [viewingEmail, setViewingEmail] = useState(null);
  const [lastFetchTime, setLastFetchTime] = useState(null);
  const [selectedIds, setSelectedIds] = useState([]); // checkboxes
  const [isGeneratingAI, setIsGeneratingAI] = useState(false); // AI reply generation state
  const [showAIModal, setShowAIModal] = useState(false); // AI reply modal visibility
  const [aiModalEmail, setAiModalEmail] = useState(null); // email used in the AI modal
  const [userIntent, setUserIntent] = useState(""); // user intent
  const [showSettings, setShowSettings] = useState(false); // settings screen visibility
  const [showAgentDrawer, setShowAgentDrawer] = useState(false); // right-side proactive agent drawer
  const [agentIssueCount, setAgentIssueCount] = useState(0);
  const [theme, setTheme] = useState('light'); // theme setting (light/dark)
  const [uiFontSettings, setUiFontSettings] = useState({
    uiFontFamily: 'system',
    uiFontSize: '14px'
  }); // UI font settings

  const gmailRef = useRef(null); // ✅ ref for the refresh button
  
  // Fetch and apply settings
  useEffect(() => {
    if (email) {
      fetchUIFontSettings();
      fetchThemeSettings(); // also fetch theme settings
    }
    
    // Settings update event listener
    const handleSettingsUpdate = () => {
      console.log('[🎨 Settings] settings update event received');
      fetchUIFontSettings();
      fetchThemeSettings(); // also refresh theme settings
    };
    
    window.addEventListener('settingsUpdated', handleSettingsUpdate);
    
    return () => {
      window.removeEventListener('settingsUpdated', handleSettingsUpdate);
    };
  }, [email]); // added email dependency
  
  useEffect(() =>{
    setViewingEmail(null);
    setSelectedEmail(null);
    setIsComposing(false);
  }, [selectedTag]);

  const fetchUIFontSettings = async () => {
    try {
      const userEmail = email || localStorage.getItem('email');
      if (!userEmail) {
        console.log('[🎨 Font] no user email');
        return;
      }
      
      console.log('[🎨 Font] API request:', apiUrl(`/api/settings/GENERAL/WRITE?email=${encodeURIComponent(userEmail)}`));
      
      const response = await fetch(apiUrl(`/api/settings/GENERAL/WRITE?email=${encodeURIComponent(userEmail)}`), {
        credentials: 'include'
      });
      const data = await response.json();
      
      console.log('[🎨 Font] full API response:', data);
      
      if (data.success && data.settings) {
        console.log('[🎨 Font] actual settings data:', data.settings);
        const fontFamily = data.settings.fontFamily || 'system';
        const fontSize = data.settings.fontSize || '14px';
        
        console.log('[🎨 Font] extracted values:', { fontFamily, fontSize });
        
        setUiFontSettings({ uiFontFamily: fontFamily, uiFontSize: fontSize });
        applyUIFontSettings(fontFamily, fontSize);
        
        console.log('[🎨 Font] applying UI font:', fontFamily, fontSize);
      } else {
        console.error('[🎨 Font] no settings data or request failed:', data);
      }
    } catch (error) {
      console.error('[🎨 Font] failed to load settings:', error);
    }
  };
  
  const applyUIFontSettings = (fontFamily, fontSize) => {
    console.log('[🎨 Font debug] applying settings:', fontFamily, fontSize);
    
    // Map font names to CSS class names
    const fontClassMap = {
      'system': 'font-system',
      'Arial': 'font-arial',
      'Dotum': 'font-dotum',
      'Malgun Gothic': 'font-malgun',
      'Gulim': 'font-gulim',
      'Batang': 'font-batang',
      'Gungsuh': 'font-gungsuh',
      'Times New Roman': 'font-times',
      'Helvetica': 'font-helvetica',
      'Verdana': 'font-verdana',
      'Georgia': 'font-georgia',
      'Courier New': 'font-courier'
    };
    
    const fontClass = fontClassMap[fontFamily] || 'font-system';
    const sizeClass = `size-${fontSize}`;
    
    // Remove existing font/size classes
    document.body.classList.remove(
      ...Object.values(fontClassMap),
      'size-10px', 'size-11px', 'size-12px', 'size-13px', 'size-14px',
      'size-15px', 'size-16px', 'size-18px', 'size-20px', 'size-22px'
    );
    
    // Add new classes
    document.body.classList.add(fontClass, sizeClass);
    
    console.log('[🎨 Font applied] classes:', fontClass, sizeClass);
  };

  // Fetch theme settings
  const fetchThemeSettings = async () => {
    try {
      const userEmail = email || localStorage.getItem('email');
      if (!userEmail) {
        console.log('[🌙 Theme] no user email');
        return;
      }
      
      console.log('[🌙 Theme] API request:', apiUrl(`/api/settings/GENERAL/THEME?email=${encodeURIComponent(userEmail)}`));
      
      const response = await fetch(apiUrl(`/api/settings/GENERAL/THEME?email=${encodeURIComponent(userEmail)}`), {
        credentials: 'include'
      });
      const data = await response.json();
      
      console.log('[🌙 Theme] API response:', data);
      
      if (data.success && data.settings && data.settings.appearance) {
        const themeValue = data.settings.appearance;
        console.log('[🌙 Theme] saved theme:', themeValue);
        
        // In auto mode, check the system setting
        let actualTheme = themeValue;
        if (themeValue === 'auto') {
          actualTheme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
          console.log('[🌙 Theme] detected system theme:', actualTheme);
        }
        
        setTheme(actualTheme);
        applyTheme(actualTheme);
        
        console.log('[🌙 Theme] theme applied:', actualTheme);
      } else {
        console.log('[🌙 Theme] no saved theme, using default (light)');
        setTheme('light');
        applyTheme('light');
      }
    } catch (error) {
      console.error('[🌙 Theme] failed to load settings:', error);
    }
  };
  
  
  // Apply theme
  const applyTheme = (themeValue) => {
    const root = document.documentElement;
    if (themeValue === 'dark') {
      root.classList.add('dark-theme');
    } else {
      root.classList.remove('dark-theme');
    }
    console.log(`[🌙 Theme] applying ${themeValue} mode`);
  };
  

  // ✅ Auto-refresh after login (fetch new mail) - only on login
  useEffect(() => {
    if (email && appPassword) {
      console.log(`[🔄 Fetching mail after login] logged in: ${!!email}`);
      
      // Delay to avoid duplicates
      const timer = setTimeout(() => {
        gmailRef.current?.refetch();
      }, 300); // run after 0.3s
      
      // Cleanup: cancel the timer on unmount or dependency change
      return () => clearTimeout(timer);
    }
  }, [email, appPassword]); // removed selectedTag dependency - run only on login

  // Generate AI reply
  const generateAIReply = async (originalEmail, userIntent = "") => {
    setIsGeneratingAI(true);
    try {
      console.log("[🤖 AI reply generation started]", originalEmail.subject, userIntent ? `intent: ${userIntent}` : "");

      const response = await fetch(
        apiUrl("/api/generate-ai-reply"),
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          credentials: "include", // ✅ include session cookie
          body: JSON.stringify({
            sender: originalEmail.from,
            subject: originalEmail.subject,
            body: originalEmail.body,
            email: email, // ✅ add current user email
            user_intent: userIntent, // ✅ add user intent
          }),
        }
      );

      const data = await response.json();

      if (response.ok && data.success) {
        console.log("[✅ AI reply generated]");

        // Extract sender email
        const sender =
          originalEmail.from.match(/<(.+?)>/)?.[1] || originalEmail.from;

        // Quote header for the original mail
        const replyHeader = `\n\n---------------------------------------------------\nOn ${originalEmail.date}, <${sender}> wrote:\n${originalEmail.body}`;

        // Combine the AI-generated reply with the original mail
        const aiReplyWithOriginal = data.ai_reply + replyHeader;

        // Put the AI reply into the compose form
        setSelectedEmail({
          to: sender,
          subject: `RE: ${originalEmail.subject}`,
          body: aiReplyWithOriginal,
          isAIGenerated: true, // marks AI-generated
        });

        // Switch to compose mode
        setTimeout(() => {
          setIsComposing(true);
          setViewingEmail(null);
        }, 10);

        alert("🤖 AI reply generated!");
      } else {
        console.error("[❗AI reply generation failed]", data.error);
        alert(`AI reply generation failed: ${data.error}`);
      }
    } catch (error) {
      console.error("[❗AI reply request error]", error);
      alert("An error occurred while generating the AI reply.");
    } finally {
      setIsGeneratingAI(false);
    }
  };

  // Open AI reply modal
  const openAIModal = (emailToReply) => {
    setAiModalEmail(emailToReply);
    setUserIntent("");
    setShowAIModal(true);
  };

  // Close AI reply modal
  const closeAIModal = () => {
    setShowAIModal(false);
    setAiModalEmail(null);
    setUserIntent("");
  };

  // Run AI reply generation from the modal
  const handleAIModalSubmit = async () => {
    if (aiModalEmail) {
      closeAIModal();
      await generateAIReply(aiModalEmail, userIntent);
    }
  };

  // ✅ Tag mapping (added inbox/sent)
  const tagMap = {
    "Inbox": "inbox",
    "Sent": "sent",
    "Important": ["university.", "company."], // university + company
    Spam: "spam mail.",
    "Security alerts": "security alert.",
    "Todos": "todo_dashboard", // ✅ newly added
    "AI Chatbot": "chatbot", // added chatbot
  };

  const requiredTag = tagMap[selectedTag];

  const filteredEmails = emails.filter((emailItem) => {
    let matchesTag = true;

    if (requiredTag) {
      if (selectedTag === "Inbox") {
        // Inbox only: classification is not "sent"
        matchesTag = emailItem.classification !== "sent";
      } else if (selectedTag === "Sent") {
        // Sent only: classification is "sent"
        matchesTag = emailItem.classification === "sent";
      } else if (selectedTag === "Important") {
        // Important: university. or company. classification (inbox only)
        matchesTag =
          emailItem.classification !== "sent" && 
          (emailItem.classification?.toLowerCase() === "university." ||
           emailItem.classification?.toLowerCase() === "company.");
      } else if (selectedTag === "Spam") {
        // Spam: spam mail. classification (inbox only)
        matchesTag = 
          emailItem.classification !== "sent" &&
          emailItem.classification?.toLowerCase() === "spam mail.";
      } else if (selectedTag === "Security alerts") {
        // Security alerts: security alert. classification (inbox only)
        matchesTag =
          emailItem.classification !== "sent" &&
          emailItem.classification?.toLowerCase() === "security alert.";
      }
    }

    const matchesSearch =
      emailItem.subject.toLowerCase().includes(searchTerm.toLowerCase()) ||
      emailItem.from.toLowerCase().includes(searchTerm.toLowerCase());

    return matchesTag && matchesSearch;
  });

  // Login state is managed in main.jsx, so removed here

  return (
    <div className="app-container">
      <Sidebar
        selectedTag={selectedTag}
        setSelectedTag={setSelectedTag}
        onCompose={() => {
          setIsComposing(true);
          setSelectedEmail(null);
        }}
        onLogout={onLogout} // ✅ pass logout function
        userEmail={email} // ✅ pass current user email
      />

      <div className="main-panel">
        {/* ✅ Show search bar and refresh button only when not on Todos or Chatbot */}
        {selectedTag !== "Todos" && selectedTag !== "AI Chatbot" && (
          <>
            <SearchBar searchTerm={searchTerm} onSearch={setSearchTerm} />
            
            {/* ✅ Refresh and settings buttons */}
            <div style={{ padding: "8px 16px", display: "flex", gap: "10px", alignItems: "center" }}>
              <button
                className="setting-button"
                onClick={() => gmailRef.current?.refetch()}
              >
                🔄 {t.common.mailRefresh}
              </button>
              
              
              <button
                className="setting-button"
                aria-label="Toggle AI Agent Drawer"
                onClick={() => setShowAgentDrawer((prev) => !prev)}
                style={{ marginLeft: "auto" }}
              >
                🤖 Agent
                {agentIssueCount > 0 && (
                  <span className="agent-badge-count" aria-label={`${agentIssueCount} agent alerts`}>
                    {agentIssueCount}
                  </span>
                )}
              </button>

              <button
                className="setting-button"
                onClick={() => setShowSettings(true)}
              >
                ⚙️ {t.common.settings}
              </button>
            </div>
          </>
        )}

        {/* ✅ Always render GmailSummaryForm inside visible main panel so loading/error banners show */}
        <GmailSummaryForm
          ref={gmailRef}
          email={email}
          appPassword={appPassword}
          after={lastFetchTime}
          selectedTag={selectedTag}
          setEmails={(newMails, opts = {}) => {
              const isPartial = opts?.partial === true;
              const isReplacePartial = opts?.replacePartial === true;

              setEmails((prev) => {
                console.log("New mails:", newMails.length);
                console.log("Existing mails:", prev.length);

                // Check whether this is the first load (or replacing an early partial sent load)
                const isFirstLoad = prev.length === 0 || isPartial || isReplacePartial;

                if (isFirstLoad) {
                  // ✅ First load / progressive merge: deduplicate, sort newest-first
                  console.log("First load - sorting new mails by date");
                  const seen = new Set();
                  const deduped = [];
                  for (const mail of newMails) {
                    const key = mail.id || `${mail.subject}-${mail.from}-${mail.date}`;
                    if (seen.has(key)) continue;
                    seen.add(key);
                    deduped.push(mail);
                  }
                  const sorted = deduped.sort((a, b) => {
                    const dateA = parseDate(a.date);
                    const dateB = parseDate(b.date);
                    return dateB - dateA; // descending: newest on top
                  });
                  console.log("First load sort complete:", sorted.length);
                  // On first load, show all mails in MailDetail
                  setSelectedEmail(sorted);
                  return sorted;
                } else {
                  // ✅ Refresh: filter only mails newer than existing ones
                  console.log("Refresh - filtering only mails newer than existing ones");

                  // Find the newest date among existing mails
                  const latestExistingDate =
                    prev.length > 0
                      ? Math.max(
                          ...prev.map((mail) => parseDate(mail.date).getTime())
                        )
                      : 0;

                  console.log(
                    "Newest date among existing mails:",
                    new Date(latestExistingDate)
                  );

                  // Filter only mails newer than existing ones
                  const reallyNewMails = newMails.filter((mail) => {
                    const mailDate = parseDate(mail.date).getTime();
                    return mailDate > latestExistingDate;
                  });

                  console.log("Really new mails:", reallyNewMails.length);

                  if (reallyNewMails.length > 0) {
                    // 1. Sort really new mails by date (newest first)
                    const sortedNewMails = reallyNewMails.sort((a, b) => {
                      const dateA = parseDate(a.date);
                      const dateB = parseDate(b.date);
                      return dateB - dateA;
                    });

                    // 2. Prepend new mails to existing mails
                    const combined = [...sortedNewMails, ...prev];

                    // 3. Remove duplicates (by subject + from + date)
                    const seen = new Set();
                    const unique = combined.filter((mail) => {
                      const key = `${mail.subject}-${mail.from}-${mail.date}`;
                      if (seen.has(key)) return false;
                      seen.add(key);
                      return true;
                    });

                    console.log("Refresh complete:", unique.length);
                    console.log("Top mail date:", unique[0]?.date);

                    // ✅ Show only really new mails in MailDetail
                    setSelectedEmail(sortedNewMails);

                    return unique;
                  } else {
                    console.log("No new mails.");
                    // Keep existing state if there are no new mails
                    return prev;
                  }
                }
              });

              // ✅ 4. Mail selection state was already updated above
              if (newMails.length > 0) {
                // setSelectedEmail already handled in the logic above
              }

              // ✅ 5. Save refresh timestamp (skip for early partial sent loads)
              if (!isPartial) {
                setLastFetchTime(new Date().toISOString());
              }
            }}
        />

        {/* ✅ Main content rendering */}
        {isComposing ? (
          <WriteMail
            onBack={() => setIsComposing(false)}
            email={email}
            appPassword={appPassword}
            selectedEmail={selectedEmail}
          />
        ) : selectedTag === "Todos" ? (
          // ✅ Todo dashboard
          <TodoDashboard 
            email={email} 
            appPassword={appPassword} 
          />
        ) : selectedTag === "AI Chatbot" ? (
          // Chatbot
          <Chatbot email={email} appPassword={appPassword} />
        ) : viewingEmail ? (
          <div className="mail-content">
            <h2>{viewingEmail.subject}</h2>
            <p>
              <strong>From:</strong> {viewingEmail.from}
            </p>
            <p>
              <strong>Received:</strong> {viewingEmail.date}
            </p>
            <hr />
            <pre className="mail-body">{viewingEmail.body}</pre>
            <br />
            <button
              className="setting-button"
              onClick={() => setViewingEmail(null)}
            >
              Back
            </button>
            <button
              className="setting-button"
              style={{ marginLeft: "10px" }}
              onClick={() => {
                const original = viewingEmail;
                const sender =
                  original.from.match(/<(.+?)>/)?.[1] || original.from;
                const replyHeader = `\n---------------------------------------------------
                \nOn ${original.date}, <${sender}> wrote:\n${original.body}`;

                setSelectedEmail({
                  to: sender,
                  subject: `RE: ${original.subject}`,
                  body: replyHeader,
                });
                // 2️⃣ Then switch to compose mode after 10ms
                setTimeout(() => {
                  setIsComposing(true);
                  setViewingEmail(null);
                }, 10);
              }}
            >
              Reply
            </button>

            <button
              className="setting-button"
              style={{
                marginLeft: "10px",
                backgroundColor: isGeneratingAI ? "#ccc" : "#4CAF50",
                cursor: isGeneratingAI ? "not-allowed" : "pointer",
              }}
              onClick={() => openAIModal(viewingEmail)}
              disabled={isGeneratingAI}
            >
              {isGeneratingAI ? "🤖 Generating AI reply..." : "🤖 AI reply"}
            </button>
          </div>
        ) : (
          // Mail list
          <MailList
            emails={filteredEmails}
            onSelectEmail={(emailItem) => {
              setViewingEmail(emailItem);
              setSelectedEmail(emailItem); // set as a single mail
            }}
            selectedIds={selectedIds} // checkboxes
            setSelectedIds={setSelectedIds} // checkboxes
            onEmailDeleted={(deletedEmail) => {
              // Remove the deleted mail from the list
              setEmails(prev => prev.filter(email => 
                !(email.subject === deletedEmail.subject && 
                  email.from === deletedEmail.from && 
                  email.date === deletedEmail.date)
              ));
              
              // Deselect if the currently viewed mail was deleted
              if (viewingEmail && 
                  viewingEmail.subject === deletedEmail.subject && 
                  viewingEmail.from === deletedEmail.from) {
                setViewingEmail(null);
                setSelectedEmail(null);
              }
            }}
          />
        )}
      </div>

      {/* ✅ Show MailDetail only when not on Todos or Chatbot */}
      {selectedTag !== "Todos" && selectedTag !== "AI Chatbot" && (
        <MailDetail 
          email={selectedEmail}
          onDeleteEmail={(emailId) => {
            // Logic to auto-select the next mail after deletion
            const currentIndex = filteredEmails.findIndex(e => e.id === emailId);
            if (currentIndex !== -1 && currentIndex < filteredEmails.length - 1) {
              setSelectedEmail(filteredEmails[currentIndex + 1]);
            } else if (currentIndex > 0) {
              setSelectedEmail(filteredEmails[currentIndex - 1]);
            } else {
              setSelectedEmail(null);
            }
          }}
          onNextEmail={() => {
            // Move to the next mail
            const currentIndex = filteredEmails.findIndex(e => e.id === selectedEmail?.id);
            if (currentIndex !== -1 && currentIndex < filteredEmails.length - 1) {
              setSelectedEmail(filteredEmails[currentIndex + 1]);
            }
          }}
          emailList={filteredEmails}
        />
      )}

        {/* ✅ AI reply intent input modal */}
        {showAIModal && (
          <div 
            style={{
              position: "fixed",
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              backgroundColor: "rgba(0, 0, 0, 0.5)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              zIndex: 1000,
            }}
            onClick={closeAIModal}
          >
            <div 
              style={{
                backgroundColor: "white",
                borderRadius: "12px",
                padding: "24px",
                maxWidth: "500px",
                width: "90%",
                boxShadow: "0 10px 25px rgba(0, 0, 0, 0.3)",
              }}
              onClick={(e) => e.stopPropagation()}
            >
              <h3 style={{ margin: "0 0 16px 0", color: "#333" }}>
                🤖 Generate AI reply
              </h3>
              
              <p style={{ margin: "0 0 16px 0", color: "#666", fontSize: "14px" }}>
                What style of reply would you like? Please describe your intent.
              </p>
              
              <div style={{ marginBottom: "16px" }}>
                <input
                  type="text"
                  placeholder="e.g. politely decline, reschedule meeting, say thanks, brief confirmation..."
                  value={userIntent}
                  onChange={(e) => setUserIntent(e.target.value)}
                  style={{
                    width: "100%",
                    padding: "12px",
                    border: "2px solid #e0e0e0",
                    borderRadius: "8px",
                    fontSize: "14px",
                    outline: "none",
                    boxSizing: "border-box",
                  }}
                  onKeyPress={(e) => {
                    if (e.key === 'Enter') {
                      handleAIModalSubmit();
                    }
                  }}
                  autoFocus
                />
              </div>
              
              <div style={{ display: "flex", gap: "12px", justifyContent: "flex-end" }}>
                <button
                  onClick={closeAIModal}
                  style={{
                    padding: "10px 20px",
                    border: "1px solid #ddd",
                    borderRadius: "6px",
                    backgroundColor: "white",
                    color: "#333",
                    cursor: "pointer",
                    fontSize: "14px",
                  }}
                >
                  Cancel
                </button>
                
                <button
                  onClick={handleAIModalSubmit}
                  disabled={isGeneratingAI}
                  style={{
                    padding: "10px 20px",
                    border: "none",
                    borderRadius: "6px",
                    backgroundColor: isGeneratingAI ? "#ccc" : "#4CAF50",
                    color: "white",
                    cursor: isGeneratingAI ? "not-allowed" : "pointer",
                    fontSize: "14px",
                  }}
                >
                  {isGeneratingAI ? "Generating..." : "🤖 Generate reply"}
                </button>
              </div>
            </div>
          </div>
        )}
        
        {/* ✅ Settings screen modal */}
        {showSettings && (
          <DetailedSettings onClose={() => {
            setShowSettings(false);
            // Only close settings, removed extra API call (avoids 404 error)
          }} />
        )}

        <AgentDrawer
          email={email}
          appPassword={appPassword}
          activeMail={Array.isArray(selectedEmail) ? null : selectedEmail}
          isOpen={showAgentDrawer}
          onClose={() => setShowAgentDrawer(false)}
          onIssueCountChange={setAgentIssueCount}
          onOpenReplyDraft={(draft) => {
            setSelectedEmail(draft);
            setIsComposing(true);
            setShowAgentDrawer(false);
          }}
        />
    </div>
  );
};

export default App;
