import React, { createContext, useContext, useState, useEffect } from 'react';
import translations from '../locales/translations';
import { apiUrl } from "../api/client";

const LanguageContext = createContext();

export const useLanguage = () => {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return context;
};

export const LanguageProvider = ({ children }) => {
  const [language, setLanguage] = useState('ko');
  const [t, setT] = useState(translations.ko);

  // Get language from settings
  useEffect(() => {
    fetchLanguageSettings();
  }, []);

  const fetchLanguageSettings = async () => {
    try {
      const userEmail = localStorage.getItem('email');
      if (!userEmail) return;
      
      const response = await fetch(apiUrl(`/api/settings?email=${encodeURIComponent(userEmail)}`), {
        credentials: 'include'
      });
      const data = await response.json();
      if (data.success && data.settings?.GENERAL?.WRITE?.language) {
        changeLanguage(data.settings.GENERAL.WRITE.language);
      }
    } catch (error) {
      console.error('[Language] failed to load settings:', error);
    }
  };

  const changeLanguage = (lang) => {
    if (translations[lang]) {
      setLanguage(lang);
      setT(translations[lang]);
      document.documentElement.lang = lang;
    }
  };

  const value = {
    language,
    changeLanguage,
    t,
    // Helper: access nested keys (e.g. 'sidebar.inbox')
    getText: (key) => {
      const keys = key.split('.');
      let result = t;
      for (const k of keys) {
        result = result?.[k];
      }
      return result || key;
    }
  };

  return (
    <LanguageContext.Provider value={value}>
      {children}
    </LanguageContext.Provider>
  );
};

export default LanguageContext;