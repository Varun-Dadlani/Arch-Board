# ARCH-BOARD User Guide

This guide explains how to use ARCH-BOARD to create architecture boards, collaborate with teammates, and generate project boilerplate.

## 1. Open ARCH-BOARD

Start the backend and frontend using [README.md](./README.md), then open the Vite URL in a browser, usually `http://localhost:5173`.

## 2. Create an account

1. Select **Register**.
2. Enter a username, email address, and password.
3. Submit the form.
4. Log in with the new email address and password.

After login, the board list is shown. Your access token is used for API calls and WebSocket authentication.

## 3. Create and manage boards

1. Select **New board** and enter a board name.
2. Open the board from the board list.
3. Use the board controls to save or delete it.

Only the board owner can delete a board. Owners and editors can change its name and document. Viewers can open and inspect a board but cannot edit it.

When a board is deleted, it disappears from the board selector immediately.

## 4. Design an architecture

1. Drag a component from the technology catalog onto the canvas.
2. Move components to arrange the architecture.
3. Connect components with edges to describe communication or dependencies.
4. Select a component or edge to edit or remove it.
5. Use the canvas controls to zoom, pan, and fit the diagram.

Available technologies include React, Angular, Vue, FastAPI, Django, Express, Spring Boot, PostgreSQL, MySQL, MongoDB, Redis, RabbitMQ, and object storage.

The document is synchronized live for connected collaborators. The server accepts item-level changes where possible and reports a conflict when two users change the same item incompatibly.

## 5. Save and recover drafts

Live edits are sent to the server as they are made. The latest accepted live document is stored in PostgreSQL, while an edit that is still waiting to be sent is kept in browser `sessionStorage`.

Use **Save** when you want to update the explicitly saved board version used by exports and viewers. Saves include the board revision; a stale save is rejected instead of overwriting newer work.

If a browser draft has a different board revision from the server, ARCH-BOARD does not apply it automatically. Review the current board before making the edit again.

## 6. Collaborate in real time

1. Open the board's member-management controls.
2. Add a registered user by email.
3. Assign the appropriate role: owner, editor, or viewer.
4. Share the board with the user.

Connected users appear through presence indicators. Multiple tabs for the same user count as one presence entry. Presence expires automatically if a worker or browser connection disappears.

Use the board chat panel to send messages to members. The latest 100 messages are loaded when chat opens, and new messages are delivered in real time.

## 7. Model application data

Open the data-model editor from the board interface to define entity names, fields, field types, and selected create/read/update/delete operations. The data model is included in the architecture document and is used by supported code generators.

## 8. Generate boilerplate

1. Place the technologies you want on the canvas.
2. Configure entities in the data-model editor if the generated project needs CRUD code.
3. Select **Generate** or **Code generation**.
4. Review the generation plan, diagnostics, and file preview.
5. Download the generated ZIP archive.

Supported backend-specific CRUD output includes:

| Backend | Generated persistence and API style |
| --- | --- |
| FastAPI | SQLAlchemy and Pydantic models with CRUD routes |
| Django | Django ORM models and application structure |
| Express | Sequelize models and CRUD routes |
| Spring Boot | Spring Data JPA models and CRUD routes |

SQLite, H2, PostgreSQL, and MySQL may be selected depending on the backend generator. MongoDB can be represented in the architecture, but generated CRUD persistence is not currently supported for MongoDB.

## 9. Change the interface

Use the theme control to switch between light and dark mode. Canvas settings also provide controls for navigation and edge animation.

## 10. Troubleshooting

### The page cannot connect to the API

- Confirm that Uvicorn is running on port 8000.
- Check `VITE_API_URL` and `VITE_WS_URL` in `frontend/.env`.
- Confirm that the frontend origin is included in `CORS_ORIGINS`.

### The backend fails during startup

- Confirm that PostgreSQL is running and `DATABASE_URL` is valid.
- Confirm that `JWT_SECRET_KEY` is set in the root `.env` file.
- The backend creates or updates required tables when the application starts.

### Real-time updates do not arrive

- Confirm that Redis is running and `REDIS_HOST` points to it.
- Check that the WebSocket URL uses `ws://` for local development or `wss://` behind HTTPS.
- Reload the board after restoring the backend and Redis services.

### A save is rejected as stale

Another user or browser tab saved a newer revision. Reload the board, review the latest document, and apply your intended changes to that version.
