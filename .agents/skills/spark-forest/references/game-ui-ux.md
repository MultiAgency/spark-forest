# Can the player see and act on the choice?

Start with a specific decision, such as whether to share a lesson while keeping an unfinished draft. Trace the [controls](../../../../web/src/controls.ts), [conversation](../../../../web/src/conversation.ts) and [layout](../../../../web/game.css). Use “Browser journeys” in the [playtest guide](playtest.md) for the running build.

## Inspect the first view

Capture the screen before scrolling, automation or help. Try a narrow phone viewport and desktop with a long permitted name or definition. Repeat with the keyboard open on a real phone when available. Record clipping, overlap, focus, wrapping and what remains reachable after rotation or zoom.

| Moment | What to verify |
| --- | --- |
| First visit | A newcomer meets the cover, then is asked once for an optional visitor name; the map explains how to join or create a shared place. Verify both names with a keyboard and after an invalid one. |
| Map lookup | Use the [arrival journey](../../../../test/arrival.ts). Check the painted home circle against the center of the SVG control. Repeat while a memory is visible and after resizing. Both labels should be readable and separate. Tap the painting itself, then test keyboard entry independently. |
| Draft and preview | Start a draft, preview a Chronicle spell and cancel. The proposal reads as a possibility. The draft survives and the campsite spends nothing. Edit or erase a borrowed preview, then choose **Back to draft**. Compare several spells in sequence, editing between previews. Check that each intermediate draft returns newest first, then the original. |
| Review and approval | Tab between the reply field and the buttons. Each takes one click. **Yes** does what the spirit's question says, and the question is its description. **No thanks** declines without remembering or spending anything. Check focus after dismissal and a single submission on repeat input. |
| Attempt and result | Compare success with an unavailable resource. Identify the actual change, any lesson shared and the next choice without relying on sound, color or motion. |
| Return | Let a notice expire, reload and look for the choice again. Compare a visible trace with what the Chronicle actually records. At 320 px wide, check that the greeting recalls a lasting change without pushing controls off-screen. Return after **Undo** or after the fire goes cold. The greeting should no longer mention the vanished trace. |

Repeat essential actions by touch and keyboard. Inspect accessible names, focus order and how the reply is announced. Test reduced motion and silence. Report assistive technology or device behavior only when exercised.

## Reading a lesson before sharing

Use “Two ways to keep a look” in the [playtest guide](playtest.md). Capture the first view at 320 × 568, 375 × 812 and 1440 × 900 before clicking or scrolling. The current woven reply names “moonlichen” and says it follows changes. The plain reply goes straight from the steps to “Shall I remember?”

- Check that the steps, any cue, the question and the share/cast explanation fit. Try a long name. Inspect the reply’s own scroll position and polite live region. A draft has no memory flower.
- Type “Edit” to recover the definition. Switch between woven and plain steps under the same name. Typing a correction disables **Yes** until the spirit reviews the new steps. **No thanks** stays available. Reload should restore editable words for fresh review.
- Type “Just remember it” to skip the trial, and “Yes, try it” to try it. Give the same replies when naming several recent steps. The spirit should remember them without repeating them.

## Interrupted and failed requests

- Preview a spell. Interrupt the request for a replacement preview from the Chronicle. The old reading should disappear and the draft return. Never leave **Cast** enabled for the old reading.
- Let a lesson edit fail. The correction should return as an editable draft. Erase it and check that **Yes** stays unavailable for the old definition. Approval requires a fresh review.

## With sound and motion on

- Share a spell, then cast it where it changes the campsite. Listen for the same melody with a short, soft ending on learning and a longer, louder ending on casting. Sharing and casting together should play it just once.
- Watch the embers darken as the fire cools. Listen for a lower, softer crackle. Reload with **Forest sounds** on. The setting should survive, with playback waiting for a tap, click or keypress. Mute and reload again to check for silence.

## When a scripted click passes

Playwright can scroll a hidden control into view. On the map at 320 × 568, **Preview** and **Enter** must be visible together without scrolling. In the transfer journey, check that someone can edit the borrowed words, see the new meaning and reply by typing. After a local change, check that “Undo” fits beside the fire status and vanishes on reload. Record visible, reachable and noticed separately. Only observation of a player establishes what they noticed.

Run `node --test test/conversation.test.ts test/campsite.test.ts` for state and rendering inputs. The visual study uses fixtures. Verify consequential feedback again in the actual interaction.
