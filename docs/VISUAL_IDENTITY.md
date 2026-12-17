# Villian visual identity

## Brand hierarchy

Villian uses a **black-to-crimson primary identity** with **Jade Dream as a supplementary colour family**. Black remains the dominant canvas. Crimson carries the brand personality and the most important actions; jade is reserved for supporting intelligence, processing and reassuring status.

The palette is inspired by the expressive black, burgundy and red-magenta range associated with contemporary social-media visual culture. It does not reproduce Instagram's logo or interface.

## Core tokens

| Token | Hex | Role |
|---|---|---|
| Ink 950 | `#080808` | Main application background |
| Ink 900 | `#100B0E` | Secondary dark surface |
| Ink 850 | `#171014` | Raised surface |
| Ink 800 | `#211219` | Elevated surface |
| Wine | `#6F1738` | Deep crimson transition |
| Brand crimson | `#E1306C` | Primary accent and CTA |
| Crimson bright | `#F04B80` | Hover and emphasis |
| Crimson soft | `#B92B59` | Secondary brand emphasis |
| Jade deep | `#0C382F` | Deep supplementary tone |
| Jade | `#12634B` | Supporting accent |
| Jade bright | `#20A879` | Processing and secondary action |
| Jade light | `#43C995` | Ready, local and success indicators |
| Paper | `#F3F1ED` | Primary text |
| Warm muted | `#A39C99` | Supporting text |

## Usage rules

- Keep black and near-black surfaces dominant. Avoid broad grey or bright panels.
- Use crimson for the primary brand moments: main calls to action, active navigation, selected modes, focus treatments and important editorial accents.
- Use black-to-wine-to-crimson gradients sparingly on high-value actions and selected brand compositions. Do not turn every component into a gradient.
- Use Jade Dream for supporting product intelligence: analysis, generation/processing states, local availability, successful completion and selected blueprint details.
- Do not use jade as the default primary CTA colour. Do not use fluorescent lime or yellow-green.
- Keep text warm-white and secondary text warm-muted for a softer editorial contrast.
- Preserve visible keyboard focus and honour `prefers-reduced-motion`.
- Use crimson and jade together as distinct semantic roles, not competing decorative colours.

## Product expression

The home is a **working studio surface, not an editorial or marketing article**. Put creation and import actions first. Use a compact application rail, a clear project-start action, a visible media drop target, recent work and a visual project grid. Keep copy short and functional. Use actual project media as artwork wherever it exists; do not add stock imagery just to decorate empty space.

The workspace should behave like creative software. Keep the project identity compact, give users focused workflow destinations, and make the source or rendered media the visual centre. Reveal tools in the context of the task rather than displaying every control at once. Photo and video should feel like distinct working modes within one product.

The visual character can be expressive and tactile, but the interaction hierarchy must remain practical: create, import, choose, preview, edit, restore. Colour supports that hierarchy; it does not replace clear interaction design or working backend functionality.

## Current implementation notes

The home uses an action-led project start flow with real local project creation, media import/drop, recent projects, filtering and visual project previews. The editor is organised into Prepare, Edit, Timeline, Generate and Agent stages. These stages reuse the existing API-backed workflows. Existing local API contracts remain the source of project data and operations. Social account connections, publishing and performance analytics remain outside the current local-first release unless their backend capabilities are implemented.
