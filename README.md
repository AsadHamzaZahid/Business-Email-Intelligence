
<div align="center">

# 🪽 WINGMATE

### Your inbox, in good hands.

**AI-Powered Business Email Intelligence Platform**

[![Live Application](https://img.shields.io/badge/Live%20Application-Wingmate-7554C8?style=for-the-badge)](https://wingmate.streamlit.app/)
[![Python](https://img.shields.io/badge/Python-3.12-blue?style=flat-square&logo=python)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-red?style=flat-square&logo=streamlit)](https://streamlit.io/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com/)

**[Launch Wingmate](https://wingmate.streamlit.app/)**

</div>

---

## 📌 About Wingmate

Wingmate is an AI-powered Business Email Intelligence platform designed to help businesses manage email overload, identify important communications, and organize their inbox into actionable workflows.

Business inboxes contain client requests, financial updates, meeting invitations, candidate communications, deadlines, and other important information. Manually reviewing hundreds of emails can be time-consuming and makes it easy to overlook critical messages.

Wingmate addresses this problem by integrating with Gmail, categorizing incoming emails, and using Large Language Models (LLMs) to analyze messages, summarize their content, identify priorities, and recommend possible follow-up actions.

**Wingmate follows a Human-in-the-Loop approach:** AI provides intelligence and recommendations, but users retain complete control over business decisions. Every suggested action can be reviewed, approved, edited, or rejected by the user.

## 🎯 Problem It Solves

Traditional email platforms are designed primarily for communication, not business intelligence.

As inboxes grow, users face several challenges:

- Important emails get buried under less relevant messages.
- Manually sorting and reviewing emails consumes valuable time.
- Business priorities and deadlines can be overlooked.
- Extracting useful information from lengthy conversations is difficult.
- Following up on important communications requires additional effort.

Wingmate transforms email management into a more structured and intelligent process.

## ✨ Key Features

### 📬 Intelligent Email Management
- Gmail integration through Google OAuth.
- Email importing and persistent storage.
- Business-focused email categorization.
- Category-based inbox filtering.
- Individual email inspection and detailed views.

### 🧠 AI-Powered Email Intelligence
- Automated email analysis using LLMs.
- Email summaries and contextual insights.
- Priority identification.
- Relevant information and entity extraction.
- Suggested follow-up actions.

### ⚙️ Background Processing
- Database-backed email analysis job queue.
- Independent background worker.
- Persistent job status tracking.
- Bounded retry handling for failed analysis.
- Analysis capacity management.

### 👤 Human-in-the-Loop Action Review
- Review AI-generated recommendations.
- Approve suggested actions.
- Edit suggested action details.
- Reject irrelevant recommendations.
- Persist review decisions and timestamps.

### 🪽 Sample Email Experience
- Explore Wingmate using fictional business emails.
- Browse different email categories.
- Inspect sample AI analysis and suggested actions.
- Experience the interface without connecting a Gmail account.

The sample experience is read-only and separate from real user data.

## 🏗️ System Architecture

Wingmate separates its frontend, backend, database, and background processing responsibilities.

```mermaid
flowchart TD
    A[User] --> B[Streamlit Frontend]
    B --> C[FastAPI Backend]
    C --> D[(Neon PostgreSQL)]
    C --> E[Gmail API]
    D --> F[Analysis Job Queue]
    F --> G[Background Worker]
    G --> H[Groq LLM API]
    H --> G
    G --> D
    D --> C
    C --> B
    B --> I[Human Action Review]
```

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Frontend | Streamlit |
| Backend | FastAPI |
| Database | PostgreSQL (Neon) |
| ORM | SQLAlchemy |
| Database Migrations | Alembic |
| Email Integration | Gmail API |
| Authentication | Google OAuth 2.0 |
| AI Integration | Groq API |
| LLM | `openai/gpt-oss-20b` |
| Background Processing | Python Worker |
| Credential Encryption | Fernet |
| Deployment | Streamlit Community Cloud |
| Backend Worker Hosting | EthioDeploy |

## 🔄 How Wingmate Works

1. **Authentication:** Users sign in to Wingmate through Google.
2. **Gmail Connection:** Users authorize Gmail access through the Google OAuth flow.
3. **Email Import:** Email messages are retrieved and stored in PostgreSQL.
4. **Categorization:** Messages are organized into business-focused categories.
5. **AI Analysis:** Eligible emails enter a background processing queue.
6. **Intelligence Generation:** The worker sends eligible email content to the LLM for analysis.
7. **Results Storage:** Analysis results are persisted in the database.
8. **Human Review:** Users inspect suggested actions and approve, edit, or reject them.

## 🧩 Engineering Decisions

### Human Control Over AI Decisions

Wingmate does not allow AI to independently make business decisions. AI-generated recommendations remain suggestions until a user reviews them.

### Background Job Processing

AI analysis runs through a separate worker instead of relying on the frontend to perform every analysis request. This keeps email processing independent of the user's browsing session.

### Persistent Data

PostgreSQL stores application data, email information, analysis results, and action-review decisions.

### Controlled AI Capacity

The current system limits AI analysis to the 30 newest emails per account. Older imported emails remain stored and accessible. This capacity rule helps manage limited AI-provider resources without removing mailbox data.

### Security

- Google OAuth-based account authorization.
- Protected credential storage using Fernet encryption.
- Separation of real account data and fictional demo data.
- Human approval required for suggested business actions.

## 🚀 Live Application

<https://wingmate.streamlit.app/>

You can explore the application through the live deployment.

**Access information:** Google sign-in and Gmail authorization are currently in Google OAuth Testing mode. Access is limited to approved test users. Gmail authorization may also need periodic renewal while the OAuth application remains in Testing mode.

## 👨‍💻 Author

**Asad Hamza Zahid**

- GitHub: [AsadHamzaZahid](https://github.com/AsadHamzaZahid)
- Repository: [Business-Email-Intelligence](https://github.com/AsadHamzaZahid/Business-Email-Intelligence)
- Live Project: [Wingmate](https://wingmate.streamlit.app/)

---

<div align="center">

### 🪽 WINGMATE
**Your inbox, in good hands.**

*Turning email overload into business intelligence.*

</div>
