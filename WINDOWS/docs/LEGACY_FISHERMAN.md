# New and Legacy Fisherman layouts

## Observed in Roblox on December 4, 2026

The Legacy menu uses centered text and four fixed vertical slots. The observed
pages were as follows.

| Page | Occupied slots | Choices |
| --- | --- | --- |
| Main | 1, 2, 3, 4 | Shop, Fishing Index, Job Stats, Nevermind |
| Shop | 1, 2, 4 | Buy Bait, Sell Fish, Nevermind |
| Bait | 1, 4 | Basic Bait, Back |
| Sale confirmation | 1, 4 | Confirm, Nevermind |

Craft displayed 10 Basic Bait for 1,000 in-game Money. One authorized purchase
reduced the balance from 338,314,552 to 338,313,552 and returned to the bait page.
Back returned directly to the main menu. A later visit to sale confirmation
was canceled with Nevermind, which closed the dialogue. The user authorized
an earlier sale, whose confirmation was clicked once. The intervening server
change prevents attributing a precise balance increase to that sale.

The NPC push still applies, as confirmed by the user and consistent with the
position/camera change after dismissal. Straight alignment remains necessary.
Some manually clicked menu actions required a second attempt after observing
the same source page again.

## Implementation

The shared engine uses the explicitly chosen layout. Legacy recognition measures
centered labels and their backing panel edges, deriving spacing from the first
and fourth slots. Empty middle slots are permitted. A visible panel with
unreadable text produces an uncertain observation, preventing its omission from
authorizing a shorter page or an approach movement. Runtime and the screenshot
checker use the same detector.

Routes keep the existing named actions and settled-page checks. Every Legacy
action requires a visible page witness. A dropped Back can be retried after
reconfirming the source. Exit recovery uses the bottom option and verifies
closure or return to the main menu. Positive evidence for the other layout
stops the run and asks the user to check the selection. A partially visible
or otherwise unfamiliar menu can still require recalibration.

The current NPC push handling, limited approach probes, Shift Lock verification,
and fish-only routing remain part of both layouts. Returning to historical
unconditional forward movement would accumulate alignment errors.

## Calibration storage

The flat configuration fields describe New. The selected layout is saved in
`ui_layout`; `calibrations.legacy` holds Legacy calibration only. Older flat
configs load as New and show the choice on the next calibration visit.

Legacy initially copies fishing calibration and an enabled, available fish
template once. Its NPC and Craft settings use layout defaults. All later edits
are separate. Rod, bait, selling, and cooldown settings are shared.

The optional files are `fish_template.png` and `fish_template_legacy.png`,
beside the selected config. Template edits stay in the editor draft until Save.
Handled save failures restore previous template bytes. A process or machine
failure between replacing the template and config is not a multi-file atomic
transaction.

The Linux launcher uses the same code with Linux's own config and asset root.
Both asset trees include the menu illustrations. New captures retained for
tests contain only the menu area, excluding names, inventory, and balances.

## Validation and limits

Legacy NPC references live under each platform's `assets/gui/calib/legacy/`.
The menu, bait, Shop, and Craft pictures were captured from the open Legacy
client and cropped to exclude chat, player lists, account balances, and the
desktop. The PNG exports contain only IHDR, IDAT, and IEND chunks, with no
embedded text, EXIF, location, or capture metadata.

Calibration uses these images for the Legacy menu, Craft detection, Craft
confirmation, quantity, Close, and optional Craft color sample. Both thumbnail
and Zoom reference resolve the same Legacy image. Rod, reel, bite, and charge
references use their existing files.

### Legacy catch card

The supplied Legacy catch screenshot now has its own `legacy/popup.png` in
both platform folders. The player name above the panel was excluded; exports
contain only image chunks and no embedded metadata. The New catch reference
is unchanged.

Select Legacy, capture a visible catch card, and calibrate **Catch-card text
area (Species + Weight)** around both complete white detail lines. Leave a
small blue margin; exclude the player name, NPC choices, and exposed water.
Existing saved regions are preserved and may need to be adjusted to include
both lines. A box that cuts off Weight is no longer sufficient.

Legacy detection checks two similarly sized, left-aligned white text lines
over blue backing within this region. It rejects a recognized NPC menu and
does not rely on blue coverage alone. It does not OCR the species or weight.
The optional **Catch-card panel (blue)** sample and magenta preview use this
Legacy backing mask. A sample cannot replace the required text structure.
New mode continues using its yellow-header detector and sample.

Screenshot replay covers the supplied card at 0.5x, 0.75x, 1x, 1.5x, and 2x,
clipped/missing lines, optional sampling, window offsets, and negative menu,
Craft, scenery, and New-card captures. This proves recognition of those images,
not every fish, language, lighting condition, or an end-to-end live catch.

The Learn guidance follows the user's confirmed first-row position, matching
Shop on the main dialogue. Its image is explicitly labeled as a position
example showing Shop; an actual Learn prompt has not been captured. Interact
continues to use the existing shared prompt example because the prompt was
not visible during this capture session. Original New-layout files are intact.

Regression coverage uses real cropped menus at native size and at 0.56x/1.5x
scale, with and without a pointer, plus empty, fading, and water backgrounds.
Simulated input tests exercise purchase, a dropped Back, sale confirmation,
wrong-layout rejection, obscured text, and absence of a Legacy fallback click.

Config tests cover older files, one-time copying, profile isolation, shared
settings, custom config paths, and a failed config replacement after a template
write. Real Tk tests cover profile choice, screenshot checks, resize, and
Save/Discard/Cancel. The existing desktop and Linux regressions also run.

Manual Roblox navigation and the authorized purchase demonstrate the observed
menu route. End-to-end autonomous Legacy catches and live Sober operation
remain unverified. Selecting Legacy enables the new text-and-panel check,
not the historical broad blue-coverage detector. Other languages and
device-specific rendering require further live coverage.
