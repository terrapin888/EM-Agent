import React, { useEffect, useState } from "react";
import "./Login.css";
import { apiUrl } from "../api/client";

const Login = ({ onLogin, setEmail, setAppPassword, setIsLoggedIn }) => {
  const [inputEmail, setInputEmail] = useState("");
  const [inputPassword, setInputPassword] = useState("");
  const [isLogging, setIsLogging] = useState(false);
  const [oauthConfigured, setOauthConfigured] = useState(false);
  const [oauthNotice, setOauthNotice] = useState("");

  useEffect(() => {
    let active = true;
    fetch(apiUrl("/api/auth/google/status"), { credentials: "include" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active && data && typeof data.configured === "boolean") {
          setOauthConfigured(data.configured);
        }
      })
      .catch(() => {
        // Ignore when backend is offline or unmocked
      });
    return () => {
      active = false;
    };
  }, []);

  const handleGoogleOAuth = () => {
    if (!oauthConfigured) {
      setOauthNotice(
        "Google OAuth2 is not configured yet. Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET on the backend, or sign in with a Gmail App Password above."
      );
      return;
    }
    window.location.href = apiUrl("/api/auth/google/start?redirect=1");
  };

  // ✅ Props debugging
  console.log("[🔍 Login props check]", {
    onLogin: typeof onLogin,
    setEmail: typeof setEmail,
    setAppPassword: typeof setAppPassword,
    setIsLoggedIn: typeof setIsLoggedIn,
  });

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!inputEmail || !inputPassword) {
      alert("Please enter your email and password.");
      return;
    }

    setIsLogging(true);

    try {
      console.log("[🔑 Login attempt]", inputEmail);

      // ✅ New approach (when onLogin exists)
      if (onLogin && typeof onLogin === "function") {
        console.log("[🆕 New approach] using onLogin function");
        const success = await onLogin(inputEmail, inputPassword);

        if (success) {
          console.log("[✅ Login successful]");
        } else {
          console.log("[❗Login failed]");
        }
      }
      // ✅ Legacy approach (fallback)
      else if (setEmail && setAppPassword && setIsLoggedIn) {
        console.log("[🔄 Legacy approach] using individual setters");
        setEmail(inputEmail);
        setAppPassword(inputPassword);

        // setState is batched, so run after a delay
        setTimeout(() => {
          setIsLoggedIn(true);
        }, 10);
      }
      // ❌ When neither exists
      else {
        console.error("[❗Props error] onLogin or individual setters are required");
        alert(
          "The login function is not wired up correctly. Please contact the developer."
        );
      }
    } catch (error) {
      console.error("[❗Login error]", error);
      alert("An error occurred while logging in.");
    } finally {
      setIsLogging(false);
    }
  };

  return (
    <div className="login-container">
      <h1 className="logo">📬 E.M.Pilot</h1>

      <form className="login-form" onSubmit={handleSubmit}>
        <input
          type="email"
          placeholder="Email address"
          value={inputEmail}
          onChange={(e) => setInputEmail(e.target.value)}
          disabled={isLogging}
        />
        <input
          type="password"
          placeholder="App password"
          value={inputPassword}
          onChange={(e) => setInputPassword(e.target.value)}
          disabled={isLogging}
        />

        <button
          type="submit"
          disabled={isLogging}
          style={{
            backgroundColor: isLogging ? "#ccc" : "",
            cursor: isLogging ? "not-allowed" : "pointer",
          }}
        >
          {isLogging ? "🔄 Logging in..." : "🔑 Log in"}
        </button>
      </form>

      <div style={{ marginTop: "12px", textAlign: "center" }}>
        <button
          type="button"
          onClick={handleGoogleOAuth}
          disabled={isLogging}
          style={{
            width: "100%",
            padding: "10px 14px",
            borderRadius: "8px",
            border: "1px solid #cbd5e1",
            backgroundColor: "#ffffff",
            color: "#1e293b",
            fontWeight: 600,
            cursor: isLogging ? "not-allowed" : "pointer",
          }}
        >
          🔐 Sign in with Google (OAuth2)
        </button>
        {oauthNotice && (
          <div
            role="status"
            style={{
              marginTop: "8px",
              fontSize: "12px",
              color: "#92400e",
              backgroundColor: "#fef3c7",
              borderRadius: "6px",
              padding: "8px 10px",
              textAlign: "left",
            }}
          >
            {oauthNotice}
          </div>
        )}
      </div>

      {isLogging && (
        <div
          style={{
            marginTop: "15px",
            textAlign: "center",
            fontSize: "14px",
            color: "#666",
          }}
        >
          Processing... ⏳
        </div>
      )}
      {/* ✅ Help section */}
      <div
        style={{
          marginTop: "30px",
          fontSize: "12px",
          color: "#666",
          textAlign: "center",
        }}
      >
        <div style={{ marginBottom: "10px" }}>
          <strong>📧 How to set up a Gmail app password:</strong>
        </div>
        <div style={{ textAlign: "left", maxWidth: "300px", margin: "0 auto" }}>
          1. Gmail account → Security settings
          <br />
          2. Enable 2-Step Verification
          <br />
          3. Create an app password
          <br />
          4. Use the generated 16-character password
        </div>
        <div style={{ marginTop: "15px", fontSize: "11px", color: "#999" }}>
          🔒 Your personal information is kept safe
        </div>
      </div>
    </div>
  );
};

export default Login;
