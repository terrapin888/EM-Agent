import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import Login from "./components/Login";
import { LanguageProvider } from "./contexts/LanguageContext";
import "./App.css";
import "./styles/theme.css";
import { apiUrl } from "./api/client";

const Root = () => {
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [email, setEmail] = useState("");
  const [appPassword, setAppPassword] = useState("");

  // Consume Google OAuth2 callback fragment (#oauth_email=...&oauth_token=...)
  useEffect(() => {
    const hash = window.location.hash || "";
    if (!hash.includes("oauth_email=") || !hash.includes("oauth_token=")) return;
    const params = new URLSearchParams(hash.replace(/^#/, ""));
    const oauthEmail = params.get("oauth_email");
    const oauthToken = params.get("oauth_token");
    if (oauthEmail && oauthToken) {
      setEmail(oauthEmail);
      setAppPassword(oauthToken);
      setIsLoggedIn(true);
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }, []);

  // ✅ Login handler (supports Gmail, Outlook/M365, Naver, and custom corporate IMAP/SMTP)
  const handleLogin = async (userEmail, userPassword, serverOptions = undefined) => {
    try {
      console.log(`[🔑 Main login] ${userEmail}`);
      
      // Call backend login API
      const response = await fetch(apiUrl("/api/login"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include", // include session cookie
        body: JSON.stringify({ 
          email: userEmail,
          app_password: userPassword,
          ...(serverOptions || {}),
        }),
      });

      const data = await response.json();

      if (response.ok && data.success) {
        console.log("[✅ Main backend login succeeded]", data.session_id);
        
        // Set frontend state
        setEmail(userEmail);
        setAppPassword(userPassword);
        localStorage.setItem("email", userEmail);
        localStorage.setItem("appPassword", userPassword);
        setIsLoggedIn(true);
        
        return true;
      } else {
        console.error("[❗Main backend login failed]", data.error);
        alert(`Login failed: ${data.error}`);
        return false;
      }
    } catch (error) {
      console.error("[❗Main login error]", error);
      alert("An error occurred while logging in.");
      return false;
    }
  };

  // ✅ Logout handler
  const handleLogout = async () => {
    try {
      console.log(`[🚪 Main logout] ${email}`);
      
      // Call backend logout API
      const response = await fetch(apiUrl("/api/logout"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include", // include session cookie
        body: JSON.stringify({ email }),
      });

      const data = await response.json();
      if (response.ok && data.success) {
        console.log("[✅ Main backend logout succeeded]");
      } else {
        console.error("[❗Main backend logout failed]", data.error);
      }
    } catch (error) {
      console.error("[❗Main logout error]", error);
    } finally {
      // Reset frontend state (regardless of backend success/failure)
      setIsLoggedIn(false);
      setEmail("");
      setAppPassword("");
      localStorage.removeItem("email");
      localStorage.removeItem("appPassword");
      
      // Remove dark theme class (so the login screen doesn't break)
      document.documentElement.classList.remove('dark-theme');
      
      console.log("[🔄 Main logout complete] all data reset");
    }
  };

  return isLoggedIn ? (
    <App email={email} appPassword={appPassword} onLogout={handleLogout} />
  ) : (
    <Login onLogin={handleLogin} />
  );
};

ReactDOM.createRoot(document.getElementById("root")).render(
  <LanguageProvider>
    <Root />
  </LanguageProvider>
);
