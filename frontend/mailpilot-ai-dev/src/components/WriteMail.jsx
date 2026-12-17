import React, { useState, useEffect } from "react";
import "./WriteMail.css";

const WriteMail = ({ onBack, email, appPassword, selectedEmail }) => {
  const [to, setTo] = useState("");
  const [cc, setCc] = useState("");
  const [bcc, setBcc] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [isRegeneratingAI, setIsRegeneratingAI] = useState(false);
  
  // Font settings
  const [fontSettings, setFontSettings] = useState({
    fontFamily: '기본글꼴',
    fontSize: '14px'
  });
  
  // Sender info settings
  const [senderSettings, setSenderSettings] = useState({
    senderName: ''
  });

  // Editor settings
  // const [editorType, setEditorType] = useState('html'); // HTML editor disabled

  // Always-include-me setting
  const [includeMe, setIncludeMe] = useState('none'); // 'cc', 'bcc', 'none'

  // Individual send setting
  const [individualSend, setIndividualSend] = useState('disabled'); // 'enabled', 'disabled'

  // Preview-before-send setting
  const [previewMode, setPreviewMode] = useState('none'); // 'all', 'important', 'none'
  const [previewConditions, setPreviewConditions] = useState([]); // ['importantMail', 'externalRecipient']
  const [showPreview, setShowPreview] = useState(false);

  // Delayed send setting
  const [delayedSend, setDelayedSend] = useState('disabled'); // 'enabled', 'disabled'
  const [delayMinutes, setDelayMinutes] = useState(5);
  const [isDelayedSending, setIsDelayedSending] = useState(false);
  
  // Spell check setting
  const [spellCheck, setSpellCheck] = useState(false);
  
  // Auto-save feature removed

  // Signature settings
  const [signatureEnabled, setSignatureEnabled] = useState(false);
  const [userSignature, setUserSignature] = useState('');

  // Load settings
  useEffect(() => {
    // Reload settings whenever the component mounts or selectedEmail changes
    fetchWriteSettings();
    fetchSignatureSettings();

    // Register signature update event listener
    const handleSignatureUpdate = () => {
      console.log('[✍️ WriteMail] signature update event received');
      fetchSignatureSettings();
    };
    
    // Register settings update event listener (when returning from the settings window)
    const handleSettingsUpdate = () => {
      console.log('[✍️ WriteMail] settings update event received');
      fetchWriteSettings();
      fetchSignatureSettings();
    };
    
    // Reload settings on window focus (when returning from the settings window)
    const handleFocus = () => {
      console.log('[✍️ WriteMail] window focus - refreshing settings');
      fetchWriteSettings();
      fetchSignatureSettings();
    };

    window.addEventListener('signatureUpdated', handleSignatureUpdate);
    window.addEventListener('settingsUpdated', handleSettingsUpdate);
    window.addEventListener('focus', handleFocus);

    // Cleanup function
    return () => {
      window.removeEventListener('signatureUpdated', handleSignatureUpdate);
      window.removeEventListener('settingsUpdated', handleSettingsUpdate);
      window.removeEventListener('focus', handleFocus);
    };
  }, []);
  
  // Auto-save feature removed
  
  // Draft save feature removed

  useEffect(() => {
    if (selectedEmail) {
      setTo(selectedEmail.to || "");
      setSubject(selectedEmail.subject || "");
      
      // When replying, use only the original mail body (signature is added automatically by the backend)
      const emailBody = selectedEmail.body || "";
      setBody(emailBody);

      console.log("[📝 WriteMail] mail info loaded", {
        to: selectedEmail.to,
        subject: selectedEmail.subject,
        isAIGenerated: selectedEmail.isAIGenerated
      });
    }
  }, [selectedEmail]); // removed signatureEnabled, userSignature dependencies

  const fetchWriteSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) {
        console.error('[WriteMail] no user email.');
        return;
      }
      
      const response = await fetch(`http://localhost:5001/api/settings/GENERAL/WRITE?email=${encodeURIComponent(userEmail)}`, {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success && data.settings) {
        console.log('[✍️ WriteMail] settings loaded:', data.settings);
        
        // Apply font settings
        if (data.settings.fontFamily || data.settings.fontSize) {
          setFontSettings({
            fontFamily: data.settings.fontFamily || '기본글꼴',
            fontSize: data.settings.fontSize || '14px'
          });
        }
        
        // Apply sender info settings
        if (data.settings.senderName !== undefined) {
          setSenderSettings({
            senderName: data.settings.senderName || ''
          });
        }

        // Apply editor type setting
        // HTML editor disabled
        // if (data.settings.editorType) {
        //   console.log('[✍️ WriteMail] applying editor type setting:', data.settings.editorType);
        //   setEditorType(data.settings.editorType);
        // }

        // Apply always-include-me setting
        if (data.settings.includeMe) {
          console.log('[✍️ WriteMail] applying always-include-me setting:', data.settings.includeMe);
          setIncludeMe(data.settings.includeMe);
          
          // Include myself automatically
          if (data.settings.includeMe === 'cc') {
            setCc(prev => prev ? `${prev}, ${email}` : email);
          } else if (data.settings.includeMe === 'bcc') {
            setBcc(prev => prev ? `${prev}, ${email}` : email);
          }
        }

        // Apply individual send setting
        if (data.settings.individualSend) {
          console.log('[✍️ WriteMail] applying individual send setting:', data.settings.individualSend);
          setIndividualSend(data.settings.individualSend);
        }

        // Apply preview-before-send setting
        if (data.settings.previewMode) {
          console.log('[✍️ WriteMail] applying preview-before-send setting:', data.settings.previewMode);
          setPreviewMode(data.settings.previewMode);
        }
        
        if (data.settings.previewConditions) {
          console.log('[✍️ WriteMail] applying preview conditions:', data.settings.previewConditions);
          setPreviewConditions(data.settings.previewConditions);
        }

        // Apply delayed send setting
        if (data.settings.delayedSend) {
          console.log('[✍️ WriteMail] applying delayed send setting:', data.settings.delayedSend);
          setDelayedSend(data.settings.delayedSend);
        }
        
        if (data.settings.delayMinutes) {
          console.log('[✍️ WriteMail] applying delay time setting:', data.settings.delayMinutes);
          setDelayMinutes(data.settings.delayMinutes);
        }
        
        // Apply spell check setting
        if (data.settings.spellCheck !== undefined) {
          console.log('[✍️ WriteMail] applying spell check setting:', data.settings.spellCheck);
          setSpellCheck(data.settings.spellCheck);
        }
        
        // Auto-save setting removed
      }
    } catch (error) {
      console.error('[WriteMail] failed to load settings:', error);
    }
  };

  const fetchSignatureSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) {
        console.error('[WriteMail] no user email.');
        return;
      }
      
      // Load signature usage setting
      const signatureResponse = await fetch(`http://localhost:5001/api/settings/MY_EMAIL/SIGNATURE_MANAGEMENT?email=${encodeURIComponent(userEmail)}`, {
        credentials: 'include'
      });
      const signatureData = await signatureResponse.json();
      
      if (signatureData.success && signatureData.settings) {
        console.log('[✍️ WriteMail] signature settings loaded:', signatureData.settings);
        
        if (signatureData.settings.enabled !== undefined) {
          setSignatureEnabled(signatureData.settings.enabled);
        }
      }

      // Load signature content (uses the existing signature API)
      // userEmail is already declared above
      const signaturesResponse = await fetch('http://localhost:5001/api/signatures', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({ email: userEmail })
      });
      
      const signaturesData = await signaturesResponse.json();
      if (signaturesData.success && signaturesData.signatures.length > 0) {
        // Use the first signature as the default signature
        const signature = signaturesData.signatures[0];
        const signatureContent = signature.is_html && signature.html_content 
          ? signature.html_content 
          : signature.content || '';
        
        setUserSignature(signatureContent);
        console.log('[✍️ WriteMail] default signature loaded');
        
        // The backend appends the signature when sending, so the frontend does not add it
      }
      
    } catch (error) {
      console.error('[WriteMail] failed to load signature settings:', error);
    }
  };

  // Check whether preview is needed
  const shouldShowPreview = () => {
    if (previewMode === 'none') return false;
    if (previewMode === 'all') return true;
    
    if (previewMode === 'important' && previewConditions.length > 0) {
      // Check important mail condition
      if (previewConditions.includes('importantMail')) {
        const isImportantMail = subject.includes('!') || body.includes('긴급') || body.includes('urgent');
        if (isImportantMail) return true;
      }
      
      // Check external recipient condition
      if (previewConditions.includes('externalRecipient')) {
        const hasExternalRecipient = to.includes('@') && !to.includes('@gmail.com');
        if (hasExternalRecipient) return true;
      }
    }
    
    return false;
  };

  const handleSend = async () => {
    if (!to || !subject || !body) {
      alert("Please fill in all fields.");
      return;
    }

    // Preview check
    if (shouldShowPreview() && !showPreview) {
      setShowPreview(true);
      return;
    }

    // Handle delayed send
    if (delayedSend === 'enabled' && !isDelayedSending) {
      setIsDelayedSending(true);
      const sendTime = new Date(Date.now() + delayMinutes * 60 * 1000);
      
      alert(`🕐 The mail will be sent in ${delayMinutes} minutes (${sendTime.toLocaleTimeString()}).`);
      
      setTimeout(() => {
        setIsDelayedSending(false);
        handleSend(); // actually send after the delay
      }, delayMinutes * 60 * 1000);
      
      return;
    }

    setIsSending(true);

    const payload = {
      email,
      app_password: appPassword,
      to,
      cc: cc || undefined,
      bcc: bcc || undefined,
      subject,
      body,
      individualSend: individualSend === 'enabled',
    };

    try {
      console.log("[📤 Mail send started]", {
        to,
        subject: subject.substring(0, 30) + "...",
      });

      const response = await fetch("http://localhost:5001/api/send", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include", // ✅ include session cookie
        body: JSON.stringify(payload),
      });

      const data = await response.json();

      if (response.ok) {
        console.log("[✅ Mail sent]");

        if (selectedEmail?.isAIGenerated) {
          alert("🤖 The AI-generated reply was sent successfully!");
        } else {
          alert("✅ Mail sent successfully.");
        }
        onBack(); // close compose screen
      } else {
        console.error("[❗Mail send failed]", data.error);

        // Handle 401 (authentication failure)
        if (response.status === 401) {
          alert("❗ Your login session has expired. Please log in again.");

          // Reload the page after 3 seconds to go to the login screen
          setTimeout(() => {
            window.location.reload();
          }, 3000);
        } else {
          alert("❗Mail send failed: " + data.error);
        }
      }
    } catch (error) {
      console.error("[❗Mail send error]", error);
      alert("An error occurred while sending the mail.");
    } finally {
      setIsSending(false);
    }
  };

  const handleGenerateNewAI = async () => {
    if (!selectedEmail?.isAIGenerated) {
      alert("This is not an AI reply.");
      return;
    }

    setIsRegeneratingAI(true);

    try {
      console.log("[🔄 AI reply regeneration started]");

      // Extract original mail info (from the current body)
      const bodyLines = body.split("\n");
      const originalBodyStart = bodyLines.findIndex((line) =>
        line.includes("---------------------------------------------------")
      );

      if (originalBodyStart === -1) {
        alert("Could not find the original mail info.");
        setIsRegeneratingAI(false);
        return;
      }

      // Extract original mail body
      const originalBody = bodyLines.slice(originalBodyStart + 2).join("\n");
      const originalSubject = subject.replace("RE: ", ""); // remove RE:

      console.log("[🤖 AI reply regeneration requested]", { to, originalSubject });

      // Request a new AI reply
      const response = await fetch(
        "http://localhost:5001/api/generate-ai-reply",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          credentials: "include", // ✅ include session cookie
          body: JSON.stringify({
            sender: to, // the recipient was the original sender
            subject: originalSubject,
            body: originalBody,
            email: email, // ✅ add current user email
          }),
        }
      );

      const data = await response.json();

      if (response.ok && data.success) {
        console.log("[✅ AI reply regenerated]");

        // Update the body with the new AI reply
        const originalPart = bodyLines.slice(originalBodyStart).join("\n");
        setBody(data.ai_reply + "\n" + originalPart);
        alert("🤖 A new AI reply has been generated!");
      } else {
        console.error("[❗AI reply regeneration failed]", data.error);

        // Handle 401 (authentication failure)
        if (response.status === 401) {
          alert("❗ Your login session has expired. Please log in again.");

          setTimeout(() => {
            window.location.reload();
          }, 3000);
        } else {
          alert(`AI reply regeneration failed: ${data.error}`);
        }
      }
    } catch (error) {
      console.error("[❗AI reply regeneration error]", error);
      alert("An error occurred while regenerating the AI reply.");
    } finally {
      setIsRegeneratingAI(false);
    }
  };

  // ✅ Character count function
  const getCharacterCount = (text) => {
    return text.length;
  };

  // ✅ Urgency check function
  const getUrgencyLevel = () => {
    const urgentKeywords = ["긴급", "즉시", "급함", "urgent", "asap", "빨리"];
    const bodyLower = body.toLowerCase();
    const subjectLower = subject.toLowerCase();

    const hasUrgentKeyword = urgentKeywords.some(
      (keyword) => bodyLower.includes(keyword) || subjectLower.includes(keyword)
    );

    return hasUrgentKeyword ? "🚨 Urgent" : "📋 Normal";
  };

  // Confirm sending from preview
  const handlePreviewSend = () => {
    setShowPreview(false);
    // Call handleSend again, but skip the preview
    setTimeout(() => {
      handleSend();
    }, 100);
  };

  // Cancel preview
  const handlePreviewCancel = () => {
    setShowPreview(false);
  };

  return (
    <div className="mail-content">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "10px",
          marginBottom: "15px",
        }}
      >
        <h2>
          📨 New message
          {selectedEmail?.isAIGenerated && (
            <span style={{ color: "#4CAF50" }}> (🤖 AI generated)</span>
          )}
        </h2>

        {/* ✅ Show current user */}
        <div
          style={{
            fontSize: "12px",
            color: "#666",
            backgroundColor: "#f5f5f5",
            padding: "4px 8px",
            borderRadius: "12px",
          }}
        >
          👤 {senderSettings.senderName ? `${senderSettings.senderName} (${email})` : email}
        </div>
      </div>

      <input
        type="text"
        name="to"
        placeholder="To"
        value={to}
        onChange={(e) => setTo(e.target.value)}
        className="mail-input"
        disabled={isSending || isRegeneratingAI || isDelayedSending}
      />

      {/* CC field */}
      <input
        type="text"
        name="cc"
        placeholder="CC"
        value={cc}
        onChange={(e) => setCc(e.target.value)}
        className="mail-input"
        disabled={isSending || isRegeneratingAI || isDelayedSending}
        style={{ backgroundColor: includeMe === 'cc' ? '#e8f5e8' : 'inherit' }}
      />

      {/* BCC field */}
      <input
        type="text"
        name="bcc"
        placeholder="BCC"
        value={bcc}
        onChange={(e) => setBcc(e.target.value)}
        className="mail-input"
        disabled={isSending || isRegeneratingAI || isDelayedSending}
        style={{ backgroundColor: includeMe === 'bcc' ? '#e8f5e8' : 'inherit' }}
      />

      <input
        type="text"
        name="subject"
        placeholder="Subject"
        value={subject}
        onChange={(e) => setSubject(e.target.value)}
        className="mail-input"
        disabled={isSending || isRegeneratingAI || isDelayedSending}
      />

      {/* ✅ Show mail info */}
      <div
        style={{
          display: "flex",
          gap: "15px",
          fontSize: "12px",
          color: "#666",
          marginBottom: "10px",
        }}
      >
        <span>📊 Body characters: {getCharacterCount(body)}</span>
        <span>⚡ {getUrgencyLevel()}</span>
        <span>✏️ Editor: plain text</span>
        {includeMe !== 'none' && (
          <span>👤 Include me: {includeMe === 'cc' ? 'CC' : includeMe === 'bcc' ? 'BCC' : 'None'}</span>
        )}
        {individualSend === 'enabled' && (
          <span>📨 Individual send</span>
        )}
        {previewMode !== 'none' && (
          <span>🔍 Preview: {previewMode === 'all' ? 'All mail' : previewMode === 'important' ? 'Important mail' : 'None'}</span>
        )}
        {delayedSend === 'enabled' && (
          <span>🕐 Delayed send: {delayMinutes} min</span>
        )}
        {isDelayedSending && (
          <span style={{ color: '#ff9800' }}>⏳ Waiting to send...</span>
        )}
        {signatureEnabled && (
          <span>✍️ Signature included (added automatically by the backend)</span>
        )}
      </div>

      {/* Use only a plain textarea (HTML editor disabled) */}
      <textarea
          name="body"
          placeholder="Body"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className="mail-textarea"
          style={{ 
            minHeight: "300px",
            fontFamily: fontSettings.fontFamily === '기본글꼴' ? 'inherit' : fontSettings.fontFamily,
            fontSize: fontSettings.fontSize
          }}
          disabled={isSending || isRegeneratingAI || isDelayedSending}
          spellCheck={spellCheck}
        />

      <div
        style={{
          marginTop: "10px",
          display: "flex",
          gap: "10px",
          flexWrap: "wrap",
        }}
      >
        <button
          className="setting-button"
          onClick={handleSend}
          disabled={isSending || isRegeneratingAI || isDelayedSending}
          style={{
            backgroundColor: isSending || isRegeneratingAI || isDelayedSending ? "#ccc" : "#2196F3",
            cursor: isSending || isRegeneratingAI || isDelayedSending ? "not-allowed" : "pointer",
          }}
        >
          {isSending ? "Sending..." : isDelayedSending ? `🕐 Sending in ${delayMinutes} min` : delayedSend === 'enabled' ? `🕐 Sending in ${delayMinutes} min` : "📤 Send"}
        </button>

        <button
          className="setting-button back-button"
          onClick={onBack}
          disabled={isSending || isRegeneratingAI || isDelayedSending}
        >
          ⬅️ Back
        </button>

        {selectedEmail?.isAIGenerated && (
          <button
            className="setting-button"
            onClick={handleGenerateNewAI}
            style={{
              backgroundColor: isRegeneratingAI ? "#ccc" : "#FF9800",
              cursor: isRegeneratingAI ? "not-allowed" : "pointer",
            }}
            disabled={isSending || isRegeneratingAI || isDelayedSending}
          >
            {isRegeneratingAI ? "🔄 Generating..." : "🔄 Regenerate AI reply"}
          </button>
        )}
      </div>

      {selectedEmail?.isAIGenerated && (
        <div
          style={{
            marginTop: "15px",
            padding: "10px",
            backgroundColor: "#E8F5E8",
            borderRadius: "5px",
            fontSize: "14px",
            color: "#2E7D32",
          }}
        >
          💡 <strong>Tip:</strong> This reply was generated by AI. Review the content and
          edit it if needed before sending. Use the "Regenerate AI reply" button to generate
          a new reply.
        </div>
      )}

      {/* ✅ Show debug info in development mode */}
      {process.env.NODE_ENV === "development" && selectedEmail && (
        <div
          style={{
            marginTop: "15px",
            padding: "10px",
            backgroundColor: "#f0f0f0",
            borderRadius: "5px",
            fontSize: "12px",
            color: "#666",
          }}
        >
          🔧 <strong>Debug info:</strong>
          <br />
          AI generated: {selectedEmail.isAIGenerated ? "Yes" : "No"}
          <br />
          Original subject: {selectedEmail.subject || "None"}
          <br />
          Original sender: {selectedEmail.from || "None"}
        </div>
      )}

      {/* Preview-before-send modal */}
      {showPreview && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            backgroundColor: 'white',
            padding: '24px',
            borderRadius: '16px',
            maxWidth: '600px',
            maxHeight: '80vh',
            overflow: 'auto',
            boxShadow: '0 10px 30px rgba(0, 0, 0, 0.3)',
            width: '90%'
          }}>
            <div style={{ 
              display: 'flex', 
              justifyContent: 'space-between', 
              alignItems: 'center', 
              marginBottom: '16px',
              borderBottom: '1px solid #eee',
              paddingBottom: '12px'
            }}>
              <h3 style={{ margin: 0, color: '#2d3748' }}>📧 Preview before sending</h3>
              <button 
                onClick={handlePreviewCancel}
                style={{
                  background: 'none',
                  border: 'none',
                  fontSize: '24px',
                  cursor: 'pointer',
                  color: '#a0aec0'
                }}
              >
                ✕
              </button>
            </div>
            
            <div style={{ marginBottom: '16px' }}>
              <div style={{ marginBottom: '12px' }}>
                <strong>From:</strong> {senderSettings.senderName ? `${senderSettings.senderName} (${email})` : email}
              </div>
              <div style={{ marginBottom: '12px' }}>
                <strong>To:</strong> {to}
              </div>
              {cc && (
                <div style={{ marginBottom: '12px' }}>
                  <strong>CC:</strong> {cc}
                </div>
              )}
              {bcc && (
                <div style={{ marginBottom: '12px' }}>
                  <strong>BCC:</strong> {bcc}
                </div>
              )}
              <div style={{ marginBottom: '12px' }}>
                <strong>Subject:</strong> {subject}
              </div>
            </div>

            <div style={{
              backgroundColor: '#f8fafc',
              padding: '16px',
              borderRadius: '8px',
              marginBottom: '16px',
              border: '1px solid #e2e8f0'
            }}>
              <h4 style={{ margin: '0 0 8px 0', color: '#2d3748' }}>📝 Body</h4>
              <div style={{
                whiteSpace: 'pre-wrap',
                fontFamily: fontSettings.fontFamily === '기본글꼴' ? 'inherit' : fontSettings.fontFamily,
                fontSize: fontSettings.fontSize,
                maxHeight: '200px',
                overflow: 'auto'
              }}>
                {body}
              </div>
            </div>

            <div style={{
              display: 'flex',
              gap: '12px',
              fontSize: '12px',
              color: '#666',
              marginBottom: '16px',
              flexWrap: 'wrap'
            }}>
              <span>📊 Characters: {getCharacterCount(body)}</span>
              <span>⚡ {getUrgencyLevel()}</span>
              {individualSend === 'enabled' && <span>📨 Individual send</span>}
            </div>

            <div style={{
              display: 'flex',
              gap: '12px',
              justifyContent: 'flex-end'
            }}>
              <button
                onClick={handlePreviewCancel}
                style={{
                  padding: '8px 16px',
                  border: '1px solid #ddd',
                  borderRadius: '4px',
                  background: 'white',
                  cursor: 'pointer'
                }}
              >
                Cancel
              </button>
              <button
                onClick={handlePreviewSend}
                style={{
                  padding: '8px 16px',
                  border: 'none',
                  borderRadius: '4px',
                  background: '#2196F3',
                  color: 'white',
                  cursor: 'pointer'
                }}
              >
                📤 Send
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default WriteMail;
