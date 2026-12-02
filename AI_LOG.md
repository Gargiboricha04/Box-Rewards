# AI work log

These entries summarize the actual request and build checkpoints. The project was built with Codex under the user's Ponytail Ultra instruction.

| Interaction | What happened |
| --- | --- |
| Build from the attached assignment | Codex translated the brief into a customer claim and redemption flow, a factory dashboard, and the required repository files. |
| Choose evidence of purchase | The implementation uses random codes printed inside sealed packages. The owner sees the plain codes at issuance and the database keeps their digests. |
| Choose the stack | The workspace was empty and Flask was already available. Codex used Flask and SQLite with server-rendered forms and plain CSS. |
| Review the sign-in routes | **AI mistake 1.** The first version gave both routes the same endpoint. Reviewing the decorator order exposed that links intended for sign-in could resolve to registration. Codex gave registration its own endpoint and added a test for the landing redirect. |
| Review password rules | **AI mistake 2.** The first version accepted any owner password of at least 12 characters at startup, while sign-in rejected passwords longer than 128. Reviewing both checks together exposed the mismatch. Codex aligned startup validation with the sign-in limit. |
| Run two submissions at once | Codex used separate test clients against the same temporary SQLite database. The tests verify that simultaneous claims award one credit and simultaneous redemption attempts spend a single affordable balance once. |
| Review reward edits during checkout | Codex found that an old page could submit a reward after its price changed. It added a transaction-time check of the displayed name and cost and a regression test verifying that a stale offer leaves the balance intact. |
| Redesign the app and show it working in the README | The user asked for neo-brutalism and screenshots. Codex updated the templates and CSS, then ran the claim and collection flow through Chromium with an isolated demo database to capture the real customer and owner screens. |
