-- AI: plik przygotowany z pomocą Claude (Anthropic) – schemat, dane startowe, historia zmian
-- Wykonuje się tylko przy pierwszym starcie (pusty wolumen db_data).

CREATE TABLE categories (
    id   SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE locations (
    id   SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE devices (
    id            SERIAL PRIMARY KEY,
    name          VARCHAR(150) NOT NULL,
    serial_number VARCHAR(100) NOT NULL,
    category_id   INT REFERENCES categories(id),
    location_id   INT REFERENCES locations(id),
    status        VARCHAR(30) NOT NULL DEFAULT 'w_uzyciu',
    created_at    TIMESTAMP NOT NULL DEFAULT NOW(),
    deleted_at    TIMESTAMP                        -- zmiana od klienta: miękkie usuwanie (NULL = aktywne)
);

-- numer seryjny unikalny tylko wśród aktywnych (nieusuniętych) urządzeń
CREATE UNIQUE INDEX devices_serial_active ON devices (serial_number) WHERE deleted_at IS NULL;

-- ZMIANA OD KLIENTA: "Klient chce wiedzieć kto i kiedy zmienił, dodał lub usunął każdy rekord"
-- Każdy POST/PUT/DELETE na urządzeniu zapisuje tu wpis. Dzięki miękkiemu usuwaniu
-- historia usuniętego urządzenia zostaje (klucz obcy nadal wskazuje na istniejący wiersz).
CREATE TABLE device_history (
    id         SERIAL PRIMARY KEY,
    device_id  INT NOT NULL REFERENCES devices(id),
    action     VARCHAR(10) NOT NULL CHECK (action IN ('CREATE', 'UPDATE', 'DELETE')),
    changed_by VARCHAR(100) NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),  -- ze strefą czasową
    changes    JSONB NOT NULL DEFAULT '{}'   -- {"pole": {"old": ..., "new": ...}}
);
CREATE INDEX device_history_device ON device_history (device_id);

INSERT INTO categories (name) VALUES ('Laptop'), ('Monitor'), ('Drukarka'), ('Switch');
INSERT INTO locations  (name) VALUES ('Pokój 101'), ('Pokój 102'), ('Serwerownia');

INSERT INTO devices (name, serial_number, category_id, location_id, status) VALUES
    ('Dell Latitude 5440',  'DL5440-001', 1, 1, 'w_uzyciu'),
    ('Dell P2422H',         'P2422H-014', 2, 1, 'w_uzyciu'),
    ('HP LaserJet M404',    'HPM404-007', 3, 2, 'w_naprawie'),
    ('Cisco Catalyst 2960', 'C2960-0001', 4, 3, 'w_uzyciu');

-- wpisy historii dla danych startowych (dodane przez 'system')
INSERT INTO device_history (device_id, action, changed_by, changes)
SELECT id, 'CREATE', 'system', jsonb_build_object(
    'name',          jsonb_build_object('old', NULL, 'new', name),
    'serial_number', jsonb_build_object('old', NULL, 'new', serial_number),
    'category_id',   jsonb_build_object('old', NULL, 'new', category_id),
    'location_id',   jsonb_build_object('old', NULL, 'new', location_id),
    'status',        jsonb_build_object('old', NULL, 'new', status))
FROM devices;
