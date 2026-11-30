CREATE AGGREGATE agg_twocols(numeric, numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   COMBINEFUNC = mycombine_accum,
   INITCOND = 0
);

CREATE AGGREGATE agg_array_stype(numeric[]) (
   SFUNC = mysfunc_accum,
   STYPE = numeric[]
);

CREATE AGGREGATE util."AggTwoCols"(numeric, numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric
);

CREATE AGGREGATE agg_options(numeric) (
   SFUNC = util.mysfunc_accum,
   STYPE = numeric[],
   SSPACE = 8,
   FINALFUNC = util.myfinalfunc,
   FINALFUNC_EXTRA,
   FINALFUNC_MODIFY = READ_ONLY,
   COMBINEFUNC = util.mycombine_accum,
   SERIALFUNC = util.myserialfunc,
   DESERIALFUNC = util.mydeserialfunc,
   INITCOND = '{}',
   MSFUNC = util.mymsfunc,
   MINVFUNC = util.myminvfunc,
   MSTYPE = numeric[],
   MSSPACE = 16,
   MFINALFUNC = util.mymfinalfunc,
   MFINALFUNC_EXTRA,
   MFINALFUNC_MODIFY = SHAREABLE,
   MINITCOND = '{}',
   SORTOP = pg_catalog.<,
   SUPPORT = util.mysupport,
   PARALLEL = SAFE
);

CREATE AGGREGATE agg_ordered(numeric ORDER BY numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   HYPOTHETICAL
);
