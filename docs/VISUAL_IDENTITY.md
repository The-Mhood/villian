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

The home and project library should feel like entering a creative studio: editorial typography, purposeful negative space, tactile collage details and visual project covers. The workspace should keep media central and reveal tools contextually. Colour is a supporting hierarchy; it must not replace clear interaction design or working backend functionality.

## Current implementation notes

The shared CSS tokens and primary workspace/library accents now follow this hierarchy. Existing local API contracts remain the source of project data and operations. Social account connections, publishing and performance analytics remain outside the current local-first release unless their backend capabilities are implemented.
