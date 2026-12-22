# Twiggy Genie design system

The [shared stylesheet](../apps/web/app/globals.css) combines Tailwind 4 tokens and CSS variables. The identity uses a tilted soup mark, a warm canvas and an original SVG noodle bowl. Restaurant cards use a neutral utensils icon. No image represents a catalogue dish.

| Token family | Use |
|---|---|
| Canvas #FFF8F0, paper #FFFFFF, ink #242321 | Separate conversation, navigation and basket without heavy borders |
| Accent #AB390C, peach #FFE7D4, artwork #EB652B | Primary actions, highlights and brand marks. The darker action color improves white-text contrast. |
| Green #196644, warning #A42521, border #DED9D1 | Status, errors and separators. Always include text. |
| Geist Variable, Georgia | Locally bundled interface type and the italic landing phrase |
| 8 px base, 12–24 px spacing, 12–20 px radii | Flexible controls, panels and dialogs |
| 0 10px 32px #4A2C130A | Subtle elevation for panels and composer |
| 3 px #2875BF focus ring with 3 px offset | Keyboard focus |
| 160 ms | Control transitions, removed under reduced motion |

At 1200 px and above use the navigation rail, center and basket. Between 901 and 1199 px move the basket into a native dialog. At 900 px and below navigation also becomes a drawer. At 700 px and below stack filter fields and prompt buttons. The thread scrolls independently above the composer. Small screens reflow item controls and prices. The OS dark preference changes the palette without storing a user setting.

Use buttons for actions, links for navigation, details for optional disclosures, native selects for quantities, checkboxes for exclusions, progress for the server budget, and dialogs for destructive decisions. Busy states lock duplicate writes. Loading, empty, error and toast components use plain language. Transaction results must be backed by structured server state.
