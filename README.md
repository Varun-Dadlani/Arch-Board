# ARCH-BOARD

ARCH-BOARD is a real-time collaborative whiteboard for designing application architecture and generating starter project boilerplate from the design.

Users can place technology components on a canvas, connect them, model application entities, collaborate with other board members, and download a generated project.

## Features

- Drag-and-drop architecture canvas built with React Flow.
- Frontend, backend, database, cache, queue, and object-storage components.
- User registration, login, JWT authentication, and owner/editor/viewer board roles.
- Real-time board editing over WebSockets.
- Redis Pub/Sub for synchronization between multiple API workers.
- Presence indicators and board group chat, with chat history stored in PostgreSQL.
- Revision-aware saves and conflict detection for concurrent edits.
- Browser `sessionStorage` drafts for edits that have not reached the server.
- Data-model editor for entities, fields, and selected CRUD operations.
- Boilerplate generation for FastAPI, Django, Express, and Spring Boot backends.
- Downloadable generated project archives with framework-specific models and CRUD routes where supported.
- Light and dark themes.

## Technology stack

| Area | Technology |
| --- | --- |
| Frontend | React 18, Vite, React Flow, React Icons |
| Backend | Python, FastAPI, Uvicorn |
| Persistence | PostgreSQL, SQLAlchemy async, asyncpg |
| Real-time services | WebSockets, Redis Pub/Sub |
| Authentication | JWT, Passlib, bcrypt |
| Code generation | Jinja2 templates and ZIP archives |

## Repository structure

```text
ARCH-BOARD/
├── backend/app/
│   ├── core/             # Security, dependencies, and Redis client
│   ├── models/           # SQLAlchemy models
│   ├── routes/           # Authentication and board APIs
│   ├── schemas/          # Pydantic request/response models
│   ├── templates/        # Boilerplate-generation templates
│   └── main.py           # FastAPI application
├── frontend/src/         # React application
├── frontend/test/        # Node test runner tests
├── tests/                # Python unit and integration tests
├── architecture.md       # Architecture notes
├── architecture-diagram.md
├── requirements.txt      # Python dependencies
├── userguide.md          # End-user guide
└── README.md
```

## Prerequisites

- Python 3.11 or newer.
- Node.js 18 or newer and npm.
- PostgreSQL running locally or an accessible PostgreSQL instance.
- Redis running locally or an accessible Redis instance.

## Quick start

### 1. Configure the backend

Create a `.env` file in the repository root. The backend loads this file automatically.

```env
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/archboard
JWT_SECRET_KEY=replace-with-a-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REDIS_HOST=127.0.0.1
CORS_ORIGINS=http://localhost:5173
```

`DATABASE_URL` and `JWT_SECRET_KEY` are required. `JWT_ALGORITHM` and `ACCESS_TOKEN_EXPIRE_MINUTES` have defaults. `CORS_ORIGINS` accepts a comma-separated list.

### 2. Install and run the backend

From the repository root:

```bash
python -m venv .venv
```

Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies and start the API:

```bash
pip install -r requirements.txt
cd backend
uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`; interactive API documentation is at `http://localhost:8000/docs`.

### 3. Install and run the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The Vite development server normally runs at `http://localhost:5173`.

For a different API host, create `frontend/.env` with:

```env
VITE_API_URL=http://localhost:8000
VITE_WS_URL=ws://localhost:8000
```

## Testing

Backend tests:

```bash
python -m unittest discover -s tests -p "test*.py"
```

Frontend tests:

```bash
cd frontend
npm test
```

Create a production frontend build with `npm run build` from `frontend/`.

## Additional documentation

- [User guide](./userguide.md) explains the board workflow and collaboration features.
- [Architecture notes](./architecture.md) describe the application design.
- [Architecture diagram](./architecture-diagram.md) documents the main service relationships.

## License

No license has been selected yet.
