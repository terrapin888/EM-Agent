import React, { useState, useRef, useEffect } from "react";
import "./Chatbot.css";

const Chatbot = ({ email, appPassword }) => {
  const [messages, setMessages] = useState([
    {
      type: "bot",
      content:
        "Hello! I'm your AI mail assistant. How can I help you?\n\n🔧 **Available features:**\n• Grammar/spelling correction\n• Mail search (by person/keyword)\n• AI reply generation\n• App settings changes (theme, font, mail settings)",
      timestamp: new Date(),
    },
  ]);
  const [inputValue, setInputValue] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // ✅ Email-search-only function
  const handleEmailSearch = async (userInput) => {
    try {
      console.log("[🔍 Email search started]", userInput);

      const response = await fetch("http://localhost:5001/api/email-search", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body: JSON.stringify({
          user_input: userInput,
          email: email,
          app_password: appPassword,
        }),
      });

      const data = await response.json();

      if (response.ok && data.success) {
        console.log("[✅ Email search succeeded]", data.found_count);

        let responseContent = `🔍 **Search results**\n\n`;
        responseContent += `📧 Search target: "${data.search_target}"\n`;
        responseContent += `📊 Mails found: ${data.found_count}\n\n`;

        if (data.results && data.results.length > 0) {
          responseContent += `**Mails found:**\n\n`;
          data.results.forEach((mail, index) => {
            responseContent += `**${index + 1}. ${mail.subject}**\n`;
            responseContent += `📤 From: ${mail.from}\n`;
            responseContent += `📅 Date: ${mail.date}\n`;
            responseContent += `📝 Content: ${mail.body.substring(0, 100)}${
              mail.body.length > 100 ? "..." : ""
            }\n\n`;
          });
        } else {
          responseContent += `❌ No mails found related to "${data.search_target}".\n\n`;
          responseContent += `💡 **Search tips:**\n`;
          responseContent += `• Search by email address: "abc@gmail.com에서 온 메일"\n`;
          responseContent += `• Search by name: "김철수님의 메일"\n`;
          responseContent += `• Search by keyword: "회의 관련 메일"`;
        }

        return {
          type: "bot",
          content: responseContent,
          timestamp: new Date(),
          action: "email_search_result",
          searchData: data,
        };
      } else {
        return {
          type: "bot",
          content: `❌ Search failed: ${data.message || data.error}`,
          timestamp: new Date(),
          action: "email_search_error",
        };
      }
    } catch (error) {
      console.error("[❗Email search error]", error);
      return {
        type: "bot",
        content:
          "❌ An error occurred while searching email. Please check your network connection.",
        timestamp: new Date(),
        action: "email_search_error",
      };
    }
  };

  const handleSendMessage = async () => {
    if (!inputValue.trim() || isLoading) return;

    const userMessage = {
      type: "user",
      content: inputValue,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    const currentInput = inputValue;
    setInputValue("");
    setIsLoading(true);

    try {
      console.log("[🤖 Chatbot request]", currentInput);

      // ✅ Classify intent first
      const response = await fetch("http://localhost:5001/api/chatbot", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body: JSON.stringify({
          email: email,
          app_password: appPassword,
          user_input: currentInput,
        }),
      });

      const data = await response.json();

      if (response.ok) {
        console.log("[✅ Chatbot response]", data.action, data.confidence);

        // ✅ For email search intent, use the chatbot service response directly
        if (data.action === "email_search" || data.action === "person_search") {
          console.log("[🔍 Email search complete] handled directly by the chatbot service");

          // Use the response already searched and formatted by the chatbot service
          const botMessage = {
            type: "bot",
            content: data.response || "Could not fetch search results.",
            timestamp: new Date(),
            action: data.action,
            confidence: data.confidence,
          };
          setMessages((prev) => [...prev, botMessage]);
        } else {
          // ✅ Regular chatbot response
          const botMessage = {
            type: "bot",
            content:
              data.response || "Sorry, an error occurred while processing.",
            timestamp: new Date(),
            action: data.action || null,
            confidence: data.confidence || 0,
          };
          setMessages((prev) => [...prev, botMessage]);
          
          // 🎯 Dispatch UI refresh event on successful settings change
          if (data.action === "settings_control" && data.response && data.response.includes("✅")) {
            console.log("[🔄 Settings refresh] settings change succeeded, updating UI...");
            setTimeout(() => {
              window.dispatchEvent(new Event('settingsUpdated'));
            }, 100); // slight delay for a stable update
          }
        }
      } else {
        console.error("[❗Chatbot response error]", data.error);

        if (response.status === 401) {
          const errorMessage = {
            type: "bot",
            content: "Your login session has expired. Please log in again.",
            timestamp: new Date(),
          };
          setMessages((prev) => [...prev, errorMessage]);

          setTimeout(() => {
            window.location.reload();
          }, 3000);
        } else {
          throw new Error(data.error || "Server error");
        }
      }
    } catch (error) {
      console.error("[❗Chatbot request failed]", error);
      const errorMessage = {
        type: "bot",
        content: "Sorry, there is a problem connecting to the server.",
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyPress = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const formatTime = (timestamp) => {
    return timestamp.toLocaleTimeString("ko-KR", {
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const handleQuickInput = (text) => {
    setInputValue(text);
    document.querySelector(".chat-input")?.focus();
  };

  // Add a guidance message as a chatbot response
  const addGuidanceMessage = (content) => {
    const guidanceMessage = {
      type: "bot",
      content: content,
      timestamp: new Date(),
      isGuidance: true
    };
    setMessages((prev) => [...prev, guidanceMessage]);
  };

  return (
    <div className="chatbot-container">
      <div className="chatbot-header">
        <h2>🤖 AI Assistant</h2>
        <p>I can help with grammar correction, mail search and AI reply generation</p>
        <div className="chatbot-email">
          👤 {email}
        </div>
      </div>

      <div className="chatbot-messages">
        {messages.map((message, index) => (
          <div
            key={index}
            className={`message ${
              message.type === "user" 
                ? "user-message" 
                : message.isGuidance 
                  ? "bot-message guidance"
                  : "bot-message"
            }`}
          >
            <div className="message-content">
              <div className="message-text" style={{ whiteSpace: "pre-line" }}>
                {message.content}
              </div>
              <div className="message-time">
                {formatTime(message.timestamp)}
                {process.env.NODE_ENV === "development" &&
                  message.type === "bot" &&
                  message.action && (
                    <div
                      style={{
                        fontSize: "10px",
                        color: "#999",
                        marginTop: "2px",
                      }}
                    >
                      🎯 {message.action}{" "}
                      {message.confidence &&
                        `(${(message.confidence * 100).toFixed(1)}%)`}
                    </div>
                  )}
              </div>
            </div>
          </div>
        ))}

        {isLoading && (
          <div className="message bot-message">
            <div className="message-content">
              <div className="typing-indicator">
                <span></span>
                <span></span>
                <span></span>
              </div>
              <div className="message-time">Processing...</div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div className="chatbot-input-container">
        <div className="input-suggestions">
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("📝 **Grammar/spelling correction**\n\nPlease enter the text you want corrected.\n\n💡 **Examples:**\n• '안녕하세요. 제가 오늘 회의에 참석못할것 같습니다' 교정해주세요\n• 'I can't attend meeting today' 교정해주세요\n\n➡️ Enter the text to correct in the input box below!")}
          >
            Spelling correction
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("🔍 **Advanced keyword search**\n\nPlease enter the keywords and conditions you want to search for.\n\n💡 **Basic search:**\n• '회의 관련 메일 찾아줘'\n• '프로젝트 업데이트 검색'\n\n🗓️ **Search by date:**\n• '어제 받은 메일 보여줘'\n• '지난주 회의 메일 찾아줘'\n• '최근 3일 메일'\n\n🔢 **Count limit:**\n• '최신 메일 5개만'\n• '회의 관련 메일 3개'\n\n📧 **Search by type:**\n• '받은메일만 검색'\n• '보낸메일 중 프로젝트 관련'\n\n➡️ Enter your search conditions in the input box below!")}
          >
            Keyword search
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("👤 **Advanced search by person**\n\nPlease enter the person and conditions you want to search for.\n\n💡 **Basic search by person:**\n• '김철수님 메일 보여줘'\n• '교수님 이메일 찾아줘'\n\n🗓️ **Add a date condition:**\n• '김철수님 어제 메일'\n• '교수님 지난주 이메일'\n• '박영희씨 최근 3일 메일'\n\n📧 **Search by type:**\n• '김철수님 받은메일만'\n• '교수님 보낸메일 찾아줘'\n\n🔢 **Count limit:**\n• '김철수님 메일 5개만'\n• '교수님 최신 메일 3개'\n\n➡️ Enter the person and conditions in the input box below!")}
          >
            Search by name
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("📧 **Email address search**\n\nPlease enter the email address you want to search for.\n\n💡 **Examples:**\n• 'abc@gmail.com 메일 보여줘'\n• 'john@company.com 이메일 찾아줘'\n• 'redacted@example.com에서 온 메일'\n\n➡️ Enter an email address in the input box below!")}
          >
            Search by email
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("📊 **Email statistics**\n\nPlease enter the statistics you want to see.\n\n💡 **Examples:**\n• '오늘 메일 몇 개?'\n• '이번주 메일 개수'\n• '총 메일 통계'\n• '어제 받은 메일 개수'\n• '이번달 메일 몇 개?'\n\n➡️ Enter the statistics you want in the input box below!")}
          >
            Mail statistics
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("🌙 **Theme settings**\n\nSee the examples below to change the theme.\n\n💡 **Examples:**\n• '다크모드로 바꿔줘'\n• '라이트 테마로 변경해줘'\n• '테마를 어둡게 해줘'\n• '밝은 모드로 설정해줘'\n\n➡️ Enter the theme you want in the input box below!")}
          >
            Theme settings
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("🔤 **Font settings**\n\nSee the examples below to change the font and size.\n\n💡 **Font size examples:**\n• '폰트 크기를 18px로 바꿔줘'\n• '글자 크기를 16px로 설정해줘'\n\n💡 **Font family examples:**\n• '글꼴을 맑은 고딕으로 변경해줘'\n• '폰트를 Arial로 바꿔줘'\n• '글꼴을 돋움으로 설정해줘'\n\n➡️ Enter the font you want in the input box below!")}
          >
            Font settings
          </button>
          <button
            className="suggestion-btn"
            onClick={() => addGuidanceMessage("📧 **Mail settings**\n\nSee the examples below to change mail settings.\n\n💡 **Gmail fetch count:**\n• 'Gmail 메일을 50개씩 가져와줘'\n• '메일 가져오기 개수를 30개로 설정해줘'\n\n💡 **Page size:**\n• '페이지에 10개씩 보여줘'\n• '한 페이지에 5개씩 표시해줘'\n\n💡 **Sender name:**\n• '발신자 이름을 김철수로 바꿔줘'\n• '내 이름을 박영희로 설정해줘'\n\n➡️ Enter the setting you want in the input box below!")}
          >
            Mail settings
          </button>
        </div>

        <div className="input-area">
          <textarea
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={handleKeyPress}
            placeholder="How can I help you? (Press Enter to send)"
            className="chat-input"
            rows="2"
            disabled={isLoading}
          />
          <button
            onClick={handleSendMessage}
            disabled={!inputValue.trim() || isLoading}
            className="send-button"
          >
            {isLoading ? "⏳" : "📤"}
          </button>
        </div>
      </div>
    </div>
  );
};

export default Chatbot;
