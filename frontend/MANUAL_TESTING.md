# Twiggy Genie manual acceptance guide

For the comprehensive first-time walkthrough, exact clicks, example inputs and expected results, use [PROJECT_MANUAL_TESTING_GUIDE.md](../PROJECT_MANUAL_TESTING_GUIDE.md). This file remains a shorter acceptance checklist.

Browser testing is deferred by the user. Every check below is pending until performed manually. Orders and delivery are simulated; no payment is taken and no food is dispatched.

## Start locally

Start the seeded backend using [its setup guide](../backend/README.md). In `frontend`, run `npm ci`, then `npm run dev`. Open `http://localhost:5173`. Keep `VITE_API_BASE_URL=http://localhost:8000` and use localhost for both services. Localhost is treated specially for secure cookies; verify actual cookie behavior in your browser. Use HTTPS and an exact allowed origin for hosted use.

Use a separate test account. Do not share connection keys, cookies, invitation credentials or order confirmations in screenshots or bug reports.

## Devices and accessibility

Check laptop widths of 1280 and 1440 pixels, and phone widths of 320, 375 and 430 pixels. Also try landscape, a short window, 200% zoom, large system text and an open phone keyboard. Confirm there is no horizontal page overflow, clipped text or unreachable order button. Check the bottom navigation, cart access, menu filters, dialogs, chat composer and order receipt.

Use Tab, Shift+Tab, Enter, Space and Escape without a mouse. Follow the skip link; verify visible focus, new-page focus, dialog focus trapping and focus after dismissal. A screen reader should identify fields, buttons, errors, conversation messages and order updates. Verify text contrast and forced-colour mode. Test reduced motion and both animation controls.

## Landing and media

1. Open `/` while signed out. Verify burger assembly, floating layers and sauce transitions while scrolling down and back up.
2. Follow the complete pasta pour and the three opening boxes. The packaging should have no Noccio wordmark. These visuals are inspiration, not purchasable pasta listings.
3. Choose each food-showcase button and verify its motion and still fallback. Check the apple-to-pie transition.
4. Pause animation, enable it again, change reduced-motion settings and use a data-saving connection. Content and ordering links must remain usable.
5. Scroll quickly, change device orientation and switch tabs. Check that the page stays responsive and the scenes do not flash blank frames. Test on browsers with and without WebCodecs.
6. Choose a cuisine and confirm it survives sign-in. Type a craving on the landing page, open Genie and confirm the draft is retained. Verify all navigation and section anchors.

## Accounts and preferences

Sign up, log out, log in, reload and restore the session. Try an invalid password, an expired session and a temporarily unavailable backend. Save city, diet, known and free-text allergies, usual budget and delivery address. Request location, deny it, try again and clear it. Verify one account never shows another account's cart, history or chat after switching accounts.

## Discovery, cart and order confirmation

Search for restaurants and dishes, apply filters, paginate, open a menu and return. Check blocked dishes and unknown-allergy notices. Add items, change quantities, remove items and explicitly approve replacing a cart from another restaurant. Set whole-order limits, then explicitly remove a limit to relax it.

Preview an order and check items, fees, taxes, total, address, delivery estimate and preference checks. Test an unknown-allergy acknowledgement, an expired review and a changed cart. For an order above the configured threshold, require the separate exact-total acknowledgement. Double-click confirmation and test a lost response; reconcile with recent orders before retrying. Verify a single saved order results.

## Genie and voice

Have a multi-turn conversation, change quantities and spice, choose an alternative and review an order. Expand the plain-language progress details. Test Stop, New chat, interrupted streaming and reconnecting. A failed provider request must leave the normal menu/cart flow usable.

Allow and deny microphone access. Record English, Hindi and Hinglish, stop recording, edit the transcript, discard it and send it. Backgrounding the page should stop recording. Check the duration limit and unsupported-browser message. Enable and disable spoken replies. Voice must not bypass the separate high-total confirmation action.

## Orders and groups

Open receipts from history, reload a direct receipt URL, follow simulated status changes and reconnect after going offline. Cancel only when allowed. Reorder a usual and review current prices and restrictions before confirming.

Create a group from a menu, copy its invitation and join as a guest in a second browser profile. Test guest diets, shared items, conflicts after joining, host removal of items, lock/unlock, leaving and expired access. Preview the per-person split and confirm from the host account. Only the host should control checkout.

## Assistant connections and approvals

Create a labelled connection key, copy it, connect a compatible assistant and revoke it. A new secret is shown once. Enable order approvals, create a request from that assistant, review the receipt, then approve or reject it. Test expiry and separate high-total acknowledgement. Keep technical setup details behind “How to connect”.

OAuth is optional and disabled locally unless configured. When enabling it, register the client and exact callback first. Check sign-in consent, rejection, expiry and the displayed return destination. Confirm that unrelated return URLs are rejected.

## Record results

For each issue, record the route, device/browser, steps, expected result and actual result. Attach a screenshot or recording with secrets removed. Include whether the account was signed in, the network was interrupted, or reduced motion was enabled. Mark a check passed only after observing it.

Hosting checks, real deployed cookies/CORS, direct-route refresh, hosted MCP clients and final live evaluations remain separate deployment acceptance work.
