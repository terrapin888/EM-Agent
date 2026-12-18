import { useState } from "react";
import { apiUrl } from "../api/client";

function BackendTestButton() {
  const [result, setResult] = useState("");

  const testBackend = () => {
    fetch(apiUrl("/api/test"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: "Test request sent from React." }),
    })
      .then((res) => res.json())
      .then((data) => {
        console.log("Backend response:", data);
        setResult(data.message);
      })
      .catch((err) => {
        console.error("Backend request failed:", err);
        setResult("❌ Request failed");
      });
  };

  return (
    <div>
      <button onClick={testBackend}>✅ Test backend connection</button>
      {result && <p>👉 Backend response: {result}</p>}
    </div>
  );
}

export default BackendTestButton;
