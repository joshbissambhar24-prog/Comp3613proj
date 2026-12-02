# Suggested release process

Because the COMP3613 project is at closeout and the official printed deadline was 30 Nov 2026, **freeze a working baseline before releasing enhancements**.

1. Verify the latest submitted/report/video SHA. Keep an untouched baseline branch or tag; only use a genuine release tag that reflects actual Git history.
2. Develop the proposed changes on a NEW feature branch. The installer rejects a dirty repository and refuses `main`.
3. Run `python -m pytest -q tests` and feature tests. Resolve any failures; do not accept a claim that tests pass until actual output is observed.
4. Test new workflows in a fresh temporary database, then run a separate **data preservation** check with the existing database.
5. Assign a real Trello owner, link code changes, attach actual screenshots and testing output. Another teammate reviews the PR.
6. Merge only after independent review, and confirm Render deployed the same commit. A green deployment is not a substitute for UI tests.
7. Test correct roles (admin, verified alumnus, unverified alumnus), negative cases and back navigation.
8. Update the demonstration script and screenshots if the UI changes. Do not reuse screenshots from a different code version as current evidence.
9. Keep deployment and email-verification limitations prominent until actual configured infrastructure is verified.

**Rollback:** revert the newly merged PR and redeploy the previous known-good commit if critical UI breaks. Because the new DB tables are additive, the software can ignore them after rollback; do not drop tables or delete test data without a backup/explicit approval.
