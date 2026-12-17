const sampleEmails = [
  {
    id: 1,
    subject: "🔔 New assignment notice",
    from: "professor@university.edu",
    date: "2025-07-15",
    body: "Hello, this week's assignment is to read chapter 3 and submit a summary.",
    tag: "inbox",
  },
  {
    id: 2,
    subject: "📦 Delivery complete",
    from: "shop@naver.com",
    date: "2025-07-14",
    body: "Your order is scheduled to arrive today. Please check.",
    tag: "spam",
  },
  {
    id: 3,
    subject: "💡 AI project meeting notes",
    from: "teamlead@copilotai.com",
    date: "2025-07-13",
    body: "I've summarized and sent the AI assistant feature details we discussed yesterday.",
    tag: "important",
  },
];

// ✅ Global variable tracking the currently displayed mail list
let currentMailList = sampleEmails;

function renderMailList(emails) {
  const mailList = document.getElementById("mailList");
  const mailCount = document.getElementById("mailCount");

  mailList.innerHTML = "";
  mailCount.textContent = `${emails.length} total`;

  emails.forEach((email) => {
    const card = document.createElement("div");
    card.className = "mail-card";
    card.innerHTML = `
      <div class="subject">${email.subject}</div>
      <div class="from">From: ${email.from}</div>
      <div class="date">${email.date}</div>
    `;

    card.addEventListener("click", () => {
      showMailDetail(email);
    });

    mailList.appendChild(card);
  });
}

function showMailDetail(email) {
  document.getElementById("emailSubject").textContent = email.subject;
  document.getElementById("emailFrom").textContent = `From: ${email.from}`;
  document.getElementById("emailDate").textContent = `Received: ${email.date}`;
  document.getElementById("emailBody").textContent = email.body;
}

window.onload = () => {
  renderMailList(sampleEmails);
};

const navItems = document.querySelectorAll(".nav-item");

navItems.forEach((item) => {
  item.addEventListener("click", () => {
    navItems.forEach((el) => el.classList.remove("active"));
    item.classList.add("active");

    const selected = item.textContent.trim();

    const tabMap = {
      "All mail": "ALL",
      "Important": "important",
      "Inbox": "inbox",
      "Sent": "sent",
      "Sent to myself": "self",
      Spam: "spam",
      "Keyword filter": "keyword",
    };

    const tagToFilter = tabMap[selected];

    if (tagToFilter === "ALL") {
      currentMailList = sampleEmails;
    } else {
      currentMailList = sampleEmails.filter((mail) => mail.tag === tagToFilter);
    }

    renderMailList(currentMailList);

    // Reset detail view
    document.getElementById("emailSubject").textContent = "";
    document.getElementById("emailFrom").textContent = "";
    document.getElementById("emailDate").textContent = "";
    document.getElementById("emailBody").textContent = "";

    // Reset search box
    document.getElementById("searchInput").value = "";
  });
});

// 🔍 Search feature
const searchInput = document.getElementById("searchInput");

searchInput.addEventListener("input", () => {
  const keyword = searchInput.value.toLowerCase();
  const filtered = currentMailList.filter(
    (mail) =>
      mail.subject.toLowerCase().includes(keyword) ||
      mail.from.toLowerCase().includes(keyword)
  );
  renderMailList(filtered);
});
