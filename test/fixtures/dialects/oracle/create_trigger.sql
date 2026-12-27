CREATE OR REPLACE TRIGGER t
  BEFORE
    INSERT OR
    UPDATE OF salary, department_id OR
    DELETE
  ON employees
BEGIN
  CASE
    WHEN INSERTING THEN
      DBMS_OUTPUT.PUT_LINE('Inserting');
    WHEN UPDATING('salary') THEN
      DBMS_OUTPUT.PUT_LINE('Updating salary');
    WHEN UPDATING('department_id') THEN
      DBMS_OUTPUT.PUT_LINE('Updating department ID');
    WHEN DELETING THEN
      DBMS_OUTPUT.PUT_LINE('Deleting');
  END CASE;
END;
/

CREATE OR REPLACE TRIGGER order_info_insert
   INSTEAD OF INSERT ON order_info
   DECLARE
     duplicate_info EXCEPTION;
     PRAGMA EXCEPTION_INIT (duplicate_info, -00001);
   BEGIN
     INSERT INTO customers
       (customer_id, cust_last_name, cust_first_name)
     VALUES (
     :new.customer_id,
     :new.cust_last_name,
     :new.cust_first_name);
   INSERT INTO orders (order_id, order_date, customer_id)
   VALUES (
     :new.order_id,
     :new.order_date,
     :new.customer_id);
   EXCEPTION
     WHEN duplicate_info THEN
       RAISE_APPLICATION_ERROR (
         num=> -20107,
         msg=> 'Duplicate customer or order ID');
   END order_info_insert;
/

CREATE OR REPLACE TRIGGER dept_emplist_tr
  INSTEAD OF INSERT ON NESTED TABLE emplist OF dept_view
  REFERENCING NEW AS Employee
              PARENT AS Department
  FOR EACH ROW
BEGIN
  -- Insert on nested table translates to insert on base table:
  INSERT INTO employees (
    employee_id,
    last_name,
    email,
    hire_date,
    job_id,
    salary,
    department_id
  )
  VALUES (
    :Employee.emp_id,                      -- employee_id
    :Employee.lastname,                    -- last_name
    :Employee.lastname || '@example.com',  -- email
    SYSDATE,                               -- hire_date
    :Employee.job,                         -- job_id
    :Employee.sal,                         -- salary
    :Department.department_id              -- department_id
  );
END;
/

CREATE OR REPLACE TRIGGER maintain_employee_salaries
  FOR UPDATE OF salary ON employees
    COMPOUND TRIGGER

-- Declarative Part:
-- Choose small threshhold value to show how example works:
  threshhold CONSTANT SIMPLE_INTEGER := 7;

  TYPE salaries_t IS TABLE OF employee_salaries%ROWTYPE INDEX BY SIMPLE_INTEGER;
  salaries  salaries_t;
  idx       SIMPLE_INTEGER := 0;

  PROCEDURE flush_array IS
    n CONSTANT SIMPLE_INTEGER := salaries.count();
  BEGIN
    FORALL j IN 1..n
      INSERT INTO employee_salaries VALUES salaries(j);
    salaries.delete();
    idx := 0;
    DBMS_OUTPUT.PUT_LINE('Flushed ' || n || ' rows');
  END flush_array;

  -- AFTER EACH ROW Section:

  AFTER EACH ROW IS
  BEGIN
    idx := idx + 1;
    salaries(idx).employee_id := :NEW.employee_id;
    salaries(idx).change_date := SYSTIMESTAMP;
    salaries(idx).salary := :NEW.salary;
    IF idx >= threshhold THEN
      flush_array();
    END IF;
  END AFTER EACH ROW;

  -- AFTER STATEMENT Section:

  AFTER STATEMENT IS
  BEGIN
    flush_array();
  END AFTER STATEMENT;
END maintain_employee_salaries;
/

CREATE OR REPLACE TRIGGER insert_or_update_trigger
BEFORE INSERT OR UPDATE ON your_table_name
FOR EACH ROW
BEGIN
    IF INSERTING THEN
        :new.created_at := CURRENT_TIMESTAMP;
    ELSIF UPDATING THEN
        :new.updated_at := CURRENT_TIMESTAMP;
    END IF;
END;
/

