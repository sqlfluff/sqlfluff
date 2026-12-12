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
   SORTOP = OPERATOR(pg_catalog.<),
   SUPPORT = util.mysupport,
   PARALLEL = SAFE
);

CREATE AGGREGATE agg_bare_sortop(integer) (
   SFUNC = int4larger,
   STYPE = integer,
   SORTOP = >
);

CREATE AGGREGATE agg_ordered(numeric ORDER BY numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   HYPOTHETICAL
);

CREATE AGGREGATE agg_boolean_literals(numeric ORDER BY numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   FINALFUNC_EXTRA = true,
   MFINALFUNC_EXTRA = false,
   HYPOTHETICAL = true
);

CREATE AGGREGATE agg_quoted_booleans(numeric ORDER BY numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   FINALFUNC_EXTRA = 'true',
   MFINALFUNC_EXTRA = 'false',
   HYPOTHETICAL = 'on'
);

CREATE AGGREGATE agg_numeric_booleans(numeric ORDER BY numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   FINALFUNC_EXTRA = 0,
   MFINALFUNC_EXTRA = 1,
   HYPOTHETICAL = 1
);

CREATE AGGREGATE agg_keyword_booleans(numeric ORDER BY numeric) (
   SFUNC = mysfunc_accum,
   STYPE = numeric,
   FINALFUNC_EXTRA = ON,
   MFINALFUNC_EXTRA = OFF,
   HYPOTHETICAL = 'off'
);
