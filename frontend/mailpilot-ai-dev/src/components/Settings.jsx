import React, { useState, useEffect } from 'react';
import './Settings.css';

const Settings = ({ onClose }) => {
  const [settings, setSettings] = useState({
    general: {
      language: 'ko',
      theme: 'light',
      autoRefresh: true,
      refreshInterval: 5
    },
    notifications: {
      notifications: true,
      soundAlerts: false,
      desktopNotifications: false
    },
    ai: {
      aiModel: 'qwen',
      useLocalModel: true,
      modelPath: '',
      maxTokens: 2048,
      temperature: 0.7
    },
    email: {
      emailsPerPage: 20,
      autoMarkRead: false,
      confirmDelete: true,
      defaultFolder: 'INBOX'
    },
    security: {
      sessionTimeout: 30,
      autoLogout: true,
      encryptLocalData: false,
      twoFactorAuth: false
    }
  });
  
  const [loading, setLoading] = useState(true);
  const [activeCategory, setActiveCategory] = useState('general');
  
  // Signature management state
  const [signatures, setSignatures] = useState([]);
  const [signatureEnabled, setSignatureEnabled] = useState(true);
  const [isEditingSignature, setIsEditingSignature] = useState(false);
  const [editingSignature, setEditingSignature] = useState(null);
  const [signatureForm, setSignatureForm] = useState({
    name: '',
    content: '',
    html_content: '',
    is_html: false
  });

  // Load settings from DB
  useEffect(() => {
    fetchSettings();
    if (activeCategory === 'signature') {
      fetchSignatures();
      fetchSignatureSettings();
    }
  }, [activeCategory]);
  
  const fetchSettings = async () => {
    try {
      const response = await fetch('http://localhost:5001/api/settings', {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success && data.settings) {
        setSettings({
          general: data.settings.general || settings.general,
          notifications: data.settings.notifications || settings.notifications,
          ai: data.settings.ai || settings.ai,
          email: data.settings.email || settings.email,
          security: data.settings.security || settings.security
        });
      }
    } catch (error) {
      console.error('[Settings] failed to load:', error);
    } finally {
      setLoading(false);
    }
  };

  // Save settings (to DB)
  const handleSave = async () => {
    try {
      // 1. If a signature is being edited, save it first
      if (isEditingSignature) {
        // Check html_content for HTML signatures, content for plain signatures
        const hasContent = signatureForm.is_html 
          ? signatureForm.html_content.trim()
          : signatureForm.content.trim();
          
        if (!hasContent) {
          alert('Please enter the signature content.');
          return;
        }

        const url = editingSignature 
          ? `http://localhost:5001/api/signatures/${editingSignature.id}`
          : 'http://localhost:5001/api/signatures';
        
        const method = editingSignature ? 'PUT' : 'POST';

        console.log('[Settings] signature save request:', {
          url,
          method,
          form: signatureForm
        });

        const signatureResponse = await fetch(url, {
          method,
          headers: {
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify(signatureForm)
        });

        const signatureData = await signatureResponse.json();
        console.log('[Settings] signature save response:', signatureData);
        
        if (!signatureData.success) {
          alert(signatureData.error || 'Failed to save signature.');
          return;
        }

        // Clean up state after saving the signature
        setIsEditingSignature(false);
        setEditingSignature(null);
        setSignatureForm({ name: 'My signature', content: '', html_content: '', is_html: false });
        
        // Refresh signature list
        await fetchSignatures();
        
        // Dispatch signature update event
        window.dispatchEvent(new CustomEvent('signatureUpdated'));
      }

      // 2. Save general settings
      const response = await fetch('http://localhost:5001/api/settings', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify(settings)
      });
      
      const data = await response.json();
      
      if (data.success) {
        alert(isEditingSignature ? 'Signature and settings saved.' : 'Settings saved.');
        onClose();
      } else {
        alert('Failed to save settings: ' + (data.error || 'Unknown error'));
      }
    } catch (error) {
      console.error('[Settings] save failed:', error);
      alert('An error occurred while saving settings.');
    }
  };

  // Settings change handler
  const handleChange = (category, key, value) => {
    setSettings(prev => ({
      ...prev,
      [category]: {
        ...prev[category],
        [key]: value
      }
    }));
  };
  
  // Reset settings
  const handleReset = async (category = null) => {
    if (!confirm(category ? `Reset ${category} settings?` : 'Reset all settings?')) {
      return;
    }
    
    try {
      const response = await fetch('http://localhost:5001/api/settings/reset', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        credentials: 'include',
        body: JSON.stringify({ category })
      });
      
      const data = await response.json();
      
      if (data.success && data.settings) {
        setSettings({
          general: data.settings.general || settings.general,
          notifications: data.settings.notifications || settings.notifications,
          ai: data.settings.ai || settings.ai,
          email: data.settings.email || settings.email,
          security: data.settings.security || settings.security
        });
        alert('Settings have been reset.');
      }
    } catch (error) {
      console.error('[Settings] reset failed:', error);
      alert('An error occurred while resetting settings.');
    }
  };

  // Signature functions
  const fetchSignatures = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) return;

      const response = await fetch('http://localhost:5001/api/signatures', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({ email: userEmail })
      });

      const data = await response.json();
      if (data.success) {
        setSignatures(data.signatures || []);
      }
    } catch (error) {
      console.error('[Settings] failed to fetch signatures:', error);
    }
  };

  const fetchSignatureSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) return;

      const response = await fetch(`http://localhost:5001/api/settings/MY_EMAIL/SIGNATURE_MANAGEMENT?email=${encodeURIComponent(userEmail)}`, {
        credentials: 'include'
      });

      const data = await response.json();
      if (data.success && data.settings) {
        setSignatureEnabled(data.settings.enabled !== false);
      }
    } catch (error) {
      console.error('[Settings] failed to fetch signature settings:', error);
    }
  };


  const handleEditSignature = (signature) => {
    setSignatureForm({
      name: 'My signature', // use a fixed name
      content: signature.content || '',
      html_content: signature.html_content || '',
      is_html: signature.is_html || false
    });
    setEditingSignature(signature);
    setIsEditingSignature(true);
  };

  const handleDeleteSignature = async (signatureId) => {
    if (!window.confirm('Delete this signature?')) {
      return;
    }

    try {
      const response = await fetch(`http://localhost:5001/api/signatures/${signatureId}`, {
        method: 'DELETE',
        credentials: 'include'
      });

      const data = await response.json();
      if (data.success) {
        alert('Signature deleted.');
        fetchSignatures();
      } else {
        alert(data.error || 'Failed to delete signature.');
      }
    } catch (error) {
      console.error('[Settings] signature delete failed:', error);
      alert('An error occurred while deleting the signature.');
    }
  };

  const handleToggleSignature = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) return;

      const response = await fetch(`http://localhost:5001/api/settings/MY_EMAIL/SIGNATURE_MANAGEMENT?email=${encodeURIComponent(userEmail)}`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify({
          enabled: !signatureEnabled
        })
      });

      const data = await response.json();
      if (data.success) {
        setSignatureEnabled(!signatureEnabled);
        // Dispatch settings update event
        window.dispatchEvent(new CustomEvent('signatureUpdated'));
      } else {
        alert(data.error || 'Failed to change signature settings.');
      }
    } catch (error) {
      console.error('[Settings] signature settings change failed:', error);
      alert('An error occurred while changing signature settings.');
    }
  };

  const cancelSignatureEdit = () => {
    setIsEditingSignature(false);
    setEditingSignature(null);
    setSignatureForm({ name: 'My signature', content: '', html_content: '', is_html: false });
  };

  return (
    <div className="settings-overlay">
      <div className="settings-container">
        <div className="settings-header">
          <h2>Settings</h2>
          <button className="close-btn" onClick={onClose}>✕</button>
        </div>

        <div className="settings-content">
          {loading ? (
            <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
              <p>Loading settings...</p>
            </div>
          ) : (
            <>
              <div className="settings-sidebar">
                <ul>
                  <li 
                    className={activeCategory === 'general' ? 'active' : ''}
                    onClick={() => setActiveCategory('general')}
                  >
                    General
                  </li>
                  <li 
                    className={activeCategory === 'notifications' ? 'active' : ''}
                    onClick={() => setActiveCategory('notifications')}
                  >
                    Notifications
                  </li>
                  <li 
                    className={activeCategory === 'ai' ? 'active' : ''}
                    onClick={() => setActiveCategory('ai')}
                  >
                    AI model
                  </li>
                  <li 
                    className={activeCategory === 'email' ? 'active' : ''}
                    onClick={() => setActiveCategory('email')}
                  >
                    Email
                  </li>
                  <li 
                    className={activeCategory === 'security' ? 'active' : ''}
                    onClick={() => setActiveCategory('security')}
                  >
                    Security
                  </li>
                  <li 
                    className={activeCategory === 'signature' ? 'active' : ''}
                    onClick={() => setActiveCategory('signature')}
                  >
                    Signatures
                  </li>
                </ul>
              </div>

          <div className="settings-main">
            {/* General settings */}
            {activeCategory === 'general' && (
              <section className="settings-section">
                <h3>General settings</h3>
                
                <div className="setting-item">
                  <label>Language</label>
                  <select 
                    value={settings.general.language}
                    onChange={(e) => handleChange('general', 'language', e.target.value)}
                  >
                    <option value="ko">Korean</option>
                    <option value="en">English</option>
                  </select>
                </div>

                <div className="setting-item">
                  <label>Theme</label>
                  <select 
                    value={settings.general.theme}
                    onChange={(e) => handleChange('general', 'theme', e.target.value)}
                  >
                    <option value="light">Light</option>
                    <option value="dark">Dark</option>
                    <option value="auto">Follow system setting</option>
                  </select>
                </div>

                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.general.autoRefresh}
                      onChange={(e) => handleChange('general', 'autoRefresh', e.target.checked)}
                    />
                    Auto refresh
                  </label>
                </div>

                {settings.general.autoRefresh && (
                  <div className="setting-item">
                    <label>Refresh interval (min)</label>
                    <input 
                      type="number"
                      min="1"
                      max="60"
                      value={settings.general.refreshInterval}
                      onChange={(e) => handleChange('general', 'refreshInterval', parseInt(e.target.value))}
                    />
                  </div>
                )}
              </section>
            )}

            {/* AI model settings */}
            {activeCategory === 'ai' && (
              <section className="settings-section">
                <h3>AI model settings</h3>
                
                <div className="setting-item">
                  <label>AI model</label>
                  <select 
                    value={settings.ai.aiModel}
                    onChange={(e) => handleChange('ai', 'aiModel', e.target.value)}
                  >
                    <option value="qwen">Qwen (default)</option>
                    <option value="mistral">Mistral-7B</option>
                    <option value="llama">Llama 3.2</option>
                    <option value="custom">Custom</option>
                  </select>
                </div>

                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.ai.useLocalModel}
                      onChange={(e) => handleChange('ai', 'useLocalModel', e.target.checked)}
                    />
                    Use local model (ONNX)
                  </label>
                </div>

                {settings.ai.useLocalModel && (
                  <div className="setting-item">
                    <label>Model path</label>
                    <input 
                      type="text"
                      placeholder="C:/Users/<user>/Downloads/model.onnx"
                      value={settings.ai.modelPath}
                      onChange={(e) => handleChange('ai', 'modelPath', e.target.value)}
                    />
                  </div>
                )}
                
                <div className="setting-item">
                  <label>Max tokens</label>
                  <input 
                    type="number"
                    min="512"
                    max="4096"
                    value={settings.ai.maxTokens}
                    onChange={(e) => handleChange('ai', 'maxTokens', parseInt(e.target.value))}
                  />
                </div>
                
                <div className="setting-item">
                  <label>Temperature (creativity)</label>
                  <input 
                    type="number"
                    min="0"
                    max="1"
                    step="0.1"
                    value={settings.ai.temperature}
                    onChange={(e) => handleChange('ai', 'temperature', parseFloat(e.target.value))}
                  />
                </div>
              </section>
            )}
            
            {/* Notification settings */}
            {activeCategory === 'notifications' && (
              <section className="settings-section">
                <h3>Notification settings</h3>
                
                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.notifications.notifications}
                      onChange={(e) => handleChange('notifications', 'notifications', e.target.checked)}
                    />
                    Enable notifications
                  </label>
                </div>
                
                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.notifications.soundAlerts}
                      onChange={(e) => handleChange('notifications', 'soundAlerts', e.target.checked)}
                    />
                    Sound notifications
                  </label>
                </div>
                
                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.notifications.desktopNotifications}
                      onChange={(e) => handleChange('notifications', 'desktopNotifications', e.target.checked)}
                    />
                    Desktop notifications
                  </label>
                </div>
              </section>
            )}

            {/* Email settings */}
            {activeCategory === 'email' && (
              <section className="settings-section">
                <h3>Email settings</h3>
                
                <div className="setting-item">
                  <label>Emails per page</label>
                  <input 
                    type="number"
                    min="10"
                    max="100"
                    value={settings.email.emailsPerPage}
                    onChange={(e) => handleChange('email', 'emailsPerPage', parseInt(e.target.value))}
                  />
                </div>

                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.email.autoMarkRead}
                      onChange={(e) => handleChange('email', 'autoMarkRead', e.target.checked)}
                    />
                    Mark as read when opened
                  </label>
                </div>

                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.email.confirmDelete}
                      onChange={(e) => handleChange('email', 'confirmDelete', e.target.checked)}
                    />
                    Show confirmation when deleting
                  </label>
                </div>
              </section>
            )}
            
            {/* Security settings */}
            {activeCategory === 'security' && (
              <section className="settings-section">
                <h3>Security settings</h3>
                
                <div className="setting-item">
                  <label>Session timeout (min)</label>
                  <input 
                    type="number"
                    min="5"
                    max="120"
                    value={settings.security.sessionTimeout}
                    onChange={(e) => handleChange('security', 'sessionTimeout', parseInt(e.target.value))}
                  />
                </div>
                
                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.security.autoLogout}
                      onChange={(e) => handleChange('security', 'autoLogout', e.target.checked)}
                    />
                    Auto logout
                  </label>
                </div>
                
                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.security.encryptLocalData}
                      onChange={(e) => handleChange('security', 'encryptLocalData', e.target.checked)}
                    />
                    Encrypt local data
                  </label>
                </div>
                
                <div className="setting-item">
                  <label>
                    <input 
                      type="checkbox"
                      checked={settings.security.twoFactorAuth}
                      onChange={(e) => handleChange('security', 'twoFactorAuth', e.target.checked)}
                    />
                    Two-factor authentication
                  </label>
                </div>
              </section>
            )}

            {/* Signature management */}
            {activeCategory === 'signature' && (
              <section className="settings-section">
                <h3>📝 Signatures</h3>

                {/* Signature usage setting */}
                <div className="setting-item">
                  <label>
                    <input
                      type="checkbox"
                      checked={signatureEnabled}
                      onChange={handleToggleSignature}
                    />
                    Use signature
                  </label>
                  <p className="setting-description">
                    {signatureEnabled 
                      ? 'Your signature is added automatically when composing a new mail.'
                      : 'Signature feature is disabled.'}
                  </p>
                </div>

                {/* Signature settings */}
                <div className="signature-section">
                  <h4>My signature</h4>
                  
                  {signatures.length === 0 ? (
                    <div className="empty-state">
                      <p>No signature set.</p>
                      <button 
                        onClick={() => {
                          setSignatureForm({ name: 'My signature', content: '', html_content: '', is_html: false });
                          setIsEditingSignature(true);
                        }} 
                        className="btn-add"
                        disabled={isEditingSignature}
                      >
                        Set up signature
                      </button>
                    </div>
                  ) : (
                    <div className="signature-display">
                      {signatures.map((signature) => (
                        <div key={signature.id} className="current-signature">
                          <div className="signature-info">
                            <div className="signature-preview">
                              {signature.is_html ? (
                                <div dangerouslySetInnerHTML={{ __html: signature.html_content }} />
                              ) : (
                                <pre>{signature.content}</pre>
                              )}
                            </div>
                            <div className="signature-meta">
                              <span className="signature-type">
                                {signature.is_html ? '🌐 HTML signature' : '📝 Text signature'}
                              </span>
                              {signature.updated_at && (
                                <span className="signature-date">
                                  Edited: {new Date(signature.updated_at).toLocaleDateString()}
                                </span>
                              )}
                            </div>
                          </div>
                          <button 
                            onClick={() => handleEditSignature(signature)}
                            className="btn-edit-signature"
                            disabled={isEditingSignature}
                          >
                            ✏️ Edit signature
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Signature edit form */}
                {isEditingSignature && (
                  <div className="signature-form">
                    <h4>{editingSignature ? 'Edit signature' : 'Set up signature'}</h4>

                    <div className="form-group">
                      <label>
                        <input
                          type="checkbox"
                          checked={signatureForm.is_html}
                          onChange={(e) => setSignatureForm(prev => ({ ...prev, is_html: e.target.checked }))}
                        />
                        Use HTML signature
                      </label>
                    </div>

                    {signatureForm.is_html ? (
                      <div className="form-group">
                        <label>HTML content</label>
                        <textarea
                          value={signatureForm.html_content}
                          onChange={(e) => setSignatureForm(prev => ({ ...prev, html_content: e.target.value }))}
                          placeholder="<div>John Doe<br/>MailPilot AI Team<br/><a href='mailto:john@example.com'>john@example.com</a></div>"
                          className="form-textarea html-textarea"
                          rows={8}
                        />
                        {signatureForm.html_content && (
                          <div className="html-preview">
                            <h5>Preview:</h5>
                            <div className="preview-content" dangerouslySetInnerHTML={{ __html: signatureForm.html_content }} />
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="form-group">
                        <label>Signature content</label>
                        <textarea
                          value={signatureForm.content}
                          onChange={(e) => setSignatureForm(prev => ({ ...prev, content: e.target.value }))}
                          placeholder={`John Doe\nMailPilot AI Team\njohn@example.com\n010-1234-5678`}
                          className="form-textarea"
                          rows={6}
                        />
                      </div>
                    )}

                    <div className="form-actions">
                      <button onClick={cancelSignatureEdit} className="btn-cancel">
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </section>
            )}
          </div>
            </>
          )}
        </div>

        <div className="settings-footer">
          <button className="btn-reset" onClick={() => handleReset(activeCategory)}>
            Reset current tab
          </button>
          <div>
            <button className="btn-cancel" onClick={onClose}>Cancel</button>
            <button className="btn-save" onClick={handleSave}>Save</button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Settings;