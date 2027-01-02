-- Merge with WHEN MATCHED THEN DO NOTHING
MERGE INTO t USING s ON t.id = s.id
WHEN MATCHED THEN DO NOTHING;

-- Merge with WHEN NOT MATCHED THEN DO NOTHING
MERGE INTO t USING s ON t.id = s.id
WHEN NOT MATCHED THEN DO NOTHING;

-- Merge with a matched DO NOTHING guarded by an AND condition
MERGE INTO t USING s ON t.id = s.id
WHEN MATCHED AND s.flag THEN DO NOTHING;

-- Merge with a not-matched DO NOTHING guarded by an AND condition
MERGE INTO t USING s ON t.id = s.id
WHEN NOT MATCHED AND s.flag THEN DO NOTHING;

-- Merge mixing DO NOTHING with the other actions
MERGE INTO t USING s ON t.id = s.id
WHEN MATCHED AND s.deleted THEN DELETE
WHEN MATCHED THEN UPDATE SET val = s.val
WHEN NOT MATCHED THEN DO NOTHING;

-- Array elements and fields of composite types as targets.
MERGE INTO orders AS o
USING new_orders AS n
ON o.id = n.id
WHEN MATCHED THEN
  UPDATE SET items[1].price = n.price, tags[1] = n.tag
WHEN NOT MATCHED THEN
  INSERT (id, items[1].price, tags[1]) VALUES (n.id, n.price, n.tag);
