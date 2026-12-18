import { useEffect, useState } from 'react';
import { apiUrl } from '../api/client';

/**
 * Manages AI runtime inspection, model discovery, connection testing,
 * and configuration updates for DetailedSettings.
 */
export function useRuntimeConfig(activeSubcategory) {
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

  const fetchRuntimeInfo = async () => {
    setRuntimeLoading(true);
    setRuntimeStatus('');
    try {
      const response = await fetch(apiUrl('/api/runtime-info'), {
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

  useEffect(() => {
    if (activeSubcategory === 'AI_RUNTIME' && !runtimeInfo && !runtimeLoading) {
      fetchRuntimeInfo();
    }
  }, [activeSubcategory]);

  const fetchProviderModels = async (provider, baseUrl = '') => {
    setModelsLoading(true);
    try {
      const params = new URLSearchParams({ provider: provider || 'auto' });
      if (baseUrl && baseUrl.trim()) {
        params.set('base_url', baseUrl.trim());
      }
      const response = await fetch(apiUrl(`/api/runtime-models?${params.toString()}`), {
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
      const response = await fetch(apiUrl('/api/runtime-test'), {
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
      const response = await fetch(apiUrl('/api/runtime-config'), {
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

  return {
    runtimeInfo,
    runtimeLoading,
    runtimeSaving,
    runtimeStatus,
    providerModels,
    modelsLoading,
    runtimeTesting,
    runtimeTestResult,
    setRuntimeTestResult,
    runtimeForm,
    setRuntimeForm,
    fetchRuntimeInfo,
    fetchProviderModels,
    handleTestRuntime,
    handleApplyRuntime
  };
}
