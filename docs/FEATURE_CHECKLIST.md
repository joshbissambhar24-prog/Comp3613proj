# UWI Connect enhanced feature acceptance checklist

- [ ] All original 52 tests still pass after applying the patch (exact baseline suite count may evolve).
- [ ] New feature tests pass; capture actual output and SHA.
- [ ] The browser UI consistently says **UWI Connect** and no public demo password list appears.
- [ ] Search/filter navigation and focus states are usable on desktop and mobile.
- [ ] Verified alumnus can view details of a published listing; unverified alumnus cannot.
- [ ] Verified alumnus can add/remove saved opportunity without duplicates.
- [ ] Alumni profile changes are user-scoped and properly HTML-escaped.
- [ ] Event RSVP accepts only published events and is idempotent; explain it is a demo feature.
- [ ] Admin rejection with reason saves the decision and notifies **only** the submitter.
- [ ] Empty legacy rejection still works for old callers (test compatibility), with no submitter notification.
- [ ] In-app notifications show unread counts, allow individual and all-read actions, enforce ownership and CSRF.
- [ ] Eligible admin can review verification queue; external domain cannot be approved.
- [ ] Manual approval visibly warns this is **not email ownership verification**.
- [ ] In `ENV=production` legacy header-identity API routes are blocked by the safety guard.
- [ ] Original two Observer events `listing.published` and `campaign.sent` still work via UI; cancellation creates no notification.
- [ ] New tables are present on a fresh DB; existing DB tables remain intact.
- [ ] Render deployment and browser testing are repeated on the correct merged SHA.
- [ ] New scope and limitations recorded honestly in Trello, report and exit interview.