-- Row-level declarations with trigger predicates and pseudorecord references.
CREATE OR REPLACE TRIGGER audit_product_changes
    FOR INSERT OR DELETE ON products
    COMPOUND TRIGGER
    AFTER EACH ROW IS
        v_product_id NUMBER;
        v_actor VARCHAR2(64);
    BEGIN
        v_product_id := NVL(:NEW.product_id, :OLD.product_id);
        v_actor := SYS_CONTEXT('USERENV', 'CLIENT_IDENTIFIER');
        IF INSERTING THEN
            INSERT INTO product_audit (product_id, action, changed_by)
            VALUES (v_product_id, 'INSERT', v_actor);
        ELSIF DELETING THEN
            INSERT INTO product_audit (product_id, action, changed_by)
            VALUES (v_product_id, 'DELETE', v_actor);
        END IF;
    END AFTER EACH ROW;
END audit_product_changes;
/

-- Shared declarations and local declarations in all four timing sections.
CREATE OR REPLACE TRIGGER track_inventory_changes
    FOR UPDATE OF quantity ON inventory
    COMPOUND TRIGGER
    v_rows NUMBER := 0;

    BEFORE STATEMENT IS
        c_initial CONSTANT NUMBER := 0;
    BEGIN
        v_rows := c_initial;
    END BEFORE STATEMENT;

    BEFORE EACH ROW IS
        v_quantity inventory.quantity%TYPE;
    BEGIN
        v_quantity := :NEW.quantity;
        IF v_quantity IS NULL THEN
            :NEW.quantity := 0;
        END IF;
    END BEFORE EACH ROW;

    AFTER EACH ROW IS
        v_delta NUMBER DEFAULT 0;
    BEGIN
        v_delta := :NEW.quantity - :OLD.quantity;
        v_rows := v_rows + 1;
        INSERT INTO inventory_audit (item_id, quantity_change)
        VALUES (:NEW.item_id, v_delta);
    END AFTER EACH ROW;

    AFTER STATEMENT IS
        v_message VARCHAR2(100);
    BEGIN
        v_message := 'Rows changed: ' || v_rows;
        DBMS_OUTPUT.PUT_LINE(v_message);
    END AFTER STATEMENT;
END track_inventory_changes;
/

-- Alternate sections without declarations and sections with local subprograms.
CREATE OR REPLACE TRIGGER normalize_inventory_quantity
    FOR INSERT ON inventory
    COMPOUND TRIGGER
    BEFORE STATEMENT IS
    BEGIN
        BEGIN
            NULL;
        END;
    END BEFORE STATEMENT;

    BEFORE EACH ROW IS
        v_quantity NUMBER;

        PROCEDURE remember_quantity(p_quantity IN NUMBER) IS
            v_value NUMBER := p_quantity;
        BEGIN
            v_quantity := v_value;
        END remember_quantity;

        FUNCTION normalize_quantity(p_quantity IN NUMBER) RETURN NUMBER IS
            v_result NUMBER;
        BEGIN
            v_result := CASE WHEN p_quantity < 0 THEN 0 ELSE p_quantity END;
            RETURN v_result;
        END normalize_quantity;
    BEGIN
        remember_quantity(normalize_quantity(:NEW.quantity));
        :NEW.quantity := v_quantity;
    END BEFORE EACH ROW;

    AFTER EACH ROW IS
    BEGIN
        NULL;
    END AFTER EACH ROW;

    AFTER STATEMENT IS
        v_message VARCHAR2(100) := 'Inventory normalized';
    BEGIN
        DBMS_OUTPUT.PUT_LINE(v_message);
    END AFTER STATEMENT;
END normalize_inventory_quantity;
/

-- Local cursor, record, collection, REF CURSOR, and anchored row declarations.
CREATE OR REPLACE TRIGGER summarize_inventory
    FOR UPDATE ON inventory
    COMPOUND TRIGGER
    AFTER STATEMENT IS
        CURSOR item_cursor IS
            SELECT item_id, quantity FROM inventory;
        TYPE item_record IS RECORD (
            item_id NUMBER,
            quantity inventory.quantity%TYPE
        );
        TYPE quantity_list IS TABLE OF NUMBER INDEX BY PLS_INTEGER;
        TYPE item_cursor_type IS REF CURSOR RETURN inventory%ROWTYPE;
        v_item inventory%ROWTYPE;
        v_record item_record;
        v_quantities quantity_list;
        v_cursor item_cursor_type;
    BEGIN
        OPEN item_cursor;
        FETCH item_cursor INTO v_record;
        CLOSE item_cursor;
        v_item.quantity := v_record.quantity;
        v_quantities(1) := v_item.quantity;
        OPEN v_cursor FOR SELECT * FROM inventory;
        CLOSE v_cursor;
    END AFTER STATEMENT;
