import React, { useState, useEffect } from 'react';
import './Settings.css';

const DetailedSettings = ({ onClose }) => {
  const [structure, setStructure] = useState({});
  const [settings, setSettings] = useState({});
  const [pendingChanges, setPendingChanges] = useState({}); // unsaved changes
  const [loading, setLoading] = useState(true);
  const [activeCategory, setActiveCategory] = useState('GENERAL');
  const [activeSubcategory, setActiveSubcategory] = useState('READ');
  const [saving, setSaving] = useState(false);
  const [runtimeInfo, setRuntimeInfo] = useState(null);
  const [runtimeLoading, setRuntimeLoading] = useState(false);
  const [runtimeSaving, setRuntimeSaving] = useState(false);
  const [runtimeStatus, setRuntimeStatus] = useState('');
  const [providerModels, setProviderModels] = useState([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [runtimeTesting, setRuntimeTesting] = useState(false);
  const [runtimeTestResult, setRuntimeTestResult] = useState(null);
  const [runtimeForm, setRuntimeForm] = useState({
    provider: 'auto',
    model: '',
    base_url: '',
    non_thinking: true
  });

  // Load settings structure and data
  useEffect(() => {
    fetchSettingsStructure();
    fetchAllSettings();
  }, []);

  useEffect(() => {
    if (activeSubcategory === 'AI_RUNTIME' && !runtimeInfo && !runtimeLoading) {
      fetchRuntimeInfo();
    }
  }, [activeSubcategory]);

  const fetchRuntimeInfo = async () => {
    setRuntimeLoading(true);
    setRuntimeStatus('');
    try {
      const response = await fetch('http://localhost:5001/api/runtime-info', {
        credentials: 'include'
      });
      const data = await response.json();
      setRuntimeInfo(data);
      if (data?.llm_config) {
        setRuntimeForm({
          provider: data.llm_config.provider || 'auto',
          model: data.llm_config.model || '',
          base_url: data.llm_config.base_url || '',
          non_thinking: data.llm_config.non_thinking !== false
        });
      }
    } catch (error) {
      setRuntimeStatus(`Failed to load runtime info: ${error.message}`);
    } finally {
      setRuntimeLoading(false);
    }
  };

  const fetchProviderModels = async (provider, baseUrl = '') => {
    setModelsLoading(true);
    try {
      const params = new URLSearchParams({ provider: provider || 'auto' });
      if (baseUrl && baseUrl.trim()) {
        params.set('base_url', baseUrl.trim());
      }
      const response = await fetch(`http://localhost:5001/api/runtime-models?${params.toString()}`, {
        credentials: 'include'
      });
      const data = await response.json();
      if (response.ok && Array.isArray(data?.models)) {
        setProviderModels(data.models);
      } else {
        setProviderModels([]);
      }
    } catch (_error) {
      setProviderModels([]);
    } finally {
      setModelsLoading(false);
    }
  };

  const handleTestRuntime = async () => {
    setRuntimeTesting(true);
    setRuntimeTestResult(null);
    try {
      const response = await fetch('http://localhost:5001/api/runtime-test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(runtimeForm)
      });
      const data = await response.json();
      setRuntimeTestResult(data);
    } catch (error) {
      setRuntimeTestResult({ success: false, error: error.message });
    } finally {
      setRuntimeTesting(false);
    }
  };

  const handleApplyRuntime = async () => {
    setRuntimeSaving(true);
    setRuntimeStatus('');
    try {
      const response = await fetch('http://localhost:5001/api/runtime-config', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify(runtimeForm)
      });
      const data = await response.json();
      if (!response.ok || !data.success) {
        throw new Error(data.error || 'Failed to update AI runtime');
      }
      if (data.runtime) {
        setRuntimeInfo(data.runtime);
      }
      setRuntimeStatus('AI runtime configuration applied.');
    } catch (error) {
      setRuntimeStatus(`Error: ${error.message}`);
    } finally {
      setRuntimeSaving(false);
    }
  };

  const fetchSettingsStructure = async () => {
    try {
      console.log('[🎯 Frontend] settings structure request started');
      const response = await fetch('http://localhost:5001/api/settings/structure', {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success) {
        console.log('[🎯 Frontend] settings structure loaded:', Object.keys(data.structure));
        setStructure(data.structure);
      } else {
        console.error('[🎯 Frontend] settings structure load failed:', data.error);
      }
    } catch (error) {
      console.error('[🎯 Frontend] failed to load settings structure:', error);
    }
  };

  const fetchAllSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) {
        console.error('[DetailedSettings] no user email.');
        setLoading(false);
        return;
      }
      
      const response = await fetch(`http://localhost:5001/api/settings?email=${encodeURIComponent(userEmail)}`, {
        credentials: 'include'
      });
      const data = await response.json();
      
      if (data.success) {
        setSettings(data.settings);
      }
    } catch (error) {
      console.error('[Settings] failed to load data:', error);
    } finally {
      setLoading(false);
    }
  };

  // Check whether there are changes
  const hasChanges = () => {
    return Object.entries(pendingChanges).some(([pendingKey, pendingValue]) => {
      const [category, subcategory, fieldName] = pendingKey.split('.');
      const savedValue = settings[category]?.[subcategory]?.[fieldName];
      return pendingValue !== savedValue;
    });
  };

  // Count actual changes
  const getChangeCount = () => {
    return Object.entries(pendingChanges).filter(([pendingKey, pendingValue]) => {
      const [category, subcategory, fieldName] = pendingKey.split('.');
      const savedValue = settings[category]?.[subcategory]?.[fieldName];
      return pendingValue !== savedValue;
    }).length;
  };

  // Get current value (saved value + changes)
  const getCurrentValue = (category, subcategory, fieldName, fieldInfo) => {
    const pendingKey = `${category}.${subcategory}.${fieldName}`;
    if (pendingChanges[pendingKey] !== undefined) {
      return pendingChanges[pendingKey];
    }
    const savedValue = settings[category]?.[subcategory]?.[fieldName];
    // Use default if no value
    if (savedValue === undefined || savedValue === null) {
      return fieldInfo?.default;
    }
    return savedValue;
  };

  // Field change (update local state only)
  const handleFieldChange = (category, subcategory, fieldName, value) => {
    console.log(`[🎯 Frontend] settings change (local): ${category}/${subcategory}/${fieldName} = ${value}`);
    const pendingKey = `${category}.${subcategory}.${fieldName}`;
    
    setPendingChanges(prev => ({
      ...prev,
      [pendingKey]: value
    }));
  };

  // Save all changes
  const handleSaveAll = async () => {
    if (!hasChanges()) return;
    
    console.log('[🎯 Frontend] saving all changes');
    setSaving(true);
    
    try {
      const userEmail = localStorage.getItem('email');
      
      // Filter only actual changes
      const actualChanges = Object.entries(pendingChanges).filter(([pendingKey, pendingValue]) => {
        const [category, subcategory, fieldName] = pendingKey.split('.');
        const savedValue = settings[category]?.[subcategory]?.[fieldName];
        return pendingValue !== savedValue;
      });
      
      for (const [pendingKey, value] of actualChanges) {
        const [category, subcategory, fieldName] = pendingKey.split('.');
        const url = `http://localhost:5001/api/settings/${category}/${subcategory}/${fieldName}`;
        
        console.log(`[🎯 Frontend] API request: PUT ${url} = ${value}`);
        
        const response = await fetch(url, {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json'
          },
          credentials: 'include',
          body: JSON.stringify({ 
            value,
            email: userEmail 
          })
        });
        
        const data = await response.json();
        
        if (!data.success) {
          throw new Error(`Failed to save ${category}/${subcategory}/${fieldName}: ${data.error}`);
        }
      }
      
      // On success, apply to actual settings and reset changes
      const newSettings = { ...settings };
      for (const [pendingKey, value] of actualChanges) {
        const [category, subcategory, fieldName] = pendingKey.split('.');
        if (!newSettings[category]) newSettings[category] = {};
        if (!newSettings[category][subcategory]) newSettings[category][subcategory] = {};
        newSettings[category][subcategory][fieldName] = value;
      }
      
      setSettings(newSettings);
      setPendingChanges({});
      
      console.log('[✅ Frontend] all settings saved');
      
      // Dispatch settings update event (notifies other components such as WriteMail)
      window.dispatchEvent(new Event('settingsUpdated'));
      
      alert('✅ Settings saved.');
      
    } catch (error) {
      console.error('[❌ Frontend] failed to save settings:', error);
      alert('❌ Failed to save settings: ' + error.message);
    } finally {
      setSaving(false);
    }
  };

  // Cancel changes
  const handleCancelChanges = () => {
    console.log('[🎯 Frontend] changes cancelled');
    setPendingChanges({});
  };

  // Render field
  const renderField = (category, subcategory, fieldName, fieldInfo) => {
    const fieldId = `${category}-${subcategory}-${fieldName}`;
    const currentValue = getCurrentValue(category, subcategory, fieldName, fieldInfo);
    const pendingKey = `${category}.${subcategory}.${fieldName}`;
    
    // Check change state: mark as changed only if in pendingChanges and different from the saved value
    const savedValue = settings[category]?.[subcategory]?.[fieldName];
    const pendingValue = pendingChanges[pendingKey];
    const hasChange = pendingValue !== undefined && pendingValue !== savedValue;
    
    const handleChange = (newValue) => {
      handleFieldChange(category, subcategory, fieldName, newValue);
    };

    switch (fieldInfo.type) {
      case 'checkbox':
        return (
          <div key={fieldName} className={`setting-item ${hasChange ? 'changed' : ''}`}>
            <label htmlFor={fieldId}>
              <input
                id={fieldId}
                type="checkbox"
                checked={currentValue || false}
                onChange={(e) => handleChange(e.target.checked)}
                disabled={saving}
              />
              {fieldInfo.label}
              {hasChange && <span className="change-indicator">●</span>}
            </label>
          </div>
        );

      case 'radio':
        return (
          <div key={fieldName} className={`setting-item ${hasChange ? 'changed' : ''}`}>
            <label className="setting-label">
              {fieldInfo.label}
              {hasChange && <span className="change-indicator">●</span>}
            </label>
            <div className="radio-group">
              {fieldInfo.options?.map(option => (
                <label key={option.value} className="radio-option">
                  <input
                    type="radio"
                    name={fieldId}
                    value={option.value}
                    checked={currentValue === option.value}
                    onChange={(e) => handleChange(e.target.value)}
                    disabled={saving}
                  />
                  {option.label}
                </label>
              ))}
            </div>
          </div>
        );

      case 'select':
        return (
          <div key={fieldName} className={`setting-item ${hasChange ? 'changed' : ''}`}>
            <label htmlFor={fieldId}>
              {fieldInfo.label}
              {hasChange && <span className="change-indicator">●</span>}
            </label>
            <select
              id={fieldId}
              value={currentValue || fieldInfo.default || ''}
              onChange={(e) => handleChange(e.target.value)}
              disabled={saving}
            >
              {fieldInfo.options?.map(option => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </div>
        );

      case 'number':
        return (
          <div key={fieldName} className={`setting-item ${hasChange ? 'changed' : ''}`}>
            <label htmlFor={fieldId}>
              {fieldInfo.label}
              {hasChange && <span className="change-indicator">●</span>}
            </label>
            <input
              id={fieldId}
              type="number"
              min={fieldInfo.min}
              max={fieldInfo.max}
              step={fieldInfo.step || 1}
              value={currentValue !== undefined && currentValue !== null ? currentValue : (fieldInfo.default || '')}
              onChange={(e) => {
                const value = e.target.value;
                // Treat empty string as undefined, otherwise convert to number
                handleChange(value === '' ? undefined : parseInt(value));
              }}
              disabled={saving}
            />
          </div>
        );

      case 'text':
        return (
          <div key={fieldName} className={`setting-item ${hasChange ? 'changed' : ''}`}>
            <label htmlFor={fieldId}>
              {fieldInfo.label}
              {hasChange && <span className="change-indicator">●</span>}
            </label>
            <input
              id={fieldId}
              type="text"
              placeholder={fieldInfo.placeholder}
              value={currentValue || ''}
              onChange={(e) => handleChange(e.target.value)}
              disabled={saving}
            />
          </div>
        );

      case 'checkbox_group':
        return (
          <div key={fieldName} className="setting-item">
            <label className="setting-label">{fieldInfo.label}</label>
            <div className="checkbox-group">
              {fieldInfo.options?.map(option => (
                <label key={option.value} className="checkbox-option">
                  <input
                    type="checkbox"
                    checked={(currentValue || []).includes(option.value)}
                    onChange={(e) => {
                      const newValue = currentValue || [];
                      if (e.target.checked) {
                        handleChange([...newValue, option.value]);
                      } else {
                        handleChange(newValue.filter(v => v !== option.value));
                      }
                    }}
                    disabled={saving}
                  />
                  {option.label}
                </label>
              ))}
            </div>
          </div>
        );

      case 'signature_list':
        // Use getCurrentValue to get the value including changes
        const currentSignatures = getCurrentValue(activeCategory, activeSubcategory, 'signatures', fieldInfo) || [];
        const currentSignature = currentSignatures[0] || {};
        const signatureEnabled = getCurrentValue(activeCategory, activeSubcategory, 'enabled', { default: true });
        
        return (
          <div key={fieldName} className="setting-item">
            <label className="setting-label">{fieldInfo.label}</label>
            
            {/* Signature enabled */}
            <div className="signature-toggle" style={{ marginBottom: '15px' }}>
              <label>
                <input
                  type="checkbox"
                  checked={signatureEnabled !== false}
                  onChange={(e) => {
                    handleFieldChange(activeCategory, activeSubcategory, 'enabled', e.target.checked);
                  }}
                />
                Use signature
              </label>
            </div>

            {/* Signature content input */}
            <div className="signature-content">
              <label>Signature content:</label>
              <textarea
                value={currentSignature.content || ''}
                onChange={(e) => {
                  const updatedSignature = {
                    id: 1,
                    name: 'My signature',
                    content: e.target.value,
                    html_content: '',
                    is_html: false,
                    created_at: new Date().toISOString(),
                    updated_at: new Date().toISOString()
                  };
                  handleFieldChange(activeCategory, activeSubcategory, 'signatures', [updatedSignature]);
                }}
                placeholder="John Doe&#10;MailPilot AI Team&#10;john@example.com&#10;010-1234-5678"
                rows={6}
                style={{
                  width: '100%',
                  padding: '10px',
                  border: '1px solid #ddd',
                  borderRadius: '4px',
                  fontFamily: 'inherit',
                  fontSize: '14px',
                  resize: 'vertical'
                }}
              />
            </div>
          </div>
        );


      default:
        return null;
    }
  };

  // Render theme section
  const renderThemeSection = () => {
    const currentTheme = getCurrentValue('GENERAL', 'THEME', 'appearance', { default: 'light' });
    const hasChange = pendingChanges['GENERAL.THEME.appearance'] !== undefined && 
                     pendingChanges['GENERAL.THEME.appearance'] !== settings?.GENERAL?.THEME?.appearance;

    return (
      <div className="settings-sections">
        <div className="settings-section">
          <h4>🌙 Theme settings</h4>
          <div className="section-fields">
            <div className={`setting-item ${hasChange ? 'changed' : ''}`}>
              <label className="setting-label">
                Theme mode
                {hasChange && <span className="change-indicator">●</span>}
              </label>
              <div className="radio-group">
                <label className="radio-option">
                  <input
                    type="radio"
                    name="theme-mode"
                    value="light"
                    checked={currentTheme === 'light'}
                    onChange={(e) => handleFieldChange('GENERAL', 'THEME', 'appearance', 'light')}
                    disabled={saving}
                  />
                  ☀️ Light mode
                </label>
                <label className="radio-option">
                  <input
                    type="radio"
                    name="theme-mode"
                    value="dark"
                    checked={currentTheme === 'dark'}
                    onChange={(e) => handleFieldChange('GENERAL', 'THEME', 'appearance', 'dark')}
                    disabled={saving}
                  />
                  🌙 Dark mode
                </label>
                <label className="radio-option">
                  <input
                    type="radio"
                    name="theme-mode"
                    value="auto"
                    checked={currentTheme === 'auto'}
                    onChange={(e) => handleFieldChange('GENERAL', 'THEME', 'appearance', 'auto')}
                    disabled={saving}
                  />
                  🔄 Follow system setting
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  };

  const renderAiRuntimeSection = () => {
    const onnxProviders = runtimeInfo?.onnx_runtime?.selected_priority || ['CPUExecutionProvider'];
    const localServers = runtimeInfo?.local_servers || {};
    const serverScopedModels =
      runtimeForm.provider === 'auto'
        ? Object.values(localServers).flatMap(srv => (Array.isArray(srv?.models) ? srv.models : []))
        : (Array.isArray(localServers[runtimeForm.provider]?.models) ? localServers[runtimeForm.provider].models : []);
    const discoveredModels = Array.from(new Set([...providerModels, ...serverScopedModels]));

    return (
      <div className="settings-sections">
        <div className="settings-section">
          <div className="list-header">
            <h4>Detected Processors & Runtimes</h4>
            <button
              type="button"
              className="btn-add"
              onClick={fetchRuntimeInfo}
              disabled={runtimeLoading}
            >
              {runtimeLoading ? 'Scanning...' : 'Refresh'}
            </button>
          </div>
          <div className="section-fields">
            <div className="setting-item">
              <label className="setting-label">ONNX Execution Providers</label>
              <p className="setting-description">{onnxProviders.join(' → ')}</p>
            </div>
            <div className="setting-item">
              <label className="setting-label">Qualcomm Genie NPU</label>
              <p className="setting-description">
                {runtimeInfo?.genie_npu?.available ? 'Available' : 'Not detected'}
              </p>
            </div>
            <div className="setting-item">
              <label className="setting-label">Local LLM Servers</label>
              <div className="section-fields">
                {Object.entries(localServers).map(([name, info]) => (
                  <div key={name} className="setting-description">
                    <strong>{name}</strong>: {info?.available ? `Available (${(info.models || []).length} models)` : 'Offline'}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="settings-section">
          <h4>Active LLM Configuration</h4>
          <div className="section-fields">
            <div className="setting-item">
              <label htmlFor="ai-runtime-provider" className="setting-label">Provider</label>
              <select
                id="ai-runtime-provider"
                value={runtimeForm.provider}
                onChange={(e) => {
                  const nextProvider = e.target.value;
                  setRuntimeForm(prev => ({ ...prev, provider: nextProvider }));
                  setRuntimeTestResult(null);
                  fetchProviderModels(nextProvider, runtimeForm.base_url);
                }}
                disabled={runtimeSaving}
              >
                <option value="auto">Auto (Genie NPU → Local Runtimes)</option>
                <option value="genie">Qualcomm Genie NPU</option>
                <option value="foundry_local">Microsoft Foundry Local (QNN / OpenVINO / XDNA)</option>
                <option value="lemonade">Lemonade Server (AMD Ryzen AI NPU + iGPU)</option>
                <option value="openvino">OpenVINO Model Server (Intel NPU / iGPU / CPU)</option>
                <option value="ollama">Ollama (GPU / CPU)</option>
                <option value="lmstudio">LM Studio</option>
                <option value="llamacpp">llama.cpp Server (Vulkan / CUDA / Metal / CPU)</option>
                <option value="openai_compat">Custom OpenAI-Compatible Endpoint</option>
                <option value="huggingface">HuggingFace Local Fallback</option>
              </select>
            </div>

            <div className="setting-item">
              <div className="list-header">
                <label htmlFor="ai-runtime-model-select" className="setting-label">Detected Models</label>
                <button
                  type="button"
                  className="btn-add"
                  onClick={() => fetchProviderModels(runtimeForm.provider, runtimeForm.base_url)}
                  disabled={modelsLoading || runtimeSaving}
                >
                  {modelsLoading ? 'Checking...' : 'Fetch Models'}
                </button>
              </div>
              <select
                id="ai-runtime-model-select"
                value={discoveredModels.includes(runtimeForm.model) ? runtimeForm.model : ''}
                onChange={(e) => {
                  if (e.target.value) {
                    setRuntimeForm(prev => ({ ...prev, model: e.target.value }));
                  }
                }}
                disabled={runtimeSaving || discoveredModels.length === 0}
              >
                <option value="">
                  {discoveredModels.length > 0
                    ? `Select a detected model (${discoveredModels.length})`
                    : 'No models detected for this provider'}
                </option>
                {discoveredModels.map(m => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>

            <div className="setting-item">
              <label htmlFor="ai-runtime-model" className="setting-label">Model</label>
              <input
                id="ai-runtime-model"
                type="text"
                list="ai-runtime-models"
                value={runtimeForm.model}
                placeholder="e.g. phi4-mini, qwen2.5:7b, qwen3:1.7b"
                onChange={(e) => setRuntimeForm(prev => ({ ...prev, model: e.target.value }))}
                disabled={runtimeSaving}
              />
              <datalist id="ai-runtime-models">
                {discoveredModels.map(m => (
                  <option key={m} value={m} />
                ))}
              </datalist>
            </div>

            <div className="setting-item">
              <label htmlFor="ai-runtime-base-url" className="setting-label">Custom Base URL (optional)</label>
              <input
                id="ai-runtime-base-url"
                type="text"
                value={runtimeForm.base_url}
                placeholder="http://127.0.0.1:11434/v1"
                onChange={(e) => setRuntimeForm(prev => ({ ...prev, base_url: e.target.value }))}
                disabled={runtimeSaving}
              />
            </div>

            <div className="setting-item">
              <label htmlFor="ai-runtime-non-thinking">
                <input
                  id="ai-runtime-non-thinking"
                  type="checkbox"
                  checked={runtimeForm.non_thinking}
                  onChange={(e) => setRuntimeForm(prev => ({ ...prev, non_thinking: e.target.checked }))}
                  disabled={runtimeSaving}
                />
                Disable thinking mode (faster responses on Qwen3)
              </label>
            </div>

            <div className="setting-item">
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn-add"
                  onClick={handleApplyRuntime}
                  disabled={runtimeSaving || runtimeTesting}
                >
                  {runtimeSaving ? 'Applying...' : 'Apply Runtime'}
                </button>
                <button
                  type="button"
                  className="btn-add"
                  onClick={handleTestRuntime}
                  disabled={runtimeTesting || runtimeSaving}
                >
                  {runtimeTesting ? 'Testing...' : 'Test Connection'}
                </button>
              </div>
              {runtimeStatus && <p className="setting-description">{runtimeStatus}</p>}
              {runtimeTestResult && (
                <p className="setting-description" role="status">
                  {runtimeTestResult.success
                    ? `Connected: ${runtimeTestResult.provider} / ${runtimeTestResult.model} (${runtimeTestResult.latency_ms} ms) — ${runtimeTestResult.reply || 'OK'}`
                    : `Connection failed: ${runtimeTestResult.error || 'Unavailable'}`}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    );
  };

  // Render section
  const renderSection = (category, subcategory) => {
    // Special handling for the theme section
    if (category === 'GENERAL' && subcategory === 'THEME') {
      return renderThemeSection();
    }
    if (category === 'GENERAL' && subcategory === 'AI_RUNTIME') {
      return renderAiRuntimeSection();
    }

    const subcategoryData = structure[category]?.[subcategory];
    const settingsData = settings[category]?.[subcategory] || {};

    if (!subcategoryData || !subcategoryData.sections) {
      return <div>Loading settings...</div>;
    }

    return (
      <div className="settings-sections">
        {Object.entries(subcategoryData.sections).map(([sectionKey, sectionData]) => (
          <div key={sectionKey} className="settings-section">
            <h4>{sectionData.name}</h4>
            <div className="section-fields">
              {Object.entries(sectionData.fields).map(([fieldName, fieldInfo]) => {
                // Check showIf condition
                if (fieldInfo.showIf) {
                  const [conditionField, conditionValue] = Object.entries(fieldInfo.showIf)[0];
                  if (settingsData[conditionField] !== conditionValue) {
                    return null;
                  }
                }
                
                return renderField(
                  category,
                  subcategory,
                  fieldName,
                  fieldInfo
                );
              })}
            </div>
          </div>
        ))}
      </div>
    );
  };

  if (loading) {
    return (
      <div className="settings-overlay">
        <div className="settings-container">
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
            <p>Loading settings...</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="settings-overlay">
      <div className="settings-container detailed-settings">
        <div className="settings-header">
          <h2>Settings</h2>
          <button className="close-btn" onClick={onClose}>✕</button>
        </div>

        <div className="settings-content">
          <div className="settings-sidebar">
            <ul>
              {/* General settings */}
              <li className={activeCategory === 'GENERAL' ? 'active' : ''}>
                <div 
                  className="category-title"
                  onClick={() => setActiveCategory('GENERAL')}
                >
                  General
                </div>
                {activeCategory === 'GENERAL' && (
                  <ul className="subcategory-list">
                    <li 
                      className={activeSubcategory === 'READ' ? 'active' : ''}
                      onClick={() => setActiveSubcategory('READ')}
                    >
                      Read
                    </li>
                    <li 
                      className={activeSubcategory === 'WRITE' ? 'active' : ''}
                      onClick={() => setActiveSubcategory('WRITE')}
                    >
                      Write
                    </li>
                    <li 
                      className={activeSubcategory === 'THEME' ? 'active' : ''}
                      onClick={() => setActiveSubcategory('THEME')}
                    >
                      Theme
                    </li>
                    <li 
                      className={activeSubcategory === 'AI_RUNTIME' ? 'active' : ''}
                      onClick={() => setActiveSubcategory('AI_RUNTIME')}
                    >
                      AI Runtime
                    </li>
                  </ul>
                )}
              </li>

              {/* My mail settings */}
              <li className={activeCategory === 'MY_EMAIL' ? 'active' : ''}>
                <div 
                  className="category-title"
                  onClick={() => setActiveCategory('MY_EMAIL')}
                >
                  My mail
                </div>
                {activeCategory === 'MY_EMAIL' && (
                  <ul className="subcategory-list">
                    <li 
                      className={activeSubcategory === 'SIGNATURE_MANAGEMENT' ? 'active' : ''}
                      onClick={() => setActiveSubcategory('SIGNATURE_MANAGEMENT')}
                    >
                      Signatures
                    </li>
                  </ul>
                )}
              </li>
            </ul>
          </div>

          <div className="settings-main">
            <div className="settings-content-header">
              <h3>
                {activeSubcategory === 'AI_RUNTIME'
                  ? 'AI Runtime & Processors'
                  : (structure[activeCategory]?.[activeSubcategory]?.name || activeSubcategory)}
              </h3>
              {saving && <span className="saving-indicator">Saving...</span>}
            </div>
            
            {renderSection(activeCategory, activeSubcategory)}
          </div>
        </div>

        <div className="settings-footer">
          <div className="footer-left">
            {hasChanges() && (
              <span className="changes-indicator">
                🔄 {getChangeCount()} changes
              </span>
            )}
          </div>
          <div className="footer-right">
            <button 
              className="btn-cancel" 
              onClick={handleCancelChanges}
              disabled={!hasChanges() || saving}
            >
              Cancel
            </button>
            <button 
              className="btn-save" 
              onClick={handleSaveAll}
              disabled={!hasChanges() || saving}
            >
              {saving ? 'Saving...' : 'Save'}
            </button>
            <button className="btn-close" onClick={onClose}>Close</button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DetailedSettings;