-- Formats of extensions have their own options.
COPY tbl FROM 'input.json' (FORMAT json, AUTO_DETECT true);
COPY tbl FROM 'input.xlsx' WITH (FORMAT xlsx, SHEET 'Sheet1');
COPY tbl TO 'output.xlsx' WITH (FORMAT xlsx, HEADER true, SHEET 'Sheet1');
COPY (SELECT 1 AS id) TO 'output.lance' (FORMAT lance, MODE 'overwrite');
COPY (SELECT 1 AS id) TO 'delta_table' (
    FORMAT delta,
    "delta.columnMapping.mode" 'id',
    WITH_PROPERTIES {'delta.appendOnly': 'true'}
);
COPY tbl TO 'output.geojson' WITH (
    FORMAT gdal,
    DRIVER 'GeoJSON',
    LAYER_CREATION_OPTIONS ('WRITE_BBOX=YES', 'DESCRIPTION=a sample')
);

-- An option without a value means true.
COPY tbl TO 'output.csv' (RETURN_COLUMN_TYPES);

-- The same options work in both directions.
COPY tbl FROM 'input.csv' (
    DATEFORMAT '%d/%m/%Y',
    TIMESTAMPFORMAT '%A, %-d %B %Y - %I:%M:%S %p',
    NULLSTR 'NULL',
    FORCE_NOT_NULL (col1, col2),
    SKIP 1
);

-- The value can be any expression.
COPY tbl TO 'output' (FORMAT getvariable('my_format'));

-- The file can be a string, a quoted name, a parameter or an expression.
COPY tbl FROM "input.csv";
COPY tbl TO "output.csv" (HEADER);
COPY tbl FROM (getvariable('source_file'));
COPY (SELECT 1 AS id) TO ('output_' || getvariable('run') || '.csv');
COPY tbl FROM $1;
COPY tbl TO ? (FORMAT csv);
COPY tbl TO $target;
