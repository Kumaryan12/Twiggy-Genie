# Accessibility verification

Chromium exercised 320, 375, 390, 768, 1024 and 1440 px layouts. Each run inspected the landing page, chat, navigation, basket, settings, catalogue, filters, review and timeline for horizontal overflow in the body and major scroll containers. Automated keyboard checks covered the first landing link and Escape returning focus to the mobile opener. Native dialogs constrain focus. Visible outlines, labelled settings fields, text status, button names, native quantity controls and a chat log support keyboard and assistive use. Errors use alerts and updates use status regions. Reduced-motion settings remove transitions and loading animation.

The initial mobile tests found that unmounting a dialog could leave focus on the body. Layout cleanup now closes the dialog and restores the opener where it still exists. Axe also flagged the visible basket count missing from its accessible name. That name now includes the count. The mobile search placeholder was shortened after inspecting the captures.

Axe via Playwright checked WCAG A and AA rules through 2.2 on the public landing and developer guide, then on Genie, expanded discovery filters, checkout and tracking at 390 and 1440 px. No violations were reported on the tested states in the final run. Lighthouse scored the landing page 100 for accessibility. These automated checks do not cover every user journey. Screen-reader testing on physical devices, zoom, forced colors, dark-mode contrast and comprehensive keyboard review remain open. No full WCAG conformance claim is made.

## Inspected screenshots

| Surface | Desktop | Mobile |
|---|---|---|
| Landing | [1440](screenshots/frontend/landing-1440.png) | [390](screenshots/frontend/landing-390.png) |
| Genie | [1440](screenshots/frontend/genie-1440.png) | [390](screenshots/frontend/genie-390.png) |
| Explore | [1440](screenshots/frontend/explore-1440.png) | [390](screenshots/frontend/explore-390.png) |
| Review | [1440](screenshots/frontend/approval-1440.png) | [390](screenshots/frontend/approval-390.png) |

Screenshots use public catalogue data and a fresh default demo shopper. No credentials, personal addresses, order references or private transcripts are included.
