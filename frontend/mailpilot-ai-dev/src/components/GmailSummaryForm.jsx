import { useEffect, useState, forwardRef, useImperativeHandle } from "react";
import { apiUrl } from "../api/client";

const GmailSummaryForm = forwardRef(
  ({ email, appPassword, after, setEmails, selectedTag }, ref) => {
    const [error, setError] = useState("");
    const [isLoading, setIsLoading] = useState(false);
    const [loadingMessage, setLoadingMessage] = useState("");
    const [gmailFetchCountCache, setGmailFetchCountCache] = useState(5); // cached setting value

    // Detect settings updates
    useEffect(() => {
      const handleSettingsUpdate = () => {
        console.log('[📧 GmailSummaryForm] settings update event received, refreshing Gmail settings');
        fetchGmailSettings();
      };
      
      window.addEventListener('settingsUpdated', handleSettingsUpdate);
      
      return () => {
        window.removeEventListener('settingsUpdated', handleSettingsUpdate);
      };
    }, [email]);

    // Fetch Gmail settings (split into a separate function)
    const fetchGmailSettings = async () => {
      if (!email) return;
      
      try {
        const settingsRes = await fetch(apiUrl(`/api/settings/GENERAL/READ?email=${encodeURIComponent(email)}`), {
          credentials: 'include'
        });
        const settingsData = await settingsRes.json();
        if (settingsData.success && settingsData.settings) {
          const newGmailFetchCount = settingsData.settings.gmailFetchCount || 5;
          setGmailFetchCountCache(newGmailFetchCount);
          console.log("[⚙️ Gmail fetch count updated]", newGmailFetchCount);
        }
      } catch (settingsErr) {
        console.warn("[⚠️ Failed to fetch Gmail settings]", settingsErr);
      }
    };

    // Load initial settings
    useEffect(() => {
      fetchGmailSettings();
    }, [email]);

    const fetchData = async () => {
      if (!email || !appPassword) {
        console.log("[⚠️ GmailSummaryForm] no email or password");
        return;
      }

      setIsLoading(true);
      setLoadingMessage("📤 Loading sent emails...");
      setError("");

      try {
        console.log(
          "[📧 Mail request started]",
          email,
          after ? "refresh" : "first load"
        );

        // Use cached Gmail fetch count
        const gmailFetchCount = gmailFetchCountCache;
        console.log("[⚙️ Gmail fetch count (cached)]", gmailFetchCount);

        // Always fetch inbox + sent regardless of tag
        // Only called on login/refresh, so always fetch both
        console.log("[📧 Requesting sent mail first]");

          // 1. Fetch sent mail first and show immediately on first load
          const sentRes = await fetch(apiUrl("/api/emails/sent"), {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
            },
            credentials: "include",
            body: JSON.stringify({ email, count: gmailFetchCount, app_password: appPassword }),
          });

          const sentData = await sentRes.json();
          console.log("[📤 Sent mail response received]", sentData.emails?.length || 0);

          let sentShownEarly = false;
          if (!after && sentRes.ok && Array.isArray(sentData.emails) && sentData.emails.length > 0) {
            setEmails(sentData.emails, { partial: true });
            sentShownEarly = true;
          }

          // 2. Fetch & summarize inbox mail (streams 1 mail at a time when backend supports NDJSON)
          setLoadingMessage(
            `🤖 Syncing & summarizing inbox (up to ${gmailFetchCount})...`
          );
          console.log("[📧 Requesting inbox mail]");
          const inboxRes = await fetch(apiUrl("/api/summary"), {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Accept: "application/x-ndjson, application/json",
            },
            credentials: "include",
            body: JSON.stringify({
              email,
              app_password: appPassword,
              after: after || null,
              count: gmailFetchCount,
            }),
          });

          const contentType = (inboxRes.headers.get("content-type") || "").toLowerCase();
          let inboxData = null;

          if (inboxRes.ok && contentType.includes("application/x-ndjson") && inboxRes.body) {
            const reader = inboxRes.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";
            const streamedEmails = [];
            const sentBase = sentRes.ok && Array.isArray(sentData.emails) ? sentData.emails : [];
            let streamError = null;
            let sessionInfo = null;

            while (true) {
              const { done, value } = await reader.read();
              if (done) break;
              buffer += decoder.decode(value, { stream: true });
              const lines = buffer.split("\n");
              buffer = lines.pop() || "";

              for (const line of lines) {
                const trimmed = line.trim();
                if (!trimmed) continue;
                let evt;
                try {
                  evt = JSON.parse(trimmed);
                } catch {
                  continue;
                }
                if (evt.event === "start") {
                  setLoadingMessage(`🤖 Summarizing inbox (0/${evt.total})...`);
                } else if (evt.event === "email" && evt.email) {
                  streamedEmails.push(evt.email);
                  setLoadingMessage(`🤖 Summarizing inbox (${evt.index}/${evt.total})...`);
                  setEmails([...streamedEmails, ...sentBase], {
                    partial: true,
                  });
                } else if (evt.event === "done") {
                  sessionInfo = evt.user_session || null;
                } else if (evt.event === "error") {
                  streamError = evt;
                }
              }
            }

            if (streamError) {
              inboxData = { error: streamError.error || "Unexpected stream error" };
            } else {
              inboxData = { emails: streamedEmails, user_session: sessionInfo };
            }
          } else {
            inboxData = await inboxRes.json();
          }

          // Handle inbox result
          if (inboxRes.ok && inboxData?.emails) {
            console.log("[✅ Inbox response succeeded]", inboxData.emails.length);

            // Merge if sent mail also succeeded
            if (sentRes.ok && sentData.emails) {
              console.log("[✅ Sent response succeeded]", sentData.emails.length);

              // Merge inbox and sent mail (inbox shown first)
              const allEmails = [...inboxData.emails, ...sentData.emails];
              console.log("[📧 All mail]", allEmails.length, "(inbox + sent)");
              setEmails(allEmails, { replacePartial: sentShownEarly || contentType.includes("application/x-ndjson") });
            } else {
              console.log("[⚠️ Sent mail failed, showing inbox only]");
              setEmails(inboxData.emails, { replacePartial: sentShownEarly || contentType.includes("application/x-ndjson") });
            }

            setError("");

            // Print debug info (development mode only)
            if (process.env.NODE_ENV === "development" && inboxData.user_session) {
              console.log("[🔑 Session info]", inboxData.user_session);
            }
          } else {
            console.error("[❗Inbox response error]", inboxData?.error);

            // Handle 401 (authentication failure)
            if (inboxRes.status === 401) {
              setError("❗ Your login session has expired. Please log in again.");

              // Reload the page after 3 seconds to go to the login screen
              setTimeout(() => {
                window.location.reload();
              }, 3000);
            } else {
              setError(inboxData?.error || "❗Unexpected response");
            }
          }
      } catch (err) {
        console.error("[❗Mail request failed]", err);
        setError("❗Request failed: " + err.message);
      } finally {
        setIsLoading(false);
        setLoadingMessage("");
      }
    };

    // ✅ Auto-call removed - only called via the manual refresh button
    // useEffect(() => {
    //   fetchData();
    // }, []);

    useImperativeHandle(ref, () => ({
      refetch: fetchData,
    }));

    // ✅ Loading state is not shown (handled quietly)

    if (error) {
      return (
        <div
          style={{
            color: "red",
            padding: "10px",
            backgroundColor: "#fee",
            borderRadius: "4px",
            margin: "10px",
            fontSize: "14px",
          }}
        >
          {error}
        </div>
      );
    }

    if (isLoading && loadingMessage) {
      return (
        <div
          role="status"
          aria-live="polite"
          style={{
            color: "#1e40af",
            padding: "8px 12px",
            backgroundColor: "#eff6ff",
            border: "1px solid #bfdbfe",
            borderRadius: "6px",
            margin: "8px 10px",
            fontSize: "13px",
          }}
        >
          {loadingMessage}
        </div>
      );
    }

    // Render nothing when loading completed normally
    return null;
  }
);

export default GmailSummaryForm;
