// src/components/ComposeMail.jsx
import React, { useState } from "react";

const ComposeMail = ({ onSend }) => {
  const [to, setTo] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");

  const handleSend = (e) => {
    e.preventDefault();
    if (to && subject && body) {
      onSend({ to, subject, body });
      setTo("");
      setSubject("");
      setBody("");
    } else {
      alert("Please fill in all fields.");
    }
  };

  return (
    <div className="compose-container">
      <h2>✉️ Compose mail</h2>
      <form onSubmit={handleSend}>
        <input
          type="email"
          placeholder="Recipient email"
          value={to}
          onChange={(e) => setTo(e.target.value)}
          required
        />
        <input
          type="text"
          placeholder="Subject"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          required
        />
        <textarea
          placeholder="Body"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          required
        />
        <button type="submit">📤 Send</button>
      </form>
    </div>
  );
};

export default ComposeMail;
