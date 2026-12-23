BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 1be991def84a

CREATE TABLE feed_info (
    id SERIAL NOT NULL, 
    version VARCHAR(40) NOT NULL, 
    valid_from VARCHAR(8) NOT NULL, 
    valid_to VARCHAR(8) NOT NULL, 
    source_sha256 VARCHAR(64), 
    imported_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id)
);

CREATE TABLE services (
    id SERIAL NOT NULL, 
    mon BOOLEAN NOT NULL, 
    tue BOOLEAN NOT NULL, 
    wed BOOLEAN NOT NULL, 
    thu BOOLEAN NOT NULL, 
    fri BOOLEAN NOT NULL, 
    sat BOOLEAN NOT NULL, 
    sun BOOLEAN NOT NULL, 
    start_date DATE NOT NULL, 
    end_date DATE NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT service_dates_ordered CHECK (start_date <= end_date)
);

CREATE TABLE stations (
    id SERIAL NOT NULL, 
    code VARCHAR(12) NOT NULL, 
    name VARCHAR(80) NOT NULL, 
    lat FLOAT NOT NULL, 
    lon FLOAT NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT station_coords_valid CHECK (lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180), 
    UNIQUE (code)
);

CREATE TABLE users (
    id SERIAL NOT NULL, 
    email VARCHAR(254) NOT NULL, 
    name VARCHAR(80) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id)
);

CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email));

CREATE TABLE saved_trips (
    id SERIAL NOT NULL, 
    user_id INTEGER NOT NULL, 
    origin_id INTEGER NOT NULL, 
    target_id INTEGER NOT NULL, 
    depart_after_min SMALLINT NOT NULL, 
    label VARCHAR(60), 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT saved_trip_time_valid CHECK (depart_after_min BETWEEN 0 AND 1439), 
    CONSTRAINT saved_trip_distinct_ends CHECK (origin_id <> target_id), 
    FOREIGN KEY(origin_id) REFERENCES stations (id), 
    FOREIGN KEY(target_id) REFERENCES stations (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_saved_trip UNIQUE (user_id, origin_id, target_id, depart_after_min)
);

CREATE INDEX ix_saved_trips_user_id ON saved_trips (user_id);

CREATE TABLE search_log (
    id BIGSERIAL NOT NULL, 
    user_id INTEGER, 
    origin_id INTEGER NOT NULL, 
    target_id INTEGER NOT NULL, 
    travel_date DATE NOT NULL, 
    results SMALLINT NOT NULL, 
    duration_ms FLOAT NOT NULL, 
    searched_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(origin_id) REFERENCES stations (id), 
    FOREIGN KEY(target_id) REFERENCES stations (id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_search_log_route ON search_log (origin_id, target_id);

CREATE TABLE trains (
    id SERIAL NOT NULL, 
    number VARCHAR(12) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    service_id INTEGER NOT NULL, 
    PRIMARY KEY (id), 
    FOREIGN KEY(service_id) REFERENCES services (id), 
    UNIQUE (number)
);

CREATE INDEX ix_trains_service_id ON trains (service_id);

CREATE TABLE stop_times (
    train_id INTEGER NOT NULL, 
    stop_sequence SMALLINT NOT NULL, 
    station_id INTEGER NOT NULL, 
    arrival_min INTEGER NOT NULL, 
    departure_min INTEGER NOT NULL, 
    PRIMARY KEY (train_id, stop_sequence), 
    CONSTRAINT stop_times_ordered CHECK (arrival_min >= 0 AND departure_min >= arrival_min), 
    FOREIGN KEY(station_id) REFERENCES stations (id), 
    FOREIGN KEY(train_id) REFERENCES trains (id) ON DELETE CASCADE
);

CREATE INDEX ix_stop_times_station ON stop_times (station_id);

INSERT INTO alembic_version (version_num) VALUES ('1be991def84a') RETURNING alembic_version.version_num;

COMMIT;

