import React, { useState, useEffect } from "react";
import { computeMailUrgency, detectAmountRevision, detectMailSafetySignals } from "../utils/mailSignals";
import "./MailDetail.css";
import { apiUrl } from "../api/client";

const MailDetail = ({ email, onDeleteEmail, onNextEmail, emailList }) => {
  // External content display setting - always shown by default
  const [externalContent, setExternalContent] = useState('always'); // 'confirm', 'always'
  const [showExternalContent, setShowExternalContent] = useState(true);
  
  // Auto-show next mail setting
  const [autoShowNext, setAutoShowNext] = useState(false);

  // Load settings
  useEffect(() => {
    fetchReadSettings();
  }, []);

  const fetchReadSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) {
        console.error('[MailDetail] no user email.');
        return;
      }
      
      const response = await fetch(apiUrl(`/api/settings/GENERAL/READ?email=${encodeURIComponent(userEmail)}`), {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success && data.settings) {
        console.log('[📧 MailDetail] read settings loaded:', data.settings);
        
        // Force external content to always be shown
        setExternalContent('always');
        setShowExternalContent(true);
        
        // Apply auto-show next mail setting
        if (data.settings.autoShowNext !== undefined) {
          console.log('[📧 MailDetail] applying auto-show next mail setting:', data.settings.autoShowNext);
          setAutoShowNext(data.settings.autoShowNext);
        }
      }
    } catch (error) {
      console.error('[MailDetail] failed to load settings:', error);
    }
  };

  // Content handling - always show all content
  const processContent = (content) => {
    return content; // show all content as-is
  };

  if (!email)
    return (
      <div className="mail-detail empty">
        <div className="empty-state">
          <div className="empty-icon">📭</div>
          <h3>Select a mail</h3>
          <p>Select a mail on the left to see its content here.</p>
        </div>
      </div>
    );

  // ✅ Check whether it is an array or a single object
  const isMultiple = Array.isArray(email);
  const emails = isMultiple ? email : [email];

  if (isMultiple) {
    // ✅ Multiple mails (first load or refresh)
    return (
      <div className="mail-detail">
        <div className="detail-header">
          <div className="header-icon">📧</div>
          <div className="header-text">
            <h2> {emails.length} new mails</h2>
            <p>Check your new mails</p>
          </div>
        </div>


        <div className="emails-container">
          {emails.map((emailItem, index) => (
            <div
              key={`${emailItem.subject}-${emailItem.from}-${emailItem.date}`}
              className="email-card"
            >
              <div className="email-header">
                <div className="subject-line">
                  <h3>{emailItem.subject}</h3>
                  {emailItem.classification && (
                    <span className="classification-tag">
                      {emailItem.classification.replace(/\.$/, "")}
                    </span>
                  )}
                </div>

                <div className="email-meta">
                  <div className="meta-item">
                    <span className="meta-label">From</span>
                    <span className="meta-value">{emailItem.from}</span>
                  </div>
                  <div className="meta-item">
                    <span className="meta-label">Received</span>
                    <span className="meta-value">{emailItem.date}</span>
                  </div>
                </div>
              </div>

              <div className="ai-summary-section">
                <div className="summary-header">
                  <span className="ai-icon">🧠</span>
                  <span className="summary-title">AI summary</span>
                </div>
                <div className="summary-content" dangerouslySetInnerHTML={{__html: processContent(emailItem.summary)}} />
              </div>

              {/* ✅ Added attachment summary */}
              {emailItem.attachment_summary && (
                <div className="attachment-summary-section">
                  <div className="summary-header">
                    <span className="ai-icon">📄</span>
                    <span className="summary-title">Attachment summary</span>
                  </div>
                  <div className="summary-content attachment-summary" dangerouslySetInnerHTML={{__html: processContent(emailItem.attachment_summary)}} />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  } else {
    // ✅ Single mail (keeps existing logic)
    const singleEmail = emails[0];
    const urgency = computeMailUrgency(singleEmail.subject, singleEmail.body);
    const amountRevision = detectAmountRevision(singleEmail.body);
    const safetySignals = detectMailSafetySignals(singleEmail.subject, singleEmail.body);

    return (
      <div className="mail-detail">
        <div className="detail-header single">
          <div className="header-text">
            <h2>{singleEmail.subject}</h2>
            <div className="signal-badge-row">
              {singleEmail.classification && (
                <span className="classification-tag">
                  {singleEmail.classification.replace(/\.$/, "")}
                </span>
              )}
              {urgency === "urgent" && (
                <span className="signal-badge urgent">Urgent</span>
              )}
              {amountRevision && (
                <span className="signal-badge revision">
                  Amount changed: {amountRevision.previous} → {amountRevision.latest}
                </span>
              )}
              {safetySignals.mentionsAttachment && (
                <span className="signal-badge attachment">Attachment mentioned</span>
              )}
              {safetySignals.linkCount > 0 && (
                <span className="signal-badge links">
                  {safetySignals.linkCount} external link(s)
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="single-email-meta">
          <div className="meta-item">
            <span className="meta-label">From</span>
            <span className="meta-value">{singleEmail.from}</span>
          </div>
          <div className="meta-item">
            <span className="meta-label">Received</span>
            <span className="meta-value">{singleEmail.date}</span>
          </div>
        </div>


        <div className="ai-summary-section single">
          <div className="summary-header">
            <span className="ai-icon">🧠</span>
            <span className="summary-title">AI summary</span>
          </div>
          <div className="summary-content" dangerouslySetInnerHTML={{__html: processContent(singleEmail.summary)}} />
        </div>

        {/* ✅ Added attachment summary (single mail) */}
        {singleEmail.attachment_summary && (
          <div className="attachment-summary-section single">
            <div className="summary-header">
              <span className="ai-icon">📄</span>
              <span className="summary-title">Attachment summary</span>
            </div>
            <div className="summary-content attachment-summary" dangerouslySetInnerHTML={{__html: processContent(singleEmail.attachment_summary)}} />
          </div>
        )}
      </div>
    );
  }
};

export default MailDetail;
