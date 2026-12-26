LOAD DATA INPATH '/user/data/kv2.txt' INTO TABLE tab1;

LOAD DATA LOCAL INPATH './examples/files/kv1.txt' OVERWRITE INTO TABLE my_db.tab1;

LOAD DATA LOCAL INPATH './examples/files/kv2.txt' OVERWRITE INTO TABLE invites PARTITION (ds = '2008-08-15', hr = 12);

LOAD DATA INPATH '/user/data/kv3' INTO TABLE tab1
INPUTFORMAT 'org.apache.hadoop.mapred.TextInputFormat'
SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde';
