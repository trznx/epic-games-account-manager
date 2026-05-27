# Frontend Structure

Current runtime files:
- `app.js`
- `audit-log.js`
- `styles.css`
- `index.html`

Planned migration rule:
- Keep `app.js` as the main orchestration file.
- Move new view-specific logic into `views/`.
- Move reusable UI helpers into `shared/`.
- Move feature-specific modal or flow logic into `features/`.
- Move new scoped styles into `styles/`.

Initial target layout:
- `views/accounts/`
- `views/settings/`
- `views/audit/`
- `features/security/`
- `features/transfer/`
- `shared/`
- `styles/`

This scaffold exists to keep future additions organized without forcing a large refactor now.
