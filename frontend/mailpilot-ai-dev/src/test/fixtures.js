// Sample data shared by component tests. Shapes follow the Flask API responses.

export const USER_EMAIL = "tester@example.com";
export const APP_PASSWORD = "test-app-password";

export const inboxEmails = [
  {
    id: "m1",
    subject: "Project meeting tomorrow",
    from: "Alice <alice@example.com>",
    date: "2025-03-12 09:00",
    body: "We have a project meeting tomorrow at 3 PM.",
    tag: "important",
    summary: "Project meeting scheduled for tomorrow.",
    classification: "company.",
    attachments: [],
  },
  {
    id: "m2",
    subject: "Limited time offer",
    from: "Shop <deals@shop.example.com>",
    date: "2025-03-11 08:00",
    body: "Buy now and save 50%.",
    tag: "spam",
    summary: "Promotional offer.",
    classification: "spam mail.",
    attachments: [],
  },
];

export const sentEmails = [
  {
    id: "s1",
    subject: "Quarterly report draft",
    from: USER_EMAIL,
    date: "2025-03-10 17:00",
    body: "Please find the draft attached.",
    tag: "sent",
    summary: "(Sent mail)",
    classification: "sent",
    attachments: [],
  },
];

export const todos = [
  {
    id: 101,
    type: "meeting",
    title: "Project meeting",
    description: "meeting with Alice",
    date: null,
    time: "15:00",
    priority: "high",
    status: "pending",
    source_email: { from: "Alice <alice@example.com>", subject: "Project meeting tomorrow" },
  },
  {
    id: 102,
    type: "task",
    title: "Review design document",
    description: "Task requested by Bob",
    date: null,
    time: null,
    priority: "medium",
    status: "pending",
    source_email: { from: "manual" },
  },
];

// Subset of backend SETTINGS_STRUCTURE used by DetailedSettings.
export const settingsStructure = {
  GENERAL: {
    READ: {
      name: "Read",
      sections: {
        EMAIL_FETCH_SETTINGS: {
          name: "Mail fetch settings",
          fields: {
            gmailFetchCount: { label: "Number of emails fetched from Gmail (3-100)", type: "number", default: 5, min: 3, max: 100 },
            itemsPerPage: { label: "Emails per page (3-50)", type: "number", default: 10, min: 3, max: 50 },
          },
        },
      },
    },
    WRITE: { name: "Write", sections: {} },
    THEME: { name: "Theme", sections: {} },
  },
  MY_EMAIL: {
    SIGNATURE_MANAGEMENT: { name: "Signature management", sections: {} },
  },
};
