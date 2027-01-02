KILL QUERY WHERE query_id = '2-857d-4a57-9ee0-327da5d60a90';

KILL QUERY WHERE user = 'username' SYNC;

KILL QUERY ON CLUSTER default WHERE query_id = 'abc' ASYNC;

KILL QUERY WHERE query_id = 'abc' TEST;

KILL MUTATION WHERE database = 'default' AND table = 'table';

KILL MUTATION WHERE database = 'default' AND table = 'table' AND mutation_id = 'mutation_3.txt' SYNC;

KILL MUTATION WHERE mutation_id = 'mutation_3.txt' TEST;

KILL TRANSACTION WHERE tid_hash = 17701405580889899494;

KILL PART_MOVE_TO_SHARD WHERE database = 'default' AND table = 'src' FORMAT Vertical;
