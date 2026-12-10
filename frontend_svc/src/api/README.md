# api

`client.js` is the only module that talks to the API. It adds the bearer token, turns the error envelope
(`{error: {code, message, request_id}}`) into an `ApiError`, and supports JSON, multipart upload and file download.
All paths start with `/api/<container>/v1`; Vite routes each prefix to its container (see `vite.config.js`).
