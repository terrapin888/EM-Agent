import React, { useState, useEffect } from "react";
import { apiUrl } from "../api/client";

const MailList = ({ emails, onSelectEmail, selectedIds, setSelectedIds, onEmailDeleted, onRefresh }) => {
  const [documentModalVisible, setDocumentModalVisible] = useState(false);
  const [selectedDocument, setSelectedDocument] = useState(null);
  
  // Settings state
  const [autoSelectFirstMail, setAutoSelectFirstMail] = useState(false);
  const [popupInListView, setPopupInListView] = useState(false);
  const [emailsPerPage, setEmailsPerPage] = useState(50);
  const [currentPage, setCurrentPage] = useState(1);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [refreshInterval, setRefreshInterval] = useState(60);
  
  // Load settings
  useEffect(() => {
    fetchListSettings();
    
    // Settings update event listener
    const handleSettingsUpdate = () => {
      console.log('[📧 MailList] settings update event received, reloading settings');
      fetchListSettings();
    };
    
    window.addEventListener('settingsUpdated', handleSettingsUpdate);
    
    return () => {
      window.removeEventListener('settingsUpdated', handleSettingsUpdate);
    };
  }, []);
  
  // Auto-select the first mail
  useEffect(() => {
    if (autoSelectFirstMail && emails.length > 0 && onSelectEmail) {
      console.log('[📧 MailList] auto-selecting first mail');
      onSelectEmail(emails[0]);
    }
  }, [emails, autoSelectFirstMail]);
  
  // Auto refresh
  useEffect(() => {
    if (autoRefresh && refreshInterval > 0 && onRefresh) {
      console.log(`[🔄 MailList] auto refresh started - every ${refreshInterval}s`);
      
      const intervalId = setInterval(() => {
        console.log('[🔄 MailList] running auto refresh');
        onRefresh();
      }, refreshInterval * 1000);
      
      return () => {
        console.log('[🔄 MailList] auto refresh stopped');
        clearInterval(intervalId);
      };
    }
  }, [autoRefresh, refreshInterval, onRefresh]);
  
  const fetchListSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) return;
      
      const response = await fetch(apiUrl(`/api/settings/GENERAL/READ?email=${encodeURIComponent(userEmail)}`), {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success && data.settings) {
        console.log('[📧 MailList] settings loaded:', data.settings);
        
        // Get emails-per-page from the new settings structure
        if (data.settings.itemsPerPage) {
          setEmailsPerPage(data.settings.itemsPerPage);
        }
      }
    } catch (error) {
      console.error('[MailList] failed to load settings:', error);
    }
  };

  const toggleCheckbox = (id) => {
    if (selectedIds.includes(id)) {
      setSelectedIds(selectedIds.filter((item) => item !== id));
    } else {
      setSelectedIds([...selectedIds, id]);
    }
  };
  
  // Handle mail click (supports popup reading)
  const handleEmailClick = (email) => {
    if (popupInListView) {
      // Open mail in a popup
      const popupWindow = window.open('', '_blank', 'width=800,height=600,scrollbars=yes,resizable=yes');
      
      if (popupWindow) {
        popupWindow.document.write(`
          <!DOCTYPE html>
          <html>
          <head>
            <title>${email.subject}</title>
            <style>
              body {
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                padding: 20px;
                margin: 0;
                background: #f5f5f5;
              }
              .email-container {
                background: white;
                border-radius: 8px;
                padding: 20px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
              }
              .email-header {
                border-bottom: 1px solid #e0e0e0;
                padding-bottom: 15px;
                margin-bottom: 20px;
              }
              .email-subject {
                font-size: 24px;
                font-weight: bold;
                margin-bottom: 10px;
                color: #333;
              }
              .email-meta {
                color: #666;
                font-size: 14px;
                margin: 5px 0;
              }
              .email-body {
                line-height: 1.6;
                color: #333;
                white-space: pre-wrap;
              }
              .attachments {
                margin-top: 20px;
                padding-top: 15px;
                border-top: 1px solid #e0e0e0;
              }
              .attachment-item {
                display: inline-block;
                padding: 5px 10px;
                margin: 5px;
                background: #f0f0f0;
                border-radius: 5px;
                font-size: 13px;
              }
            </style>
          </head>
          <body>
            <div class="email-container">
              <div class="email-header">
                <div class="email-subject">${email.subject}</div>
                <div class="email-meta"><strong>From:</strong> ${email.from}</div>
                <div class="email-meta"><strong>Date:</strong> ${email.date}</div>
                ${email.to ? `<div class="email-meta"><strong>To:</strong> ${email.to}</div>` : ''}
              </div>
              <div class="email-body">${email.body || 'No content'}</div>
              ${email.attachments && email.attachments.length > 0 ? `
                <div class="attachments">
                  <strong>Attachments:</strong>
                  ${email.attachments.map(att => 
                    `<span class="attachment-item">📎 ${att.filename || 'File'}</span>`
                  ).join('')}
                </div>
              ` : ''}
            </div>
          </body>
          </html>
        `);
        popupWindow.document.close();
      }
    } else {
      // Select mail the legacy way
      onSelectEmail(email);
    }
  };

  // ✅ Color mapping per object (same as before)
  const getObjectColor = (objectClass) => {
    const colorMap = {
      'person': '#4CAF50',
      'car': '#2196F3', 
      'dog': '#FF9800',
      'cat': '#E91E63',
      'laptop': '#9C27B0',
      'phone': '#00BCD4',
      'book': '#FF5722',
      'bottle': '#3F51B5',
      'food': '#FFC107',
      'chair': '#795548',
      'table': '#607D8B',
      'stop sign': '#e53e3e',
      'orange': '#ff9800',
      'truck': '#607d8b',
      'bus': '#4caf50'
    };
    return colorMap[objectClass.toLowerCase()] || '#757575';
  };

  // ✅ Emoji mapping per object (same as before)
  const getObjectEmoji = (objectClass) => {
    const emojiMap = {
      'person': '👤',
      'car': '🚗',
      'dog': '🐕',
      'cat': '🐱',
      'laptop': '💻',
      'phone': '📱',
      'book': '📚',
      'bottle': '🍼',
      'food': '🍕',
      'chair': '🪑',
      'table': '🪑',
      'stop sign': '🛑',
      'orange': '🍊',
      'truck': '🚛',
      'bus': '🚌'
    };
    return emojiMap[objectClass.toLowerCase()] || '📷';
  };

  // ✅ New function: icon and color per document type
  const getDocumentInfo = (attachment) => {
    const typeMap = {
      'document_pdf': { icon: '📄', color: '#d32f2f', name: 'PDF' },
      'document_word': { icon: '📝', color: '#1976d2', name: 'Word' },
      'document_presentation': { icon: '📊', color: '#f57c00', name: 'PPT' },
      'document_spreadsheet': { icon: '📈', color: '#388e3c', name: 'Excel' },
      'image': { icon: '🖼️', color: '#7b1fa2', name: 'Image' },
      'other': { icon: '📎', color: '#616161', name: 'File' }
    };
    
    return typeMap[attachment.type] || typeMap['other'];
  };

  // ✅ New function: fetch document details
  const showDocumentDetails = async (attachment, emailId) => {
    try {
      const userEmail = localStorage.getItem('email');
      
      const response = await fetch(apiUrl("/api/document-summary"), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          email_id: emailId,
          filename: attachment.filename,
          email: userEmail
        })
      });

      const data = await response.json();

      if (response.ok && data.success) {
        setSelectedDocument(data);
        setDocumentModalVisible(true);
      } else {
        alert(`Could not fetch document info: ${data.error}`);
      }
    } catch (error) {
      console.error('Document info request error:', error);
      alert('An error occurred while requesting document info.');
    }
  };

  // ✅ Document modal component
  const DocumentModal = () => {
    if (!documentModalVisible || !selectedDocument) return null;

    return (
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
          boxShadow: '0 10px 30px rgba(0, 0, 0, 0.3)'
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
            <h3 style={{ margin: 0, color: '#2d3748' }}>📄 Document details</h3>
            <button 
              onClick={() => setDocumentModalVisible(false)}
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
            <p><strong>Filename:</strong> {selectedDocument.filename}</p>
            <p><strong>File type:</strong> {selectedDocument.file_type}</p>
            <p><strong>Size:</strong> {(selectedDocument.size / 1024).toFixed(1)} KB</p>
            {selectedDocument.pages && <p><strong>Pages:</strong> {selectedDocument.pages}</p>}
            {selectedDocument.slides && <p><strong>Slides:</strong> {selectedDocument.slides}</p>}
            {selectedDocument.sheets && <p><strong>Sheets:</strong> {selectedDocument.sheets}</p>}
          </div>

          {(selectedDocument.document_summary || selectedDocument.text_summary) && (
            <div style={{
              backgroundColor: '#f8fafc',
              padding: '16px',
              borderRadius: '12px',
              borderLeft: '4px solid #667eea',
              marginBottom: '16px'
            }}>
              <h4 style={{ margin: '0 0 8px 0', color: '#2d3748' }}>🤖 AI summary</h4>
              <p style={{ margin: 0, lineHeight: 1.6 }}>
                {selectedDocument.document_summary || selectedDocument.text_summary}
              </p>
            </div>
          )}

          {selectedDocument.yolo_detections && selectedDocument.yolo_detections.length > 0 && (
            <div style={{ marginBottom: '16px' }}>
              <h4 style={{ margin: '0 0 8px 0', color: '#2d3748' }}>🎯 Detected objects</h4>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {selectedDocument.yolo_detections.map((obj, idx) => (
                  <span key={idx} style={{
                    backgroundColor: getObjectColor(obj),
                    color: 'white',
                    padding: '4px 8px',
                    borderRadius: '12px',
                    fontSize: '12px',
                    fontWeight: '500'
                  }}>
                    {getObjectEmoji(obj)} {obj}
                  </span>
                ))}
              </div>
            </div>
          )}

          {(selectedDocument.extracted_text || selectedDocument.ocr_text) && (
            <div style={{ marginBottom: '16px' }}>
              <h4 style={{ margin: '0 0 8px 0', color: '#2d3748' }}>📝 Extracted text (preview)</h4>
              <div style={{
                backgroundColor: '#f1f5f9',
                padding: '12px',
                borderRadius: '8px',
                fontFamily: 'monospace',
                fontSize: '12px',
                maxHeight: '200px',
                overflow: 'auto',
                whiteSpace: 'pre-wrap'
              }}>
                {selectedDocument.extracted_text || selectedDocument.ocr_text}
                {selectedDocument.full_text_available && (
                  <p style={{ color: '#667eea', fontStyle: 'italic', marginTop: '8px' }}>
                    ... more text available
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  };

  // Pagination calculation
  const totalPages = Math.ceil(emails.length / emailsPerPage);
  const startIndex = (currentPage - 1) * emailsPerPage;
  const endIndex = startIndex + emailsPerPage;
  const currentEmails = emails.slice(startIndex, endIndex);
  
  return (
    <>
      <div className="mail-list">
        {currentEmails.map((email, index) => (
          <div
            key={`${email.subject}-${email.from}-${email.date}-${index}`}
            className="mail-item"
          >
            <input
              type="checkbox"
              checked={selectedIds.includes(email.id)}
              onChange={() => toggleCheckbox(email.id)}
              onClick={(e) => e.stopPropagation()}
              style={{ marginRight: "10px" }}
            />
            <div
              className="mail-info"
              onClick={() => handleEmailClick(email)}
              style={{ cursor: "pointer", flex: 1 }}
            >
              <div className="mail-subject">
                {email.subject}
                {email.tag === "important" && (
                  <span className="important-icon">⭐</span>
                )}
                {email.classification && (
                  <span className="classification-label">
                    ({email.classification.replace(/\.$/, "")})
                  </span>
                )}
              </div>

              <div className="mail-from">{email.from}</div>
              <div className="mail-date">{email.date}</div>
              
              {/* ✅ Enhanced attachment display area */}
              {email.attachments && email.attachments.length > 0 && (
                <div style={{ 
                  marginTop: "8px", 
                  display: "flex", 
                  flexWrap: "wrap", 
                  gap: "6px",
                  alignItems: "center"
                }}>
                  {/* Total attachment count */}
                  <span style={{
                    fontSize: "11px",
                    backgroundColor: "#e3f2fd",
                    color: "#1976d2",
                    padding: "3px 8px",
                    borderRadius: "10px",
                    fontWeight: "600"
                  }}>
                    📎 {email.attachments.length}
                  </span>

                  {/* Handle each attachment */}
                  {email.attachments.map((attachment, attIndex) => {
                    console.log(`Attachment ${attIndex}:`, attachment); // console debugging
                    
                    const docInfo = getDocumentInfo(attachment);
                    
                    // Image file (always clickable)
                    if (attachment.type === 'image') {
                      return (
                        <React.Fragment key={`img-${attIndex}`}>
                          {/* Base image tag - always shown */}
                          <span
                            onClick={(e) => {
                              e.stopPropagation();
                              showDocumentDetails(attachment, email.id);
                            }}
                            style={{
                              fontSize: "10px",
                              backgroundColor: docInfo.color,
                              color: "white",
                              padding: "3px 8px",
                              borderRadius: "10px",
                              fontWeight: "600",
                              cursor: "pointer",
                              border: '1px solid rgba(255, 255, 255, 0.3)',
                              transition: 'all 0.2s ease'
                            }}
                            title="Click to view image details"
                            onMouseEnter={(e) => {
                              e.target.style.transform = 'scale(1.05)';
                              e.target.style.boxShadow = '0 2px 8px rgba(0, 0, 0, 0.3)';
                            }}
                            onMouseLeave={(e) => {
                              e.target.style.transform = 'scale(1)';
                              e.target.style.boxShadow = 'none';
                            }}
                          >
                            🖼️ Image
                            {attachment.ocr_success && ' 📝'}
                            {attachment.yolo_detections?.length > 0 && ' 🎯'}
                          </span>
                        </React.Fragment>
                      );
                    }
                    
                    // Document file (clickable tag)
                    else if (attachment.type.startsWith('document_')) {
                      return (
                        <span
                          key={`doc-${attIndex}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            showDocumentDetails(attachment, email.id);
                          }}
                          style={{
                            fontSize: "10px",
                            backgroundColor: docInfo.color,
                            color: "white",
                            padding: "3px 8px",
                            borderRadius: "10px",
                            fontWeight: "600",
                            cursor: "pointer",
                            border: '1px solid rgba(255, 255, 255, 0.3)',
                            transition: 'all 0.2s ease'
                          }}
                          title={`${docInfo.name} document - click to view summary`}
                          onMouseEnter={(e) => {
                            e.target.style.transform = 'scale(1.05)';
                            e.target.style.boxShadow = '0 2px 8px rgba(0, 0, 0, 0.3)';
                          }}
                          onMouseLeave={(e) => {
                            e.target.style.transform = 'scale(1)';
                            e.target.style.boxShadow = 'none';
                          }}
                        >
                          {docInfo.icon} {docInfo.name}
                          {attachment.extraction_success && ' ✨'}
                        </span>
                      );
                    }
                    
                    // Other files
                    else {
                      return (
                        <span
                          key={`other-${attIndex}`}
                          style={{
                            fontSize: "10px",
                            backgroundColor: docInfo.color,
                            color: "white",
                            padding: "2px 6px",
                            borderRadius: "8px",
                            fontWeight: "500"
                          }}
                          title={attachment.filename}
                        >
                          {docInfo.icon} {docInfo.name}
                        </span>
                      );
                    }
                    
                    return null;
                  })}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
      
      {/* Pagination controls */}
      {emails.length > 0 && (
        <div className="pagination-container">
          <button
            onClick={() => setCurrentPage(prev => Math.max(1, prev - 1))}
            disabled={currentPage === 1}
            className="pagination-btn prev-btn"
          >
            Previous
          </button>
          
          <span className="pagination-info">
            Page {currentPage} / {totalPages} ({emails.length} total)
          </span>
          
          <button
            onClick={() => setCurrentPage(prev => Math.min(totalPages, prev + 1))}
            disabled={currentPage === totalPages}
            className="pagination-btn next-btn"
          >
            Next
          </button>
          
        </div>
      )}

      {/* ✅ Document details modal */}
      <DocumentModal />
    </>
  );
};

export default MailList;