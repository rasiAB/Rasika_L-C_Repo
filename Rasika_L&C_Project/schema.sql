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
