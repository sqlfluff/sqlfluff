DROP AGGREGATE myavg(integer), myavg(bigint);

DROP AGGREGATE myrank(VARIADIC "any" ORDER BY VARIADIC "any");

DROP AGGREGATE myavg(integer);

DROP AGGREGATE IF EXISTS util.myavg(integer), "MyAvg"(integer) CASCADE;
