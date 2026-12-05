# PERSONA FINDER AI
### AI-Powered Professional Research, Public Information Discovery & Image Intelligence

## 1. Project Overview

Persona Finder AI is an AI-powered research platform built with Python, FastAPI and modern web technologies.

The platform helps users research publicly available professional information, organisations, businesses, publications and portfolios.

It also supports authorised image uploads and non-identifying image analysis.

The system is designed around responsible research, transparent evidence, data security and privacy protection.

## 2. Core Features

### 2.1 Professional Research
- Search publicly available professional information.
- Discover professional biographies and career histories.
- Research publicly listed employment and qualifications.
- Discover professional portfolios and publications.
- Research companies, institutions and organisations.
- Find officially published organisational contact information.

### 2.2 Image Intelligence
- Accept authorised image uploads.
- Perform image preprocessing.
- Extract EXIF metadata where available.
- Perform OCR on visible text.
- Detect objects and scenes.
- Analyse image quality and resolution.
- Identify image context without identifying people.
- Preserve image-source information.

### 2.3 Search Engine Integration
- Brave Search API.
- Google Custom Search API.
- Multiple search-provider support.
- Search-result deduplication.
- Source verification.
- Evidence collection.
- Retrieval timestamps.

### 2.4 Evidence Management
- Store research records.
- Preserve original source URLs.
- Record retrieval dates.
- Maintain research history.
- Allow users to delete their records.
- Distinguish verified information from unverified information.

## 3. Privacy and Prohibited Capabilities

The following capabilities are explicitly excluded from the platform:

1. Personal-data harvesting.
2. Facial recognition and biometric identification of people from photographs.
3. Discovery or harvesting of private phone numbers, residential addresses and personal email addresses.
4. Scraping private or login-protected accounts.
5. Matching people using uncertain identity assumptions.

These restrictions apply to the backend, frontend, database and API.

### Safe alternatives

| Excluded capability | Supported alternative |
|---|---|
| Personal-data harvesting | Consent-based professional research |
| Facial recognition | Non-identifying image analysis |
| Private contact discovery | Officially published business contacts |
| Private-account scraping | Publicly accessible professional sources |
| Uncertain identity matching | Source-based evidence with explicit uncertainty |

## 4. Technical Architecture

### Backend
- Python 3.11+
- FastAPI
- HTTPX
- SQLite for development
- PostgreSQL for future production deployment

### Frontend
- HTML5
- CSS3
- JavaScript
- Responsive dashboard
- Research history
- Evidence viewer
- Image-analysis interface

### Search Providers
- Brave Search API
- Google Custom Search API

### Image Processing
- Pillow
- OCR tools
- EXIF metadata extraction
- Non-identifying object and scene analysis

### Security
- Authentication
- Role-based access controls
- User-separated research records
- HTTPS
- API rate limiting
- Audit logging
- Secure environment variables
- Data retention and deletion controls

## 5. Repository Structure

```text
persona-finder-ai/
├── app/
│   ├── main.py
│   ├── providers/
│   │   ├── base.py
│   │   ├── brave.py
│   │   └── google_cse.py
│   ├── services/
│   │   ├── research.py
│   │   ├── evidence.py
│   │   └── image_analysis.py
│   ├── security/
│   │   ├── authentication.py
│   │   └── access_control.py
│   └── database/
│       ├── models.py
│       └── database.py
├── static/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── docs/
│   ├── architecture.md
│   ├── privacy_policy.md
│   ├── acceptable_use.md
│   └── security.md
├── tests/
│   ├── test_api.py
│   ├── test_privacy.py
│   └── test_evidence.py
├── .github/
│   └── workflows/
│       └── tests.yml
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── LICENSE
```

## 6. Installation

Clone the repository:

```bash
git clone https://github.com/zebra-a-tech/persona-finder-ai.git
cd persona-finder-ai
```

Create a virtual environment:

```bash
python -m venv venv
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure environment variables using `.env.example`.

Never commit API keys or passwords.

Run the application:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 7. Development Roadmap

### Phase 1 — Foundation
- FastAPI application.
- Database configuration.
- Provider architecture.
- Initial tests.

### Phase 2 — Search Engine Integration
- Brave Search.
- Google Custom Search.
- Search-result processing.
- Evidence storage.

### Phase 3 — Frontend
- Responsive dashboard.
- Research interface.
- Search results.
- Research history.

### Phase 4 — Image Intelligence
- Authorised image uploads.
- Image preprocessing.
- OCR.
- EXIF extraction.
- Object and scene analysis.

### Phase 5 — Privacy Enforcement
- Prohibited-request validation.
- Consent controls.
- Safe API validation.
- Data deletion.
- Privacy audit tests.

### Phase 6 — Security
- Authentication.
- User separation.
- Authorization.
- Rate limiting.
- Audit logging.

### Phase 7 — Production Deployment
- PostgreSQL integration.
- Secure hosting.
- HTTPS.
- Monitoring.
- Backup and recovery.

## 8. Responsible Use

Persona Finder AI is intended for legitimate professional research, organisational research and authorised image analysis.

Users must respect applicable privacy, copyright and data-protection laws.

The system must not be used to stalk, harass, impersonate, identify unknown people through photographs or collect private personal information.

## 9. License

This project is licensed under the MIT License, subject to the applicable third-party dependency licenses.

## 10. Project Information

**Repository:** zebra-a-tech/persona-finder-ai

**Project:** Persona Finder AI

**Framework:** FastAPI

**Language:** Python

**Development approach:** Modular, privacy-conscious and evidence-driven.
