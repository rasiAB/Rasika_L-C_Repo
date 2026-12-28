CREATE TABLE IF NOT EXISTS users (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('shipper', 'provider', 'driver', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS shippers (
    user_id INTEGER PRIMARY KEY REFERENCES users (id),
    business_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS providers (
    user_id INTEGER PRIMARY KEY REFERENCES users (id),
    business_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drivers (
    user_id INTEGER PRIMARY KEY REFERENCES users (id),
    provider_id INTEGER NOT NULL REFERENCES providers (user_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS driver_documents (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    driver_id INTEGER NOT NULL UNIQUE REFERENCES drivers (user_id),
    licence_number TEXT NOT NULL UNIQUE,
    licence_type TEXT NOT NULL,
    expiry_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'verified', 'rejected'))
);

CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider_id INTEGER NOT NULL REFERENCES providers (user_id),
    registration_number TEXT NOT NULL UNIQUE,
    vehicle_type TEXT NOT NULL,
    capacity_kg NUMERIC(12, 2) NOT NULL CHECK (capacity_kg > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS vehicle_documents (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vehicle_id INTEGER NOT NULL REFERENCES vehicles (id),
    document_type TEXT NOT NULL CHECK (document_type IN (
        'registration',
        'insurance',
        'fitness',
        'permit',
        'pollution'
    )),
    document_number TEXT NOT NULL,
    expiry_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'verified', 'rejected')),
    UNIQUE (vehicle_id, document_type)
);

CREATE TABLE IF NOT EXISTS shipments (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shipper_id INTEGER NOT NULL REFERENCES shippers (user_id),
    goods TEXT NOT NULL,
    weight_kg NUMERIC(12, 2) NOT NULL CHECK (weight_kg > 0),
    handling_type TEXT NOT NULL,
    pickup_location TEXT NOT NULL,
    drop_location TEXT NOT NULL,
    pickup_window_start TIMESTAMPTZ NOT NULL,
    pickup_window_end TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (pickup_window_end > pickup_window_start)
);

CREATE TABLE IF NOT EXISTS trips (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider_id INTEGER NOT NULL REFERENCES providers (user_id),
    vehicle_id INTEGER NOT NULL REFERENCES vehicles (id),
    driver_id INTEGER NOT NULL REFERENCES drivers (user_id),
    origin TEXT NOT NULL,
    drop_point TEXT NOT NULL,
    arrival_time TIMESTAMPTZ NOT NULL,
    unload_minutes INTEGER NOT NULL CHECK (unload_minutes >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE shipments
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'posted'
        CHECK (status IN (
            'posted',
            'held',
            'booked',
            'picked_up',
            'in_transit',
            'delivered'
        ));

ALTER TABLE trips
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'posted'
        CHECK (status IN ('posted', 'in_progress', 'completed'));

ALTER TABLE trips
    ADD COLUMN IF NOT EXISTS delay_minutes INTEGER NOT NULL DEFAULT 0
        CHECK (delay_minutes >= 0);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id INTEGER NOT NULL REFERENCES trips (id),
    shipment_id INTEGER NOT NULL REFERENCES shipments (id),
    status TEXT NOT NULL CHECK (status IN (
        'held',
        'confirmed',
        'cancelled',
        'completed'
    )),
    hold_expires_at TIMESTAMPTZ,
    pickup_otp TEXT,
    delivery_otp TEXT,
    estimated_cost NUMERIC(12, 2) NOT NULL,
    extra_distance_km NUMERIC(12, 2) NOT NULL DEFAULT 0,
    earliest_pickup TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE bookings
    ADD COLUMN IF NOT EXISTS pickup_option TEXT NOT NULL DEFAULT 'standard'
        CHECK (pickup_option IN ('standard', 'exact'));

ALTER TABLE bookings
    ADD COLUMN IF NOT EXISTS driver_response TEXT NOT NULL DEFAULT 'accepted'
        CHECK (driver_response IN ('pending', 'accepted', 'rejected', 'expired'));

ALTER TABLE bookings
    ADD COLUMN IF NOT EXISTS response_due_at TIMESTAMPTZ;

ALTER TABLE drivers
    ALTER COLUMN provider_id DROP NOT NULL;

CREATE TABLE IF NOT EXISTS driver_join_requests (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider_id INTEGER NOT NULL REFERENCES providers (user_id),
    driver_id INTEGER NOT NULL REFERENCES drivers (user_id),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS driver_join_requests_one_pending
    ON driver_join_requests (provider_id, driver_id)
    WHERE status = 'pending';

CREATE UNIQUE INDEX IF NOT EXISTS bookings_one_active_per_shipment
    ON bookings (shipment_id)
    WHERE status IN ('held', 'confirmed');

CREATE TABLE IF NOT EXISTS trip_events (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id INTEGER NOT NULL REFERENCES trips (id),
    booking_id INTEGER REFERENCES bookings (id),
    event_type TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id),
    message TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings (id),
    rater_id INTEGER NOT NULL REFERENCES users (id),
    ratee_id INTEGER NOT NULL REFERENCES users (id),
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (booking_id, rater_id)
);
