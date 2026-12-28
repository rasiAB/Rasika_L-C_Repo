# CargoMatch

CargoMatch is a transport load matching application with a console and a simple web UI. Shippers post shipments, providers keep vehicles and invite drivers, an admin checks documents, and the system matches loads to trips, holds and confirms bookings, tracks pickup and delivery, and records ratings.

## What the application does

- Shippers, providers, and drivers can register and log in. Drivers add their own licence.
- A provider can add vehicles and store vehicle documents. A provider invites a driver by phone. The driver accepts or declines. A driver belongs to one provider at a time. Existing linked drivers stay linked.
- After the shipper confirms, the driver gets a delivery request and can accept or reject it. Contacts, OTPs, delay reports, and pickup stay hidden until the driver accepts.
- If the driver rejects, or does not answer within 30 minutes (`DRIVER_RESPONSE_MINUTES`), the booking is cancelled, the shipment is posted again, and the shipper and provider are notified.
- New documents start as pending. If a document or licence is updated, it goes back to pending.
- An admin can verify or reject documents. Expired documents cannot be verified.
- A shipper can post a shipment with goods, weight, handling type, pickup, drop, and a pickup window.
- A provider can post a trip only with their own vehicle and driver, and only when every vehicle document and the driver licence are verified and unexpired.
- A vehicle or driver can have only one unfinished trip at a time.
- Matching uses verified documents, vehicle type, free capacity, unloading, buffer, and travel time. Pickup farther than 30 km from the trip drop is hidden. An outskirts pickup within 30 km is shown with an extra charge. The same 30 km rule applies to return loads.
- Matches are ranked by estimated cost, earliest pickup, utilisation, and deadline slack, with reasons.
- Each truck shows its vehicle, driver name, price, and a price breakdown: base, distance, weight, vehicle type, outskirts, and exact-time surcharge. Distance and outskirts use road distance. Rates, including a per-km rate for each vehicle type, are in `config.py`.
- The shipper can enter an optional preferred exact pickup time inside the pickup window. **Standard** is the earliest pickup with the delay buffer at the normal price. **Exact time** is offered only when the truck can arrive by that time after unloading and travel with traffic, and that time is earlier than Standard. It adds a 5% surcharge (`EXACT_TIME_SURCHARGE_PERCENT`) and has no delay buffer.
- The chosen pickup option, time, and price are saved on the booking. Confirming rechecks that an exact time is still reachable. Delays and notifications use the saved option. Existing bookings are kept as Standard.
- Compatible shipments with the same drop can be consolidated on one trip.
- Expired holds are released before matching, capacity checks, and confirming. A hold lasts 15 minutes. Confirming locks the trip and rechecks documents, capacity, and time.
- After the driver accepts, contacts are shared only with the booking parties. The shipper sees 4-digit pickup and delivery OTPs. The driver enters those OTPs. Tracking history is stored.
- A driver can report a delay. If the new time is still inside the window, the shipper is notified. If not, the shipper is offered the next ranked truck and the provider is offered another waiting load.
- Providers are alerted when a document or licence expires within 30 days.
- After delivery, the shipper and provider can each rate the other once. Provider performance shows average rating and completed trips.
- Locations and matching limits come from `config.py`. Locations include Pune, Mumbai, Chennai, Chennai Outskirts, and Bengaluru.

## Setup

1. Install Python 3.11 or newer and PostgreSQL.
2. Create a database and user, for example:

```text
CREATE USER cargomatch_user WITH PASSWORD 'your-password';
CREATE DATABASE cargomatch OWNER cargomatch_user;
```

On PostgreSQL 15 or newer, also grant schema rights:

```text
GRANT ALL ON SCHEMA public TO cargomatch_user;
ALTER SCHEMA public OWNER TO cargomatch_user;
```

3. Open a terminal in this folder and install the Python library:

```text
py -3.13 -m pip install -r requirements.txt
```

4. Copy `.env.example` to `.env` and fill in the database password and admin password:

```text
copy .env.example .env
```

`.env` must contain:

```text
DB_HOST=localhost
DB_PORT=5432
DB_NAME=cargomatch
DB_USER=cargomatch_user
DB_PASSWORD=your-password
ADMIN_NAME=CargoMatch Admin
ADMIN_PHONE=9000000001
ADMIN_PASSWORD=your-admin-password
```

Environment variables override values in `.env`.

5. Load sample data:

```text
py -3.13 seed.py
```

## Run

Console:

```text
py -3.13 main.py
```

Badly typed values show a message and ask again. A refused action, such as a missing record or an unverified or expired document, shows the message and returns to the menu. Type `back` to leave any form. Passwords are hidden while typing. INFO logs are written to `cargomatch.log`.

Web:

```text
py -3.13 web.py
```

Open `http://127.0.0.1:8000`. Log in or register, then use the tabs on your role's dashboard.

- Shippers use **New booking**, **My bookings**, and **Alerts**.
- Providers use **Vehicles** (the vehicles the company owns), **Drivers**, **Trips**, **Bookings**, and **Alerts**.
- Drivers use **Requests**, **Current job**, **History**, and **Profile**. A delivery request shows pickup, drop, goods, weight, and time, with Accept or Reject.
- Each record is one card and shows only the actions that are valid now. A booking card shows progress: confirmed, accepted, picked up, delivered.
- Tabs show count badges. Success and error messages appear as short popups. The page refreshes every 15 seconds and keeps anything you are typing.

Records are chosen with dropdowns and row buttons. Each browser tab keeps its own session, so you can use different roles in different tabs. Press Ctrl+C in the terminal to stop the server.

## Sample logins

After `seed.py`, these accounts are available:

| Role | Phone | Password |
| --- | --- | --- |
| Admin | 9000000001 | the `ADMIN_PASSWORD` from `.env` |
| Shipper | 9111111111 | shipper123 |
| Provider | 9222222222 | provider123 |
| Driver | 9444444444 | driver123 |

The sample provider already has vehicle `MH12AB1234`, driver `9444444444`, verified papers, and one trip from Pune to Mumbai arriving the next day at 18:00. Sample shipments pick up in Mumbai, Mumbai Outskirts, and Mumbai Far and drop in Pune. Mumbai and Mumbai Outskirts can match the trip. Mumbai Far is beyond the 30 km detour limit.

A typical console flow after seeding:

1. Log in as the shipper, list shipments, and choose Find matches for a posted Mumbai or Mumbai Outskirts shipment. If that shipment is already delivered, post a new one with pickup Mumbai, drop Pune, and a window after 19:15 the next day.
2. Hold the matching trip, then confirm within 15 minutes.
3. Log in as the driver, open Requests, and accept the delivery. Then show OTPs as the shipper, and as the driver enter the pickup OTP, then the delivery OTP.
4. After delivery, the shipper and provider can rate the booking.

## Tests

```text
py -3.13 -m unittest discover -v
```