END summarize_inventory;
/

-- Nested bodies and CASE expressions must stay inside their timing section.
CREATE OR REPLACE TRIGGER audit_inventory_summary
    FOR UPDATE ON inventory
    COMPOUND TRIGGER
    AFTER STATEMENT IS
        v_count NUMBER;
    BEGIN
        DECLARE
            v_total NUMBER;
        BEGIN
            SELECT CASE WHEN COUNT(*) > 0 THEN 1 ELSE 0 END
            INTO v_total FROM inventory;
            v_count := v_total;
        END;
        IF v_count > 0 THEN
            INSERT INTO inventory_summary (status)
            VALUES (CASE WHEN v_count = 1 THEN 'ACTIVE' ELSE 'EMPTY' END);
        ELSE
            BEGIN
                NULL;
            END;
        END IF;
        UPDATE inventory_summary
        SET status = CASE WHEN v_count > 0 THEN 'ACTIVE' ELSE 'EMPTY' END;
    END AFTER STATEMENT;
END audit_inventory_summary;
/

-- Exception handlers in all four timing sections, including nested handlers.
CREATE OR REPLACE TRIGGER validate_inventory_changes
    FOR INSERT OR UPDATE ON inventory
    COMPOUND TRIGGER
    v_count NUMBER := 0;
    invalid_quantity EXCEPTION;

    BEFORE STATEMENT IS
    BEGIN
        SELECT CASE WHEN COUNT(*) > 0 THEN 1 ELSE 0 END
        INTO v_count FROM inventory;
    EXCEPTION
        WHEN OTHERS THEN
            RAISE;
    END BEFORE STATEMENT;

    BEFORE EACH ROW IS
    BEGIN
        IF :NEW.quantity < 0 THEN
            RAISE invalid_quantity;
        END IF;
    EXCEPTION
        WHEN invalid_quantity THEN
            :NEW.quantity := 0;
    END BEFORE EACH ROW;

    AFTER EACH ROW IS
    BEGIN
        INSERT INTO inventory_audit (item_id, status)
        VALUES (:NEW.item_id,
                CASE WHEN :NEW.quantity > 0 THEN 'AVAILABLE' ELSE 'EMPTY' END);
    EXCEPTION
        WHEN DUP_VAL_ON_INDEX OR VALUE_ERROR THEN
            NULL;
        WHEN OTHERS THEN
            BEGIN
                INSERT INTO inventory_errors (item_id, message)
                VALUES (:NEW.item_id, 'Audit failed');
            EXCEPTION
                WHEN OTHERS THEN NULL;
            END;
            RAISE;
    END AFTER EACH ROW;

    AFTER STATEMENT IS
    BEGIN
        UPDATE inventory_summary
        SET status = CASE WHEN v_count > 0 THEN 'ACTIVE' ELSE 'EMPTY' END;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            INSERT INTO inventory_summary (status) VALUES ('EMPTY');
        WHEN OTHERS THEN
            DBMS_OUTPUT.PUT_LINE('Summary failed');
            RAISE;
    END AFTER STATEMENT;
END validate_inventory_changes;
/

-- A handler must stop before the following section without a handler.
CREATE OR REPLACE TRIGGER audit_product_inserts
    FOR INSERT ON products
    COMPOUND TRIGGER
    AFTER EACH ROW IS
    BEGIN
        INSERT INTO product_audit (product_id) VALUES (:NEW.product_id);
    EXCEPTION
        WHEN OTHERS THEN NULL;
    END AFTER EACH ROW;

    AFTER STATEMENT IS
    BEGIN
        NULL;
    END AFTER STATEMENT;
END audit_product_inserts;
/

-- Compound triggers on noneditioning views use INSTEAD OF EACH ROW.
CREATE OR REPLACE TRIGGER insert_product_view
    FOR INSERT ON product_view
    COMPOUND TRIGGER
    INSTEAD OF EACH ROW IS
    BEGIN
        INSERT INTO products (product_id) VALUES (:NEW.product_id);
    EXCEPTION
        WHEN DUP_VAL_ON_INDEX THEN
            RAISE;
    END INSTEAD OF EACH ROW;
END insert_product_view;
/
