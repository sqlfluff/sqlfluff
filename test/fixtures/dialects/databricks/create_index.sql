CREATE INDEX idx ON TABLE events (id);

CREATE INDEX idx ON TABLE events (id, user_id);

CREATE INDEX IF NOT EXISTS idx ON TABLE events (id);

CREATE INDEX idx ON events (id);

DROP INDEX idx ON TABLE events;

DROP INDEX IF EXISTS idx ON TABLE events;

DROP INDEX idx ON events;

SHOW INDEXES ON TABLE events;

SHOW INDEX ON TABLE events;

SHOW INDEXES ON events;

DROP INDEX IF EXISTS idx;
