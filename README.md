<div align="center">

<img src="event_hive/public/images/eventhive-logo.svg" width="72" alt="EventHive logo">

# EventHive

**Events, conferences and ticketing for Frappe**

Public Event Pages · Online Checkout · Ticket Types and Codes · Waitlists · QR Tickets and Badges · Check-in · Agenda Builder · Call for Papers · Sponsors and Exhibitor Leads

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-optional-2F9E44)
![Payments](https://img.shields.io/badge/Frappe%20Payments-optional-7C3AED)
![Socket.io](https://img.shields.io/badge/Realtime-Socket.io-010101?logo=socketdotio&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

EventHive runs an event from the first announcement to the last feedback form:
- **Every published event gets its own page** at `/events/<name>`: the agenda by day, speakers, sponsors tier by tier, an OpenStreetMap map of the venue, and the tickets with live availability. All events are listed at `/events`, and two blocks for Frappe's web page builder put upcoming events or a countdown on any page.
- **Ticket types** (Early Bird, Standard, VIP, Student...) have their own price, number available, sale dates, limits per order and valid days for day passes. A ticket type can be hidden until an **access code** reveals it, or wait for an organiser's approval. **Discount codes** take a percentage or an amount off, can require a group size and can be limited to a number of uses.
- **Checkout** asks for each attendee's name and the event's own registration questions. Buyers pay online through any gateway of the **Frappe Payments** app (Stripe, Razorpay, PayPal, Braintree...) or reserve and pay by bank transfer. Unpaid tickets are held for a while and then go back on sale. Tickets never oversell, even when two buyers click at the same moment.
- **Sold out?** Buyers join the **waitlist**. When tickets come back, the next people in line get an email with a time-limited link that keeps the tickets aside for them.
- **Every ticket has its own QR code** and a code with a check character, so typos are caught at the door. Buyers manage their booking from a secret link: pay, download the tickets, add the event to their calendar, cancel under the event's **refund policy**, or **pass a ticket on** to someone else (which gives it a new code).
- **At the door**, the **Check-in** page works with a USB scanner, the phone camera or a name search. It turns green or red with the reason, prints badges on demand, sells walk-in tickets and scans workshop doors. Counters update live across all gates.
- **The Agenda Builder** is a drag-and-drop grid of rooms and time slots. A room can't be double-booked, and a speaker booked in two places at once is flagged. Attendees book **workshop seats** from their ticket page, with a waitlist when a workshop is full.
- **Speakers submit talks** at `/call-for-papers`. Reviewers score them blind, without seeing each other's scores. A weighted ranking stops one enthusiastic review from topping the list, and accepted talks become sessions.
- **Sponsorship packages** have limited slots, a benefits checklist, a booth and free passes. Confirmed sponsors appear on the event page. Their booth staff scan attendee badges at `/exhibitor` to collect leads.
- **After the event**: feedback (star rating and Net Promoter Score, per-session ratings) and **certificates of attendance** with a public verification link.

It runs on **plain Frappe**. With the **Payments** app installed, buyers pay online. With **ERPNext** installed, ticket and sponsorship payments can be posted as draft **Journal Entries**.

## Table of contents

- [Features](#features)
- [How a booking flows](#how-a-booking-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Tickets that never oversell](#tickets-that-never-oversell)
- [Prices, discount and access codes](#prices-discount-and-access-codes)
- [Online payments](#online-payments)
- [Cancellations, refunds and transfers](#cancellations-refunds-and-transfers)
- [Ticket codes and check-in](#ticket-codes-and-check-in)
- [The agenda](#the-agenda)
- [Call for papers](#call-for-papers)
- [Sponsors and exhibitors](#sponsors-and-exhibitors)
- [Website pages](#website-pages)
- [Roles and permissions](#roles-and-permissions)
- [Reports, screens and dashboard](#reports-screens-and-dashboard)
- [Automation](#automation)
- [ERPNext integration (optional)](#erpnext-integration-optional)
- [API](#api)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)

## Features

### Events and tickets
- Events: conference, summit, workshop, meetup, webinar, festival and more, in person, online or hybrid, over one or several days
- A venue with rooms, an online joining link that only ticket holders see, a banner, a summary and a description
- Total capacity, registration opening and closing times, a pause button for sales, and the most tickets one order may hold
- Ticket types: paid, free or complimentary (never sold, issued to speakers, sponsors and staff), each with its own quantity, sale dates, least and most per order, valid days, visibility (public, hidden behind a code, organisers only), approval, workshop access and badge label and colour
- Registration questions (short or long text, choice, yes/no, number, date) asked once per booking or for every attendee, with answers shown in the Attendee List report, and on badges where wanted (e.g. pronouns)
- Budget lines and expenses, compared in the Event Profit and Loss report
- **Copy to a New Edition**: next year's event with its ticket types, questions, team, budget, sponsorship packages and booths, every date moved by the same amount

### Checkout and bookings
- A ticket selector on the event page with live availability ("only 5 left"), sold-out states and an access code box
- A checkout page with one form per attendee, the event's questions, a live price summary, the discount code, the payment choice and consent to the terms
- Online payment through Frappe Payments gateways, or pay later by bank transfer with the organiser's instructions
- Organisers book from the desk too (paying at the desk, or sending bank details), and sell walk-in tickets at the door
- Unpaid bookings hold their tickets: minutes when paying online, days for a bank transfer. Then they expire and the tickets go back on sale
- Bookings that need approval (student tickets...) wait for an organiser, then move on to payment

### Waitlist, cancellations and transfers
- A waitlist when an event or ticket type sells out, with offers sent in the order people joined. Someone whose request doesn't fit what came back is skipped, so the people behind them still get a chance
- Cancellation by the buyer, the organiser or for the whole event, with refunds worked out from the event's policy and left as draft refunds for the finance team
- A single ticket can be cancelled, or passed on to someone else: it gets a new code and key, and the old printout stops working

### Check-in and badges
- One QR code per ticket: on the e-ticket, the badge and the attendee's ticket page
- A check-in page with scanner, camera and name search, re-entry rules, day passes, an opening time, a big green or red verdict with a beep, badge printing, walk-in sales and undo
- Workshop doors: scanning at a session checks the attendee has a seat
- Every scan is logged, refused ones too, with the gate, method and who scanned
- Badges sized A6, 4 x 3 in or 4 x 6 in, with name, company, job title, the answers marked for the badge, a QR code and a coloured band

### Programme
- Sessions with type, track, level, room, speakers (speaker, moderator, panelist...), seats and materials (slides, recording)
- The Agenda Builder page and a calendar view of sessions, both with drag and drop
- Workshop seat booking with a waitlist and a clash check across the attendee's seats
- Speaker profiles with bio, photo, links, travel needs and their average rating
- Call for papers with blind, independent reviews, a weighted ranking and accept / reserve list / decline decisions emailed to the speaker

### Sponsors and exhibitors
- Sponsorship packages (Platinum, Gold...) with price, slots, free passes, a booth, logo size and benefits
- Sponsorships from prospect to confirmed, with tax, discount, invoice, payments and a benefits checklist
- Booths assigned to one sponsor at a time, available / reserved / taken
- Sponsor logos on the event page by tier
- Exhibitor lead capture at `/exhibitor`: scan a badge (with the phone's camera where the browser supports it), rate the lead hot, warm or cold, add notes, and download a CSV

### After the event
- Feedback requests a few hours after the end: star rating, Net Promoter Score, comments, and ratings for the sessions attended
- Certificates of attendance (with learning hours, CPD or CPE) for checked-in attendees, emailed and downloadable, with a verification link and QR code
- Ratings flow into sessions, speakers and the event

## How a booking flows

```
 Event page ── tickets + code ──► Checkout ──► Hive Registration (Draft)
                                                     │  place()
                     ┌───────────────────────────────┼────────────────────────────────┐
                     ▼                               ▼                                ▼
            Pending Approval                 Pending Payment                     free order
          (approve / turn down)       online: gateway checkout, held for minutes        │
                     │                bank transfer: held for days                      │
                     └──────────────► payment recorded (desk, or the gateway calls ─────┤
                                      on_payment_authorized)                            ▼
                                                                                    Confirmed
                         hold runs out ──► Expired ──► tickets go to the waitlist       │
                                                                     one Hive Ticket per row (QR code + key)
                                                                                        │
                       cancel ──► refund under the policy (draft) ◄── pass on ── check-in ── feedback ── certificate
```

## Modules and DocTypes

| Module | DocTypes |
|---|---|
| **Hive Setup** | EventHive Settings, Hive Venue, Hive Room, Hive Track, Hive Payment Mode |
| **Hive Events** | Hive Event, Hive Ticket Type, Hive Discount Code, Hive Announcement, Hive Event Expense (+ Hive Event Question, Hive Event Team Member, Hive Event Budget Line, Hive Ticket Type Day, Hive Discount Code Ticket Type) |
| **Hive Ticketing** | Hive Registration, Hive Attendee, Hive Ticket, Hive Payment, Hive Waitlist Entry, Hive Check In (+ Hive Registration Line) |
| **Hive Program** | Hive Speaker, Hive Session, Hive Talk Proposal, Hive Session Booking, Hive Feedback (+ Hive Session Speaker, Hive Proposal Review, Hive Feedback Session) |
| **Hive Partners** | Hive Sponsor, Hive Sponsorship Package, Hive Sponsorship, Hive Booth, Hive Lead (+ Hive Sponsor User, Hive Package Benefit, Hive Sponsorship Benefit) |

That is 38 DocTypes, plus 3 desk pages, 2 calendar views, 10 script reports, 8 number cards, 4 dashboard charts, 7 print formats, the event page and 6 website pages, 2 web page builder blocks, 11 email templates and a workspace. Every name starts with "Hive": Frappe itself has an `Event` DocType, and other event apps use names like `Event Ticket`.

## Installation

Use the branch that matches your bench:

| Branch | Frappe | ERPNext (optional) | Python |
|---|---|---|---|
| [`version-16`](https://github.com/usama425/EventHive/tree/version-16) | v16 | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/EventHive/tree/version-15) | v15 | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/EventHive/tree/version-14) | v14 | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench

# get the app (the branch must match your Frappe version)
bench get-app https://github.com/usama425/EventHive --branch version-16

# install on any site (ERPNext and Payments are optional)
bench --site your-site.local install-app event_hive
bench build --app event_hive
bench --site your-site.local migrate

# optional: online payments
bench get-app payments --branch version-16
bench --site your-site.local install-app payments
```

Requirements:
- Frappe v14, v15 or v16, with the socket.io server and the scheduler running (both part of every standard bench)
- Optional: the Frappe **Payments** app for online payment, and **ERPNext** v14, v15 or v16 for accounting
- No extra Python packages. QR codes use PyQRCode, which ships with Frappe, and PDFs use Frappe's own PDF generator

On install, EventHive creates:
- **Roles**: Hive Manager, Hive Organizer, Hive Check-in Staff, Hive Reviewer, Hive Finance, and the website roles Hive Attendee, Hive Speaker and Hive Exhibitor
- **5 payment modes**: Cash, Card, Bank Transfer, Online and Cheque (all but Cash need a reference)
- **6 tracks**: Keynotes, Engineering, Product and Design, Data and AI, Business, Community
- **EventHive Settings** with sensible defaults:
  - online holds of 20 minutes, 10 tickets per order, bank transfers held for 3 days
  - full refunds until 14 days before an event and 50% until 3 days before
  - reminders 7 and 1 days before, feedback requests 2 hours after the end, and certificates
  - re-entry allowed, with check-in opening 2 hours before the start
  - blind review with 2 reviews per proposal, and waitlist offers open for 24 hours
- the two web page builder blocks, **Hive Upcoming Events** and **Hive Featured Event**, ready to drop into any Web Page

## Getting started

1. Open **EventHive** from the apps screen (the sidebar on v14), or go to `/desk/eventhive`.
2. To try everything at once, open **EventHive Settings** and click **Load Sample Data**. It builds three made-up events through the real booking, payment, sponsorship and proposal flows, without sending emails:
   - **Lakeside Developer Summit 2025**: two days that are over, with 37 bookings, card and bank payments, a refunded cancellation, check-ins (with no-shows, re-entries and a refused scan), workshop attendance, feedback, three sponsors and expenses against the budget
   - **Lakeside Developer Summit 2026**, 45 days away and on sale:
     - eight ticket types: early birds sold before the deadline, Standard, VIP, Student with approval, a sold-out workshop day pass with three people on its waitlist, a hidden Community Partner ticket unlocked by `COMMUNITY`, and complimentary sponsor and speaker passes
     - discount codes `EARLY10` and `TEAM5` (15% off for five or more)
     - an agenda of 14 sessions across four rooms (plus one still waiting for a slot), with booked workshop seats
     - a call for papers with five reviewed proposals, the best one accepted
     - five sponsors (four confirmed, one with a proposal sent) with booths, payments and free passes
     - a draft announcement
   - **Data Meetup: Forecasting in Practice**: a free online evening with 18 bookings
   - logins for two reviewers (`rina.reviewer@example.com`, `omar.reviewer@example.com`), door staff (`door.staff@example.com`) and a sponsor's booth staff (`booth@northbeamcloud.example.com`). Set a password from the User form to try them
3. For your own event:
   - set your organisation, logo, tax, bank transfer instructions and refund defaults in the settings
   - add the **Venue** and its **Rooms**
   - create the **Event**, its **Ticket Types** (and codes), add your team, then click **Publish**
4. Build the programme in the **Agenda Builder**, open the call for papers, and sell sponsorships from the event's **Create** menu.
5. On the day, open **Check-in** on each gate's laptop, tablet or phone, and watch the **Event Hub**.

## Tickets that never oversell

Availability is always counted again from the records, never kept as a counter that could drift:

- **sold** = valid tickets of the ticket type
- **held** = rows of bookings waiting for payment or approval (until their hold runs out), plus tickets offered to the waitlist (until the offer runs out)
- **left** = quantity − sold − held, and no more than the event's own capacity allows

Every change to an event's stock (booking, confirming, cancelling, expiring, offering) first takes a row lock on the event (`SELECT ... FOR UPDATE`). Orders for the same event therefore queue up, and the counts use locking reads, which see what other orders have just committed. Two buyers can't both get the last ticket. The figures shown on ticket types and events are written back after each change, and re-counted every night.

## Prices, discount and access codes

The pricing is a pure function (`calculations.price_order`), so it is fully tested:

- each row is one ticket at its type's price (free and complimentary tickets cost nothing)
- a **percentage** or **amount per ticket** code applies to the ticket types it lists (or all), to the **most expensive** eligible tickets first, as many as the code has uses left. An amount never takes a ticket below zero
- a code can require a **minimum number** of eligible tickets (group discounts), expire, or be limited to a number of uses. Uses are counted from confirmed and pending bookings, and the code is locked while a booking is placed
- an **Unlock Only** code gives no discount: it reveals hidden ticket types on the event page
- **tax** is added on top, or taken out of prices that include it (EventHive Settings)
- prices are fixed when a booking is placed: a later price change does not touch it

## Online payments

EventHive uses the same contract as the Payments app's own Web Forms, so any gateway it supports works:

1. With **Take Payments Online** ticked and a **Payment Gateway** named in the settings, the checkout asks the gateway's controller for a checkout URL (`get_payment_url`) for the booking's outstanding amount. The booking holds its tickets meanwhile.
2. When the buyer has paid, the gateway calls `on_payment_authorized` on the booking. EventHive reads the amount from the gateway's own **Integration Request** log (not from the browser), records a submitted Hive Payment and confirms the booking. The tickets are emailed from a background job, and the buyer lands on their booking page.
3. The same Integration Request is never recorded twice. If the money arrives after the hold has expired, the booking is confirmed when its tickets are still free. Otherwise it is cancelled with a refund owed, and finance is notified.

Without the Payments app (or with online payment off), buyers reserve and pay by bank transfer, and staff record the payment, which confirms the booking.

## Cancellations, refunds and transfers

| Cancelled... | Refund |
|---|---|
| at least *full refund days* before the start | everything paid |
| at least *partial refund days* before | the partial refund percentage |
| later, or once the event has started | nothing |

Each event has its own policy (copied from the settings when it is created). A processing fee per ticket can be kept on every refund. Buyers can cancel online until the event starts, unless a ticket has already been used. Organisers can also refund everything or nothing. The refund is created as a **draft Hive Payment** for the finance team to pay back and submit, and the tickets go back on sale and to the waitlist.

**Passing a ticket on** (from the booking page or the desk, until a cut-off before the event) gives the ticket a new code and secret key and the new holder's name. The new holder gets the ticket by email, and the previous holder is told.

## Ticket codes and check-in

Ticket codes look like `EH-7KQ2-M9X1`: seven random characters from Crockford's base 32 (no I, L, O or U, so they can be read aloud), plus a **Luhn mod 32 check character**. A scanned or typed code is cleaned up first: case, spaces, hyphens and the prefix are ignored, and O, I and L are read as 0, 1 and 1. Every single mistyped character is caught before the database is asked.

The check-in decision is a pure function too. A ticket is let in when:
- it is valid, its booking is confirmed and the event isn't cancelled
- check-in has opened (a setting, 2 hours before the start by default) and the event hasn't ended
- today is one of the ticket type's valid days, if it lists any
- it hasn't already been admitted today, unless re-entry is allowed (then it is a **Re-entry**)

The ticket row is locked while it is checked, so two gates can't both admit the same ticket. Every scan becomes a Hive Check In, including refused ones with their reason, and can be taken back with **Undo**.

## The agenda

- The **Agenda Builder** shows one day at a time: rooms as columns, 15-minute rows.
  - Drag a session from the list of unscheduled sessions onto a room and time, or to another slot. Drop it back on the list to take it off the agenda.
  - Click a session to change its day, room and times. Click an empty slot to add a session or a break.
  - Clashes are outlined in red and listed, the track colours are shown, and other organisers' changes appear live.
- A **room** can't hold two sessions at once (that is refused). Back-to-back sessions are fine.
- A **speaker** booked in two places at once is flagged but allowed, since a moderator can step between rooms.
- Sessions must be on one of the event's days and in a room at the event's venue.
- **Workshop seats**: sessions with booked seats have a capacity (the room's seats by default). Seats are taken under a row lock on the session. When it is full, attendees join its waitlist and move up when someone cancels. A ticket can't hold seats in two sessions at the same time.
- The event's **Run Sheet** print format lists the scheduled sessions by day for the staff.

## Call for papers

- **Accepting Talk Proposals** opens `/call-for-papers?event=...`, with the guidelines and a deadline.
- **Blind review**: the speaker's details sit at permission level 1, which reviewers don't have. With blind review off, reviewers see who submitted through a dedicated call.
- **Independent review**: scores and the ranking sit at level 2, so reviewers don't see each other's scores. Each reviewer gives one score from 1 to 5 and a recommendation, and can update it.
- **Weighted score**: a Bayesian average, `(m × C + Σ scores) / (C + n)`, where `m` is the mean of all reviews for the event and `C` is the reviews needed per proposal. A single 5 doesn't outrank three 4.5s.
- **Deciding**: accepting creates the speaker (or finds them by email) and an unscheduled session, ready for the Agenda Builder. Every decision is emailed with the organiser's note.

## Sponsors and exhibitors

- Confirming a sponsorship:
  - locks its package, so two deals can't take the last slot
  - copies the package's benefits into a checklist
  - takes the booth
  - issues the free passes as complimentary tickets in one booking for the sponsor's contact, who passes each one on to a colleague
  - puts the logo on the event page, grouped by package level
- Sponsorships carry their own tax, discount and payments. The **EventHive Sponsorship Invoice** is a proposal until the deal is confirmed.
- **Booth staff** listed on the sponsor get the Hive Exhibitor website role. At `/exhibitor` they scan attendee badges (the phone camera works where the browser has the `BarcodeDetector` API), rate each lead and add notes. Scanning the same badge again updates the lead, and the leads download as CSV.

## Website pages

| Route | For |
|---|---|
| `/events` | published events, upcoming and past, with prices from and sold-out states |
| `/events/<name>` | the event page: about, agenda, speakers, sponsors, venue and map, tickets, waitlist and access codes (Hive Event is a website generator, served without caching so availability is live) |
| `/event-checkout` | attendee forms, questions, discount code, payment choice, consent and a live price summary |
| `/booking?ref=...&key=...` | the buyer's booking: pay, tickets with QR codes, download PDF, add to calendar, cancel, pass tickets on |
| `/booking?ticket=...&key=...` | one attendee's ticket: QR code, agenda with workshop seats, joining link, feedback, certificate |
| `/booking?verify=<code>` | public verification of a certificate |
| `/my-tickets` | for logged-in attendees and buyers: every ticket and booking |
| `/call-for-papers` | open calls for papers, the submission form, and the speaker's own proposals |
| `/exhibitor` | lead capture for booth staff |

Booking and ticket links carry a secret key, so buyers don't need an account. Logged-in buyers and attendees reach their own bookings without one. Guest endpoints that create records are rate limited per IP address, and calendar files (`.ics`) are generated with UTC times and folded lines as RFC 5545 requires.

## Roles and permissions

| Role | Can |
|---|---|
| **Hive Manager** | everything, on every event, including settings |
| **Hive Organizer** | create events, and run the events they are on the team of: tickets, bookings, agenda, proposals and decisions, sponsors |
| **Hive Check-in Staff** | the Check-in page, walk-in sales and tickets, for their events |
| **Hive Reviewer** | review talk proposals of their events (blind and independent) |
| **Hive Finance** | payments, refunds, sponsorship invoicing and the revenue reports, on every event |
| Hive Attendee / Speaker / Exhibitor | website roles for My Tickets, My Talk Proposals and Exhibitor Leads (given automatically) |

**Event teams**: organisers, check-in staff and reviewers only see the events they created or are on the team of (the event's Team tab), and everything that belongs to them, including attendee records, which follow their tickets. The rule is applied in three places:
- list views and reports (`permission_query_conditions`, reused inside the reports' own SQL)
- opening a document (`has_permission`)
- every desk API and page

## Reports, screens and dashboard

**Desk pages**:
- **Event Hub**: KPIs, 30-day sales with a sell-out forecast, ticket types, check-ins by hour, latest bookings, sponsorship packages and what needs attention. It refreshes live.
- **Agenda Builder**
- **Check-in**

**Calendar views**: events and sessions.

**Script reports**:
- **Hive Ticket Sales**: sold, held and left per ticket type, gross, discounts and net
- **Hive Sales Trend**: bookings, tickets and money in by day, week or month, with the running total
- **Hive Attendee List**: everyone with a ticket, with one column per registration question
- **Hive Check In Summary**: attendance and no-shows by ticket type, arrivals by hour, refused scans
- **Hive Event Profit and Loss**: income against costs and budget per event, or each budget category of one event
- **Hive Discount Code Usage**: tickets discounted, money given away and sales with each code
- **Hive Session Ratings**: seats, attendance and ratings per session
- **Hive Proposal Ranking**: proposals by weighted score
- **Hive Sponsorship Revenue**: by package and sponsor, paid and outstanding, benefits delivered, passes
- **Hive Exhibitor Leads**: leads per sponsor, by interest

**Print formats**: EventHive Ticket, Badge, Certificate, Booking Confirmation (a summary page plus one page per ticket), Payment Receipt, Sponsorship Invoice and Run Sheet.

**Workspace**: 8 number cards (tickets sold and money in this month, upcoming events, checked in today, bookings awaiting payment, proposals to review, sponsorship outstanding, waitlist), 4 charts, shortcuts and links.

## Automation

| When | What |
|---|---|
| every 5 minutes | expire unpaid bookings whose hold ran out and waitlist offers that ran out (the freed tickets go to the next people), send scheduled announcements |
| hourly | move events through Published / Sales Closed / Live / Completed, ask for feedback after the end, email certificates to checked-in attendees, mark workshop no-shows (only where the door was scanned) |
| daily | reminders before events (7 and 1 days by default, with the joining link for online events), re-count the ticket figures |

Each scheduled item runs in its own savepoint: one bad record is logged and skipped, without undoing the others. Emails with a PDF (tickets, certificates, invoices) are built in background jobs after the transaction commits. Nothing is sent without an outgoing email account.

## ERPNext integration (optional)

When ERPNext is installed, EventHive adds an **Accounting** tab to its settings (company, cost center, ticket income, sponsorship income and tax accounts), an account on each payment mode and a Journal Entry link on payments. With **Post to ERPNext** ticked, every submitted Hive Payment becomes a **draft Journal Entry**:
- a payment debits the payment mode's account, and credits income and tax in the proportions of the booking or sponsorship it pays
- a refund reverses that

Cancelling a payment deletes its draft entry, but refuses while the entry is submitted. Cancelling or deleting the entry in ERPNext frees the payment. The fields are added on install and on every migrate, so ERPNext can be installed later.

## API

Desk (`event_hive.api`, role, permission and event-team checked):

| Method | Does |
|---|---|
| `hub(event)` | data for the Event Hub |
| `publish_event` / `cancel_event(event, reason, refund)` / `copy_event(event, event_name, starts_on)` / `event_stock` / `process_waitlist` | events |
| `place_booking` / `confirm_booking` / `approve_booking` / `reject_booking` / `cancel_booking(registration, reason, refund)` / `refund_preview` / `resend_confirmation` / `booking_link` | bookings |
| `take_payment(target_doctype, target, amount, payment_mode, reference)` | payments for bookings and sponsorships |
| `transfer_ticket` / `cancel_ticket` / `resend_ticket` / `ticket_link` / `book_seat` / `cancel_seat` / `badge_printed` | tickets |
| `checkin_scan(code, event, gate, session)` / `checkin_search` / `checkin_manual` / `checkin_undo` / `checkin_stats` / `checkin_options` / `walk_in` | check-in |
| `agenda_data` / `schedule_session(session, session_date, start, end, room)` / `unschedule_session` / `add_session` / `move_session` | agenda (and calendar drag and drop) |
| `review_proposal` / `my_review` / `proposal_identity` / `decide_proposal` | call for papers |
| `confirm_sponsorship` / `cancel_sponsorship` / `issue_passes` | sponsorships |
| `send_announcement` / `announcement_count` / `load_sample_data` | other |

Website (`event_hive.portal_api`):
- `ticket_options` and `quote` (prices with a code)
- `checkout` (POST, rate limited)
- `pay`, `cancel_booking`, `transfer_ticket`, `book_seat`, `cancel_seat` and `submit_feedback`, each with the booking's or ticket's key
- `download_tickets`, `download_certificate` and `calendar` (.ics)
- `join_waitlist` and `submit_proposal` (rate limited), and `withdraw_proposal`
- `exhibitor_scan`, `exhibitor_update`, `exhibitor_leads` and `exhibitor_export`

## Running tests

```bash
bench --site your-site.local set-config allow_tests true
bench --site your-site.local run-tests --app event_hive
```

The suite covers:
- **`tests/test_calculations.py`** (28 tests, pure functions, no database needed): money rounding, ticket codes and the check character (every single typo caught), order pricing with codes, group discounts, use limits and tax, payment status, refund tiers and fees, availability and sell-out projection, waitlist offers, every check-in rule, agenda times and clashes, the weighted review score, Net Promoter Score, registration answers, and the iCalendar file (escaping, folding, UTC times).
- **`tests/test_bookings.py`** (11 tests): free and paid bookings, ticket and event limits, holds that expire, website rules (hidden tickets and access codes, limits per order, sale dates), group discounts and use limits, prices fixed when placed, approval, the refund policy, passing tickets on and the transfer cut-off.
- **`tests/test_payments.py`** (7 tests): no overpayment or over-refund, references, a gateway payment confirming the booking exactly once from the Integration Request, failed payments, late payments with the tickets still free or sold again, sponsorship payments.
- **`tests/test_checkin.py`** (7 tests): admission and re-entry, re-entry switched off, refusals with reasons (typo, unknown code, cancelled ticket, another event), day passes and the opening time, undo, workshop doors, walk-in sales.
- **`tests/test_program.py`** (10 tests): room double-booking refused, speaker clashes flagged, event days and venue, moving sessions, workshop seats and their waitlist, seat clashes, the weighted ranking and acceptance (speaker and session created), one review per reviewer, blind review, a closed call for papers.
- **`tests/test_sponsors.py`** (6 tests): confirming (booth, passes, benefits, sponsor wall), package slots, one sponsor per booth, cancelling, tax and discount, exhibitor lead capture.
- **`tests/test_waitlist.py`** (3 tests): offers after a cancellation (held and booked through the offer), expired offers moving on, one place per person.
- **`tests/test_permissions.py`** (5 tests): organisers see only their events and bookings, events they create, managers see everything, door staff scan only their events, attendees follow their tickets.

Integration tests build their own venue, events and logins inside the test transaction and roll everything back after each test.

## Project structure

```
event_hive/
├── event_hive/
│   ├── hooks.py                    # apps screen, assets, calendars, event-team permissions, website roles, scheduler, JE hooks, jinja
│   ├── install.py                  # roles, payment modes, tracks, settings, ERPNext fields
│   ├── api.py                      # desk endpoints: events, bookings, tickets, check-in, agenda, proposals, sponsorships
│   ├── portal_api.py               # website endpoints: tickets and prices, checkout, booking page, seats, feedback, waitlist, CFP, exhibitors
│   ├── tasks.py                    # scheduled jobs
│   ├── utils/
│   │   ├── calculations.py         # pure rules: pricing, refunds, ticket codes, availability, check-in, clashes, ranking, NPS, iCalendar
│   │   ├── inventory.py            # ticket stock with row locks and locking reads
│   │   ├── registrations.py        # booking lifecycle: place, approve, confirm, tickets, expire, cancel, refunds, transfers, walk-ins
│   │   ├── payments.py             # payments, refunds, the Frappe Payments gateway contract
│   │   ├── waitlist.py             # joining, offers, expiry
│   │   ├── checkin.py              # scans, session doors, search, undo, live figures
│   │   ├── agenda.py               # sessions, clashes, the Agenda Builder, public agenda, workshop seats
│   │   ├── cfp.py                  # proposals, blind reviews, weighted scores, decisions
│   │   ├── sponsors.py             # packages, sponsorships, booths, passes, sponsor wall, exhibitor leads
│   │   ├── events.py               # event validation and status, publishing, cancelling, copying, announcements
│   │   ├── website.py              # data for the public pages
│   │   ├── permissions.py          # event-team rules as SQL and per document, website access
│   │   ├── accounting.py           # optional ERPNext Journal Entries
│   │   ├── demo.py                 # Load Sample Data
│   │   └── dashboard.py, emails.py, jinja.py, notify.py, qr.py, settings.py, stats.py
│   ├── hive_setup/                 # settings, venues, rooms, tracks, payment modes
│   ├── hive_events/                # events (website generator + page template), ticket types, codes, announcements, expenses,
│   │                               #   Event Hub page, workspace, 2 reports, Run Sheet, 2 web page builder blocks
│   ├── hive_ticketing/             # bookings, attendees, tickets, payments, waitlist, check-ins, Check-in page, 4 reports, 5 print formats
│   ├── hive_program/               # speakers, sessions, proposals, seat bookings, feedback, Agenda Builder page, 2 reports
│   ├── hive_partners/              # sponsors, packages, sponsorships, booths, leads, 2 reports, Sponsorship Invoice
│   ├── public/                     # desk + website CSS, shared desk JS (dialogs, status colours, alerts), logo
│   ├── templates/emails/           # 11 emails: booking, payment, cancellation, transfer, waitlist, reminder, feedback, certificate,
│   │                               #   announcement, proposals, sponsorship
│   ├── www/                        # /events, /event-checkout, /booking, /my-tickets, /call-for-papers, /exhibitor
│   └── tests/                      # pure rules tests, integration tests and test data builders
├── pyproject.toml
└── README.md
```

## Technical highlights

- **No overselling under concurrency**: an event row lock serialises every change to its stock, and locking reads count from source records. There are no counters to drift. Holds and waitlist offers expire by time, both in the counts and in a scheduled job.
- **Payment gateway integration done properly**: it follows the Frappe Payments contract (`get_payment_url` / `on_payment_authorized`) and works with any of its gateways. The amount is read from the gateway's own Integration Request log, payments are idempotent, and money that arrives late is handled.
- **Typo-proof ticket codes**: Crockford base 32 with a Luhn mod 32 check character, normalised on input and looked up by their unique random part.
- **Pure, tested rules**: pricing, refunds, availability, check-in, clashes, ranking, NPS and iCalendar are plain functions with 28 unit tests, used by the desk, the website and the scheduler alike.
- **Event-team security** in three layers: one rule as SQL for lists and reports, per document for forms, and in every endpoint. Attendee records follow their tickets.
- **Blind and independent peer review** done with permission levels rather than hiding fields in the browser. A Bayesian ranking keeps proposals with few reviews in proportion.
- **Live desk pages** (Event Hub, Agenda Builder, Check-in) updated over Socket.io after commit, plus an HTML5 drag-and-drop agenda grid.
- **A real website**:
  - a website generator page per event, with live availability and no page caching
  - a checkout with dynamic registration questions, and booking pages opened by secret key
  - standard web page builder blocks, OpenStreetMap maps, RFC 5545 calendar files, and camera scanning with the browser's own barcode detector
- **Works on first install**:
  - roles, payment modes, tracks and settings are created on install
  - the sample data runs through the real flows
  - email, online payment and ERPNext are all optional

## Roadmap

- [ ] Reserved seating with seat maps
- [ ] Recurring events and series passes
- [ ] Sponsor self-service portal (logo upload, benefit tracking, invoices)
- [ ] Hybrid event streaming embeds with live Q&A and polls
- [ ] Mobile wallet passes (Apple Wallet, Google Wallet) for tickets
- [ ] Group bookings with an invoice for the organisation

## Screenshots

_Add screenshots of an event page, the checkout, a booking page with QR tickets, the Check-in page (green and red), the Agenda Builder, the Event Hub, a badge, a certificate and the exhibitor lead scanner here._

## License

MIT. See [license.txt](license.txt).
