CREATE ROW POLICY region_filter ON db.orders
USING region = 'EU'
TO analyst_role;

CREATE POLICY pol1 ON mydb.table1 USING b = 1 TO mira, peter;

CREATE ROW POLICY pol2 ON mydb.table1 USING c = 2 AS RESTRICTIVE TO peter, antonio;

CREATE ROW POLICY pol1 ON mydb.* USING b = 1 AS PERMISSIVE TO mira, peter;

CREATE ROW POLICY pol1, pol2, pol3 ON table1
    FOR SELECT USING id = 1
    TO accountant;

CREATE ROW POLICY IF NOT EXISTS pol1 ON table1, table2, table3
    FOR SELECT USING id = 1
    TO accountant;

CREATE ROW POLICY OR REPLACE pol1 ON table1 USING NONE TO ALL;

CREATE ROW POLICY p4 ON db.table, p5 ON db2.table2
    USING a = b;

CREATE ROW POLICY IF NOT EXISTS pol1 ON CLUSTER replicated_cluster ON table1, table2
    FOR SELECT USING id = 1
    TO accountant;

CREATE ROW POLICY p1, p2 ON t1, t2
    FOR SELECT USING id = 1
    TO accountant;

CREATE ROW POLICY pol1 ON CLUSTER cluster1 ON table1, pol2 ON CLUSTER cluster2 ON table2
    USING id = 1;

CREATE ROW POLICY filter ON mydb.local_table IN local_directory USING a < 1000 TO ALL EXCEPT john, mira;

CREATE ROW POLICY p1 ON db.t USING a = 1 ON CLUSTER c;

CREATE ROW POLICY p1 ON t ON CLUSTER c FOR SELECT USING a = 1 TO ALL;

CREATE ROW POLICY p4 ON db.table, p5 ON db2.table2 ON CLUSTER my_cluster
    USING a = b;
