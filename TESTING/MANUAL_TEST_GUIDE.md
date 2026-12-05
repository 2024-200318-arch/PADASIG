# Manual QA and user acceptance

Use a disposable staging environment with fictional accounts and documents. Record date, tester, browser and OS version, viewport, build, case ID, outcome, and evidence filename. Keep provider credentials out of test records.

| Case | Steps | Expected result | Actual result | Evidence |
|---|---|---|---|---|
| M-01 Real phone | On Android Chrome and iOS Safari, sign in, open each mobile navigation destination, rotate the phone, and open the on-screen keyboard in search and profile. | Navigation remains operable, the current page stays clear, and the keyboard obscures no required action. | | |
| M-02 Other browsers | Repeat login, dashboard, protected document opening, modal Escape, and logout in Firefox, Safari, and Edge. Press Back after logout. | Logged-out content stays inaccessible and the login form accepts the next session. | | |
| M-03 Text and localization | Save minimum and maximum text sizes in English and Filipino. Toggle themes, leave and return, then sign out and back in. Record unlocalized labels and clipping. | Preferences follow the documented persistence rules and labels and controls remain readable. | | |
| M-04 Assistive technology | Use NVDA with Firefox or VoiceOver with Safari. Tab through the sign-in form, settings, and an announcement dialog. Open and close each dialog using the keyboard. | Controls have meaningful names, focus is visible, modal focus stays inside, and closing restores focus. | | |
| M-05 SMTP | In staging with an email sink, import one synthetic row. Run the invitation worker. Open the link, complete activation, then replay it and test an expired link. | Exactly one account activates. Replayed and expired links are rejected. | | |
| M-06 Live SMS | In separately authorized staging, use one consenting team-owned test number. Preview recipients, check the count is one, confirm live mode and publish, run the send and sync jobs, then compare the device receipt and recorded status. Return staging to simulation. | One test message and one corresponding provider record are observed. | | |
| M-07 OSCA files | Try a header-only file, invalid UTF-8, a file over the configured limit, and a valid CSV replacement. Toggle senior-visible PDF and check both sessions. | Invalid files return clear feedback without changes. Replacement matches the approved list and PDF visibility follows the toggle. | | |
| M-08 Production-like load | Seed a representative fictional history and add large posters. Measure cold and warm page loads and database queries over several runs. | Report distributions and growth with record volume against the group's agreed budget. | | |
| M-09 Rendering | In staging enter benign markup-like display text in title, body, name and address, then inspect the rendered output. Exercise searches with punctuation and upload a filename containing path separators. | Display text stays inert, search remains bounded to matching records, and storage uses the permitted location. | | |
| M-10 Mobile visual review | At 375, 768 and 1280 px inspect drawer/sidebar, visible navigation, wizard footer, menu at the final row and poster cards. | Controls remain visible, usable and free from overlap. | | |

## Moderated study

Recruit consenting senior volunteers and OSCA staff. Assign fictional credentials and records. A moderator records task completion, time, assistance, errors, and comments. Participants may stop at any point. Aggregate responses by role and omit names. Ask seniors to sign in, find a payout, identify their inclusion and proxy requirements, change text size, and sign out. Ask staff to review and publish a fictional advisory in simulation, validate a CSV, and locate an audit event. Record observations before collecting the questionnaire.

| Participant code | Role | Task | Completed | Time | Assistance | Notes |
|---|---|---|---|---|---|---|
| | | | | | | |

Rate each System Usability Scale prompt from 1 (strongly disagree) to 5 (strongly agree).

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

Subtract 1 from odd-item responses, subtract even-item responses from 5, then multiply the sum by 2.5. Report scores by role after collecting responses.

| Participant code | Q1 | Q2 | Q3 | Q4 | Q5 | Q6 | Q7 | Q8 | Q9 | Q10 | SUS score |
|---|---|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | | | |
