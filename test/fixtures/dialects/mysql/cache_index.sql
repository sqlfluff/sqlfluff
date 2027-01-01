CACHE INDEX t1 IN hot_cache;

CACHE INDEX t1, t2, t3 IN hot_cache;

CACHE INDEX db1.t1 INDEX (i1, i2), db2.t2 KEY (i3) IN hot_cache;

CACHE INDEX `order` INDEX (`primary`) IN `cache`;

CACHE INDEX pt PARTITION (p0) IN kc_fast;

CACHE INDEX pt PARTITION (p1, p3) IN kc_slow;

CACHE INDEX pt PARTITION (ALL) IN kc_all;

CACHE INDEX t1 IN DEFAULT;
