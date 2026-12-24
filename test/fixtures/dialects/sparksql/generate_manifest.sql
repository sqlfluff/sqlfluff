GENERATE symlink_format_manifest FOR TABLE delta.`/data/events`;

GENERATE symlink_format_manifest FOR TABLE events;

GENERATE symlink_format_manifest FOR TABLE delta.`/data/events` WHERE dt = '2026-01-01';

GENERATE symlink_format_manifest FOR TABLE events WHERE dt = '2026-01-01' AND region = 'us';
