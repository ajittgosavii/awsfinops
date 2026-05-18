import json
import asyncio
from config import settings

RUNBOOK_TEMPLATES = {
    "missing_index": {
        "mysql": [
            {"step_num": 1, "title": "Get query execution plan",
             "description": "Run EXPLAIN to see if the optimizer is doing a full table scan.",
             "diagnostic_sql": "EXPLAIN FORMAT=JSON\nSELECT <your_query_here>;",
             "expected_output": "Look for 'type': 'ALL' (full scan). Cost > 10,000 is a red flag."},
            {"step_num": 2, "title": "Check existing indexes",
             "description": "List all indexes on the table and identify gaps.",
             "diagnostic_sql": "SHOW INDEX FROM <table_name>;\n-- OR\nSELECT INDEX_NAME, COLUMN_NAME, SEQ_IN_INDEX\nFROM information_schema.STATISTICS\nWHERE TABLE_SCHEMA = DATABASE()\n  AND TABLE_NAME = '<table_name>'\nORDER BY INDEX_NAME, SEQ_IN_INDEX;",
             "expected_output": "Note which WHERE clause columns have no matching index."},
            {"step_num": 3, "title": "Check table statistics freshness",
             "description": "Stale stats can cause the optimizer to ignore good indexes.",
             "diagnostic_sql": "SELECT TABLE_NAME, TABLE_ROWS, AVG_ROW_LENGTH,\n       UPDATE_TIME, CREATE_TIME\nFROM information_schema.TABLES\nWHERE TABLE_SCHEMA = DATABASE()\n  AND TABLE_NAME = '<table_name>';",
             "expected_output": "UPDATE_TIME should be recent. TABLE_ROWS estimate should be close to COUNT(*)."},
            {"step_num": 4, "title": "Create candidate index",
             "description": "Add a composite index covering the WHERE and ORDER BY columns. Start with the most selective column first.",
             "diagnostic_sql": "-- Analyze column selectivity first:\nSELECT COUNT(DISTINCT col1)/COUNT(*) AS sel_col1,\n       COUNT(DISTINCT col2)/COUNT(*) AS sel_col2\nFROM <table_name>;\n\n-- Create index (use ALGORITHM=INPLACE for online DDL):\nCREATE INDEX idx_<table>_<cols> ON <table_name>(col1, col2)\nALGORITHM=INPLACE, LOCK=NONE;",
             "expected_output": "Index creation should complete without locking. Selectivity > 0.01 is useful."},
            {"step_num": 5, "title": "Verify plan improvement",
             "description": "Re-run EXPLAIN after index creation to confirm the optimizer picks it up.",
             "diagnostic_sql": "EXPLAIN FORMAT=JSON <your_query>;\n-- Verify 'type' changed from 'ALL' to 'ref' or 'range'\n-- Check 'key' field shows new index name",
             "expected_output": "'type' should now be 'ref', 'range', or 'index'. 'rows' estimate should drop significantly."},
            {"step_num": 6, "title": "Update statistics",
             "description": "Force a statistics refresh so the optimizer has accurate data.",
             "diagnostic_sql": "ANALYZE TABLE <table_name>;",
             "expected_output": "Table '<table_name>' Op: analyze Status: OK"},
            {"step_num": 7, "title": "Monitor index usage",
             "description": "Ensure the new index is being used and has no duplicate.",
             "diagnostic_sql": "SELECT * FROM sys.schema_unused_indexes\nWHERE object_schema = DATABASE();\n\nSELECT * FROM sys.schema_redundant_indexes\nWHERE table_schema = DATABASE();",
             "expected_output": "New index should NOT appear in unused_indexes within 24h of production traffic."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Get execution plan from cursor cache",
             "description": "Pull the actual execution plan for the SQL_ID from the shared pool.",
             "diagnostic_sql": "SELECT * FROM TABLE(\n  DBMS_XPLAN.DISPLAY_CURSOR(\n    '<sql_id>', NULL,\n    'ALLSTATS LAST +PEEKED_BINDS'\n  )\n);",
             "expected_output": "Look for TABLE ACCESS FULL. A-Rows vs E-Rows divergence > 10x indicates stale stats."},
            {"step_num": 2, "title": "Check existing indexes",
             "description": "List indexes and their columns for the slow table.",
             "diagnostic_sql": "SELECT INDEX_NAME, INDEX_TYPE, STATUS, UNIQUENESS,\n       LAST_ANALYZED, NUM_ROWS, DISTINCT_KEYS\nFROM DBA_INDEXES\nWHERE TABLE_OWNER = '<schema>'\n  AND TABLE_NAME = '<table>';\n\nSELECT INDEX_NAME, COLUMN_NAME, COLUMN_POSITION\nFROM DBA_IND_COLUMNS\nWHERE TABLE_OWNER = '<schema>'\n  AND TABLE_NAME = '<table>'\nORDER BY INDEX_NAME, COLUMN_POSITION;",
             "expected_output": "Verify no index covers the slow query's WHERE predicate columns."},
            {"step_num": 3, "title": "Create index online",
             "description": "Create index without blocking DML using ONLINE option.",
             "diagnostic_sql": "CREATE INDEX <schema>.idx_<table>_<cols>\nON <schema>.<table>(col1, col2)\nONLINE\nPARALLEL 4\nNOLOGGING;\n\n-- After creation, restore logging and parallel settings:\nALTER INDEX <schema>.idx_<table>_<cols> LOGGING;\nALTER INDEX <schema>.idx_<table>_<cols> NOPARALLEL;",
             "expected_output": "Index created successfully. Check DBA_INDEXES where STATUS = 'VALID'."},
            {"step_num": 4, "title": "Gather fresh statistics",
             "description": "Update table and index statistics so the optimizer uses the new index.",
             "diagnostic_sql": "EXEC DBMS_STATS.GATHER_TABLE_STATS(\n  ownname     => '<schema>',\n  tabname     => '<table>',\n  cascade     => TRUE,\n  method_opt  => 'FOR ALL COLUMNS SIZE AUTO',\n  degree      => 4,\n  no_invalidate => FALSE\n);",
             "expected_output": "Stats gathered. Check DBA_TABLES.LAST_ANALYZED is now current."},
            {"step_num": 5, "title": "Verify plan uses new index",
             "description": "Force hard parse and re-check execution plan.",
             "diagnostic_sql": "-- Flush SQL from shared pool (use carefully on production):\nALTER SYSTEM FLUSH SHARED_POOL;\n\n-- Or use DBMS_SHARED_POOL to flush one cursor:\nEXEC DBMS_SHARED_POOL.PURGE('<address>,<hash_value>', 'C');\n\n-- Re-run EXPLAIN PLAN:\nEXPLAIN PLAN FOR <your_query>;\nSELECT * FROM TABLE(DBMS_XPLAN.DISPLAY);",
             "expected_output": "Plan should now show INDEX RANGE SCAN or INDEX UNIQUE SCAN instead of TABLE ACCESS FULL."},
        ],
    },
    "lock_contention": {
        "mysql": [
            {"step_num": 1, "title": "Identify current blocking transactions",
             "description": "Find which session is holding locks that block others.",
             "diagnostic_sql": "SELECT r.trx_id AS waiting_trx,\n       r.trx_mysql_thread_id AS waiting_thread,\n       r.trx_query AS waiting_query,\n       b.trx_id AS blocking_trx,\n       b.trx_mysql_thread_id AS blocking_thread,\n       b.trx_query AS blocking_query,\n       b.trx_started,\n       TIMESTAMPDIFF(SECOND, b.trx_started, NOW()) AS lock_age_secs\nFROM information_schema.innodb_lock_waits w\nJOIN information_schema.innodb_trx b ON b.trx_id = w.blocking_trx_id\nJOIN information_schema.innodb_trx r ON r.trx_id = w.requesting_trx_id;",
             "expected_output": "Identify the blocking_thread and its blocking_query. Lock age > 30s is critical."},
            {"step_num": 2, "title": "Check sys.innodb_lock_waits for summary",
             "description": "Get a clear summary of who is blocking whom.",
             "diagnostic_sql": "SELECT * FROM sys.innodb_lock_waits\\G",
             "expected_output": "Shows wait_started, wait_age, locked_table, waiting_query, blocking_query."},
            {"step_num": 3, "title": "Kill blocking transaction (if safe)",
             "description": "Terminate the blocking thread to unblock the queue. Verify it's safe before killing.",
             "diagnostic_sql": "-- First confirm the thread:\nSELECT * FROM information_schema.processlist\nWHERE id = <blocking_thread_id>;\n\n-- Kill it:\nKILL <blocking_thread_id>;",
             "expected_output": "Blocked queries should resume immediately."},
            {"step_num": 4, "title": "Review transaction isolation and commit frequency",
             "description": "Identify application patterns that hold locks too long.",
             "diagnostic_sql": "-- Check long-running transactions:\nSELECT trx_id, trx_started,\n       TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS age_secs,\n       trx_rows_locked, trx_rows_modified, trx_query\nFROM information_schema.innodb_trx\nORDER BY age_secs DESC;",
             "expected_output": "Transactions > 30s that lock many rows need application-level fixes."},
            {"step_num": 5, "title": "Configure lock wait timeout",
             "description": "Set a timeout so waiting queries fail fast instead of piling up.",
             "diagnostic_sql": "-- Current setting:\nSHOW VARIABLES LIKE 'innodb_lock_wait_timeout';\n\n-- Recommended (session-level for critical queries):\nSET SESSION innodb_lock_wait_timeout = 10;\n\n-- Global (requires restart or SET GLOBAL):\nSET GLOBAL innodb_lock_wait_timeout = 15;",
             "expected_output": "Set to 10-15s for OLTP workloads. Default 50s is too long."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Find blocking sessions",
             "description": "Identify which session holds the lock.",
             "diagnostic_sql": "SELECT s.sid AS blocking_sid,\n       s.serial#,\n       s.username,\n       s.status,\n       s.logon_time,\n       sq.sql_text AS blocking_sql\nFROM v$lock l\nJOIN v$session s ON s.sid = l.sid\nLEFT JOIN v$sql sq ON s.sql_id = sq.sql_id\nWHERE l.block = 1;",
             "expected_output": "Returns the SID of the blocking session and its current SQL."},
            {"step_num": 2, "title": "Check all lock waiters",
             "description": "See the full chain of waiting sessions.",
             "diagnostic_sql": "SELECT LPAD(' ', 2*LEVEL) || s.sid AS SID_TREE,\n       s.username, s.status, s.wait_class,\n       s.event, l.type, l.id1, l.id2\nFROM v$lock l\nJOIN v$session s ON s.sid = l.sid\nSTART WITH l.block = 1\nCONNECT BY l.id1 = PRIOR l.id1 AND l.id2 = PRIOR l.id2;",
             "expected_output": "Tree view of the entire lock chain. Deep trees mean cascading block."},
            {"step_num": 3, "title": "Kill blocking session",
             "description": "Terminate the blocking session to free the lock.",
             "diagnostic_sql": "-- Get SID and SERIAL# from step 1:\nALTER SYSTEM KILL SESSION '<sid>,<serial#>' IMMEDIATE;",
             "expected_output": "Session terminated. Waiters should proceed."},
        ],
    },
    "bad_join_order": {
        "mysql": [
            {"step_num": 1, "title": "Inspect join execution plan",
             "description": "Get the full EXPLAIN with row estimates and join methods.",
             "diagnostic_sql": "EXPLAIN FORMAT=JSON\nSELECT <your_query>;",
             "expected_output": "Check 'rows' per table. Nested loops with driving table rows > 10,000 is a problem."},
            {"step_num": 2, "title": "Update table statistics",
             "description": "Stale stats cause wrong join order choices.",
             "diagnostic_sql": "ANALYZE TABLE table1, table2, table3;",
             "expected_output": "Verify row counts in SHOW TABLE STATUS match reality after ANALYZE."},
            {"step_num": 3, "title": "Force join order with STRAIGHT_JOIN",
             "description": "Override optimizer join order as a diagnostic test.",
             "diagnostic_sql": "-- Force MySQL to use tables in the order written:\nSELECT STRAIGHT_JOIN\n  t1.col, t2.col\nFROM small_table t1\nJOIN large_table t2 ON t1.id = t2.ref_id\nWHERE t1.status = 'active';",
             "expected_output": "Compare execution time vs original. If faster, optimizer was choosing wrong order."},
            {"step_num": 4, "title": "Check join column indexes",
             "description": "Every join column must be indexed on both sides.",
             "diagnostic_sql": "-- For each join predicate t1.id = t2.ref_id:\nSHOW INDEX FROM table1 WHERE Key_name != 'PRIMARY';\nSHOW INDEX FROM table2 WHERE Key_name != 'PRIMARY';\n\n-- Check cardinality on join columns:\nSELECT COUNT(DISTINCT join_col) / COUNT(*) AS selectivity\nFROM table_name;",
             "expected_output": "Join columns with selectivity < 0.001 may need query redesign not just indexes."},
            {"step_num": 5, "title": "Use optimizer hints for production fix",
             "description": "Add permanent hints if statistics-based fix is insufficient.",
             "diagnostic_sql": "SELECT /*+ JOIN_ORDER(t1, t2) BNL(t2) */\n  t1.col, t2.col\nFROM table1 t1\nJOIN table2 t2 ON t1.id = t2.ref_id;",
             "expected_output": "Hints should produce consistent fast plans across stats updates."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Check execution plan with actual stats",
             "description": "See the plan with actual vs estimated rows.",
             "diagnostic_sql": "SELECT * FROM TABLE(\n  DBMS_XPLAN.DISPLAY_CURSOR('<sql_id>', NULL, 'ALLSTATS LAST ROWS')\n);",
             "expected_output": "Compare A-Rows (actual) vs E-Rows (estimated). Divergence > 10x indicates statistics issue."},
            {"step_num": 2, "title": "Force join order with LEADING hint",
             "description": "Test optimal join order before making permanent changes.",
             "diagnostic_sql": "SELECT /*+ LEADING(t1 t2 t3) USE_NL(t2) USE_HASH(t3) */\n  t1.col, t2.col, t3.col\nFROM table1 t1\nJOIN table2 t2 ON t1.id = t2.ref_id\nJOIN table3 t3 ON t2.id = t3.ref_id\nWHERE t1.status = 'ACTIVE';",
             "expected_output": "If faster, lock in this hint or create a SQL Profile."},
            {"step_num": 3, "title": "Create SQL Plan Baseline",
             "description": "Capture the good plan so it survives stats refreshes.",
             "diagnostic_sql": "-- Capture good plan from cursor cache:\nDECLARE\n  l_plans PLS_INTEGER;\nBEGIN\n  l_plans := DBMS_SPM.LOAD_PLANS_FROM_CURSOR_CACHE(\n    sql_id => '<sql_id>',\n    plan_hash_value => <good_plan_hash>\n  );\n  DBMS_OUTPUT.PUT_LINE('Loaded: ' || l_plans || ' plans');\nEND;\n/",
             "expected_output": "Plan baseline captured. Optimizer will now use only accepted baselines for this SQL."},
        ],
    },
    "stale_statistics": {
        "mysql": [
            {"step_num": 1, "title": "Check statistics age",
             "description": "Find when table statistics were last updated.",
             "diagnostic_sql": "SELECT TABLE_NAME, TABLE_ROWS, AVG_ROW_LENGTH,\n       CREATE_TIME, UPDATE_TIME,\n       ROUND(DATA_LENGTH/1024/1024,1) AS data_mb\nFROM information_schema.TABLES\nWHERE TABLE_SCHEMA = DATABASE()\nORDER BY UPDATE_TIME ASC\nLIMIT 20;",
             "expected_output": "Tables with UPDATE_TIME > 7 days ago AND high DML rate need ANALYZE."},
            {"step_num": 2, "title": "Refresh table statistics",
             "description": "Update statistics for the slow tables.",
             "diagnostic_sql": "ANALYZE TABLE <table1>, <table2>;\n\n-- For InnoDB, also run:\nSET GLOBAL innodb_stats_on_metadata = ON;\nSHOW TABLE STATUS LIKE '<table_name>';\nSET GLOBAL innodb_stats_on_metadata = OFF;",
             "expected_output": "Op: analyze / Status: OK for each table."},
            {"step_num": 3, "title": "Configure auto-statistics",
             "description": "Enable automatic stats maintenance.",
             "diagnostic_sql": "SHOW VARIABLES LIKE 'innodb_stats%';\n\n-- Recommended settings:\nSET GLOBAL innodb_stats_auto_recalc = ON;\nSET GLOBAL innodb_stats_persistent = ON;\nSET GLOBAL innodb_stats_persistent_sample_pages = 20;",
             "expected_output": "innodb_stats_auto_recalc should be ON. Higher sample_pages gives more accurate but slower stats."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Check stale object statistics",
             "description": "Find tables and indexes with stale statistics.",
             "diagnostic_sql": "SELECT OWNER, TABLE_NAME, NUM_ROWS,\n       LAST_ANALYZED,\n       STALE_STATS\nFROM DBA_TAB_STATISTICS\nWHERE STALE_STATS = 'YES'\n  AND OWNER NOT IN ('SYS','SYSTEM')\nORDER BY LAST_ANALYZED ASC\nFETCH FIRST 20 ROWS ONLY;",
             "expected_output": "STALE_STATS = 'YES' rows need immediate DBMS_STATS refresh."},
            {"step_num": 2, "title": "Gather statistics with histogram",
             "description": "Collect table stats including column histograms for skewed data.",
             "diagnostic_sql": "EXEC DBMS_STATS.GATHER_TABLE_STATS(\n  ownname     => '<schema>',\n  tabname     => '<table>',\n  cascade     => TRUE,\n  method_opt  => 'FOR ALL COLUMNS SIZE AUTO',\n  granularity => 'ALL',\n  degree      => DBMS_STATS.AUTO_DEGREE,\n  no_invalidate => FALSE\n);",
             "expected_output": "Stats updated. Verify LAST_ANALYZED in DBA_TABLES is now current timestamp."},
            {"step_num": 3, "title": "Verify execution plan improved",
             "description": "Flush cursor and confirm new plan.",
             "diagnostic_sql": "-- Purge the specific cursor:\nEXEC DBMS_SHARED_POOL.PURGE('<hash_value>,<address>', 'C');\n\n-- Re-check plan:\nSELECT * FROM TABLE(\n  DBMS_XPLAN.DISPLAY_CURSOR('<sql_id>', NULL, 'ALLSTATS LAST')\n);",
             "expected_output": "E-Rows should now be close to A-Rows. Plan should change to index access if appropriate."},
        ],
    },
    "io_bound": {
        "mysql": [
            {"step_num": 1, "title": "Check buffer pool hit rate",
             "description": "Measure what percentage of reads are served from memory.",
             "diagnostic_sql": "SELECT\n  ROUND(100 * (\n    (SELECT VARIABLE_VALUE FROM performance_schema.global_status WHERE VARIABLE_NAME = 'Innodb_buffer_pool_read_requests')\n    - (SELECT VARIABLE_VALUE FROM performance_schema.global_status WHERE VARIABLE_NAME = 'Innodb_buffer_pool_reads')\n  ) / (SELECT VARIABLE_VALUE FROM performance_schema.global_status WHERE VARIABLE_NAME = 'Innodb_buffer_pool_read_requests'), 2)\n  AS buffer_pool_hit_pct;",
             "expected_output": "Healthy: > 99%. Below 95% means buffer pool is too small or data set too large."},
            {"step_num": 2, "title": "Identify hot tables causing I/O",
             "description": "Find which tables generate the most physical I/O.",
             "diagnostic_sql": "SELECT object_schema, object_name,\n       count_read, sum_timer_read/1e12 AS read_latency_s,\n       count_write, sum_timer_write/1e12 AS write_latency_s\nFROM performance_schema.table_io_waits_summary_by_table\nWHERE object_schema NOT IN ('mysql','performance_schema','information_schema')\nORDER BY sum_timer_read DESC\nLIMIT 10;",
             "expected_output": "Tables with high read_latency_s are I/O hotspots — candidates for covering indexes."},
            {"step_num": 3, "title": "Check for SELECT * patterns",
             "description": "Wide rows amplify I/O. Find queries reading unnecessary columns.",
             "diagnostic_sql": "SELECT DIGEST_TEXT, COUNT_STAR, AVG_TIMER_WAIT/1e9 AS avg_ms\nFROM performance_schema.events_statements_summary_by_digest\nWHERE DIGEST_TEXT LIKE '%SELECT *%'\n  AND SCHEMA_NAME = DATABASE()\nORDER BY AVG_TIMER_WAIT DESC\nLIMIT 10;",
             "expected_output": "Replace SELECT * with specific columns to reduce row width and I/O."},
            {"step_num": 4, "title": "Review innodb_buffer_pool_size",
             "description": "Verify buffer pool allocation relative to working data set.",
             "diagnostic_sql": "SHOW VARIABLES LIKE 'innodb_buffer_pool_size';\n\n-- Recommended: 70-80% of available RAM\n-- Check working set size:\nSELECT ROUND(SUM(DATA_LENGTH + INDEX_LENGTH)/1024/1024/1024, 2) AS total_gb\nFROM information_schema.TABLES\nWHERE TABLE_SCHEMA = DATABASE();",
             "expected_output": "If total_gb > buffer_pool_size, consider increasing or adding read replicas."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Check buffer cache hit ratio",
             "description": "Verify physical I/O rate vs logical reads.",
             "diagnostic_sql": "SELECT\n  ROUND(100 * (1 - phys.value / (log.value + phys.value)), 2) AS buffer_hit_pct\nFROM\n  (SELECT value FROM v$sysstat WHERE name = 'physical reads') phys,\n  (SELECT value FROM v$sysstat WHERE name = 'db block gets') log;",
             "expected_output": "Target > 99%. If below 95%, buffer cache is undersized."},
            {"step_num": 2, "title": "Find top physical-read SQL",
             "description": "Identify SQL driving the most physical I/O.",
             "diagnostic_sql": "SELECT sql_id, disk_reads, buffer_gets,\n       ROUND(disk_reads/NULLIF(executions,0)) AS disk_per_exec,\n       SUBSTR(sql_text,1,100) AS sql_text\nFROM v$sql\nWHERE disk_reads > 1000\nORDER BY disk_reads DESC\nFETCH FIRST 10 ROWS ONLY;",
             "expected_output": "Focus on SQL with disk_per_exec > 1000 for optimization."},
        ],
    },
    "parameter_sniffing": {
        "mysql": [
            {"step_num": 1, "title": "Check query plan variability",
             "description": "Look for the same digest with very different execution times.",
             "diagnostic_sql": "SELECT DIGEST_TEXT,\n       COUNT_STAR AS executions,\n       ROUND(MIN_TIMER_WAIT/1e9,1) AS min_ms,\n       ROUND(MAX_TIMER_WAIT/1e9,1) AS max_ms,\n       ROUND(AVG_TIMER_WAIT/1e9,1) AS avg_ms,\n       ROUND(STDDEV_TIMER_WAIT/1e9,1) AS stddev_ms\nFROM performance_schema.events_statements_summary_by_digest\nWHERE SCHEMA_NAME = DATABASE()\n  AND COUNT_STAR > 10\nHAVING max_ms > 10 * min_ms\nORDER BY max_ms DESC\nLIMIT 10;",
             "expected_output": "max_ms >> min_ms (e.g., 10x ratio) for the same query indicates plan instability."},
            {"step_num": 2, "title": "Check optimizer_switch settings",
             "description": "MySQL may need histogram-based optimization enabled.",
             "diagnostic_sql": "SHOW VARIABLES LIKE 'optimizer_switch';\n\n-- Enable histogram usage (MySQL 8.0+):\nSET GLOBAL optimizer_switch = 'condition_fanout_filter=on';\n\n-- Create histograms on skewed columns:\nANALYZE TABLE <table> UPDATE HISTOGRAM ON skewed_col WITH 256 BUCKETS;",
             "expected_output": "Histograms on skewed columns help the optimizer choose consistent plans."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Identify bind peeking issues",
             "description": "Check if the plan was compiled for an outlier bind value.",
             "diagnostic_sql": "SELECT sql_id, plan_hash_value,\n       executions, elapsed_time/1e6 AS elapsed_s,\n       rows_processed,\n       ROUND(elapsed_time/NULLIF(executions,0)/1e6, 3) AS secs_per_exec\nFROM v$sql\nWHERE sql_id = '<sql_id>'\nORDER BY last_active_time DESC;",
             "expected_output": "Multiple plan_hash_values for the same sql_id confirms plan instability."},
            {"step_num": 2, "title": "Enable adaptive cursor sharing",
             "description": "ACS allows Oracle to maintain multiple plans per cursor.",
             "diagnostic_sql": "-- Check ACS status:\nSELECT sql_id, is_bind_sensitive, is_bind_aware\nFROM v$sql\nWHERE sql_id = '<sql_id>';\n\n-- Enable (if not already):\nALTER SYSTEM SET \"_optimizer_adaptive_cursor_sharing\" = TRUE;",
             "expected_output": "IS_BIND_AWARE = 'Y' means Oracle will choose plans based on bind value distribution."},
        ],
    },
    "missing_bind_variables": {
        "mysql": [
            {"step_num": 1, "title": "Find queries with literal values",
             "description": "Identify queries not using prepared statements or bind parameters.",
             "diagnostic_sql": "SELECT LEFT(DIGEST_TEXT, 80) AS query_pattern,\n       COUNT_STAR AS executions,\n       SUM_CREATED_TMP_TABLES,\n       ROUND(AVG_TIMER_WAIT/1e9,2) AS avg_ms\nFROM performance_schema.events_statements_summary_by_digest\nWHERE SCHEMA_NAME = DATABASE()\n  AND DIGEST_TEXT REGEXP '[0-9]{4,}'\nORDER BY COUNT_STAR DESC\nLIMIT 20;",
             "expected_output": "High COUNT_STAR with literal numbers in query text = application not using bind params."},
            {"step_num": 2, "title": "Check parse rate in application",
             "description": "High COM_STMT_PREPARE without reuse indicates re-parsing.",
             "diagnostic_sql": "SHOW GLOBAL STATUS LIKE 'Com_stmt%';\nSHOW GLOBAL STATUS LIKE 'Com_select';\nSHOW GLOBAL STATUS LIKE 'Prepared_stmt_count';",
             "expected_output": "Com_stmt_execute / Com_stmt_prepare ratio should be > 5 for proper reuse."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Find non-shared cursors (literals)",
             "description": "Identify SQL statements with many similar versions.",
             "diagnostic_sql": "SELECT SUBSTR(sql_text,1,60) AS sql_sample,\n       COUNT(*) AS versions,\n       SUM(executions) AS total_exec\nFROM v$sql\nWHERE parsing_schema_name NOT IN ('SYS','SYSTEM')\nGROUP BY SUBSTR(sql_text,1,60)\nHAVING COUNT(*) > 10\nORDER BY COUNT(*) DESC\nFETCH FIRST 20 ROWS ONLY;",
             "expected_output": "High 'versions' for similar SQL = application using literals instead of bind variables."},
            {"step_num": 2, "title": "Enable cursor sharing (temporary fix)",
             "description": "Force Oracle to rewrite literals as bind variables — use as temporary fix only.",
             "diagnostic_sql": "-- Check current setting:\nSHOW PARAMETER cursor_sharing;\n\n-- Temporary mitigation:\nALTER SYSTEM SET cursor_sharing = FORCE;  -- or SIMILAR\n\n-- NOTE: Permanent fix is to update application code to use bind variables.",
             "expected_output": "Library cache hit ratio should improve. Long-term: fix application code."},
        ],
    },
    "temp_space_pressure": {
        "mysql": [
            {"step_num": 1, "title": "Check temp table usage",
             "description": "Identify if queries are spilling sorts/groups to disk.",
             "diagnostic_sql": "SHOW GLOBAL STATUS LIKE 'Created_tmp%';\n-- Created_tmp_disk_tables / Created_tmp_tables ratio > 0.1 = problem\n\nSHOW VARIABLES LIKE 'tmp_table_size';\nSHOW VARIABLES LIKE 'max_heap_table_size';",
             "expected_output": "If Created_tmp_disk_tables > 10% of Created_tmp_tables, increase tmp_table_size."},
            {"step_num": 2, "title": "Optimize sort operations",
             "description": "Reduce sort buffer requirements and add indexes for ORDER BY.",
             "diagnostic_sql": "SHOW VARIABLES LIKE 'sort_buffer_size';\n\n-- Check which queries create tmp tables:\nSELECT DIGEST_TEXT, SUM_CREATED_TMP_TABLES,\n       SUM_CREATED_TMP_DISK_TABLES\nFROM performance_schema.events_statements_summary_by_digest\nWHERE SUM_CREATED_TMP_DISK_TABLES > 0\n  AND SCHEMA_NAME = DATABASE()\nORDER BY SUM_CREATED_TMP_DISK_TABLES DESC\nLIMIT 10;",
             "expected_output": "Queries with SUM_CREATED_TMP_DISK_TABLES > 0 need indexes on GROUP BY / ORDER BY columns."},
        ],
        "oracle": [
            {"step_num": 1, "title": "Check temp space usage",
             "description": "See which sessions and SQL are consuming temp tablespace.",
             "diagnostic_sql": "SELECT s.sid, s.serial#, s.username, s.status,\n       u.tablespace, u.blocks * 8 / 1024 AS mb_used,\n       sq.sql_text\nFROM v$sort_usage u\nJOIN v$session s ON s.saddr = u.session_addr\nLEFT JOIN v$sql sq ON sq.sql_id = s.sql_id\nORDER BY u.blocks DESC;",
             "expected_output": "Sessions using > 1GB of temp are candidates for query optimization."},
            {"step_num": 2, "title": "Add indexes for sort avoidance",
             "description": "Index ORDER BY and GROUP BY columns to eliminate sort operations.",
             "diagnostic_sql": "-- Check for SORT operations in plan:\nSELECT * FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR('<sql_id>', NULL, 'ALLSTATS LAST'));\n-- Look for: SORT ORDER BY, SORT GROUP BY, HASH GROUP BY\n\n-- If sorting on non-indexed column, create index:\nCREATE INDEX idx_sort_col ON <table>(<order_col>) ONLINE;",
             "expected_output": "Execution plan should change from SORT to INDEX RANGE SCAN for sorted queries."},
        ],
    },
}

COMM_TEMPLATES = {
    "incident_notification": {
        "subject": "DB Performance Incident — {db_name} | {severity} | Action Required",
        "body": """Hi Team,

We are experiencing a database performance incident on {db_name} that is impacting application response times.

INCIDENT SUMMARY
----------------
Database   : {db_name}
Severity   : {severity}
Detected   : {timestamp}
Impact     : Top {query_count} queries running {x}x slower than baseline

TOP ISSUES IDENTIFIED
---------------------
{issue_list}

IMMEDIATE ACTIONS TAKEN
-----------------------
- Performance Insights data captured and under analysis
- DBA team notified
- Application team alerted

NEXT UPDATE
-----------
We will provide an update in 30 minutes or sooner if resolved.

Please direct questions to the DBA on-call.

Regards,
Database Operations Team""",
    },
    "dba_escalation": {
        "subject": "URGENT: DBA Escalation — {db_name} | {severity} Slow Queries",
        "body": """DBA Team,

Escalating the following database performance issues for immediate attention.

DATABASE DETAILS
----------------
Instance   : {db_name}
Version    : {db_version}
Source     : {source_format}
Timestamp  : {timestamp}

QUERY ANALYSIS SUMMARY
-----------------------
Total Queries Analyzed : {query_count}
Overall Severity       : {severity}
Primary Root Causes    : {root_causes}

TOP AFFECTED QUERIES
--------------------
{classified_queries_summary}

RECOMMENDED ACTIONS
-------------------
{action_list}

DIAGNOSTIC RUNBOOKS
-------------------
Full step-by-step runbooks with diagnostic SQL are available in the DB Perf Agent dashboard.
Session ID: {session_id}

Please action the CRITICAL items within 30 minutes.

Thanks,
Automated DB Triage System""",
    },
    "developer_fix_request": {
        "subject": "Action Required: Query Optimization — {db_name} | {root_cause}",
        "body": """Hi Development Team,

Our database performance analysis has identified queries in your application that require optimization.

PROBLEM STATEMENT
-----------------
Database: {db_name}
Issue Type: {root_cause_label}
Impact: Queries consuming {db_time_pct}% of total database time

AFFECTED QUERIES
----------------
{query_details}

ROOT CAUSE
----------
{root_cause_explanation}

RECOMMENDED CODE CHANGES
-------------------------
{immediate_actions}

ACCEPTANCE CRITERIA
-------------------
1. EXPLAIN output shows index use (no full table scans)
2. Average query latency < {target_ms}ms
3. Rows examined / rows returned ratio < 100

URGENCY
-------
Severity: {severity}
Please target a fix in the next sprint.

Runbook and diagnostic queries available in DB Perf Agent (Session: {session_id}).

Thanks,
Database Performance Engineering""",
    },
    "post_incident_summary": {
        "subject": "Post-Incident Summary — DB Performance | {db_name} | {date}",
        "body": """POST-INCIDENT SUMMARY
=====================

INCIDENT DETAILS
----------------
Database  : {db_name}
Date      : {date}
Duration  : {duration}
Severity  : {severity}
Session ID: {session_id}

EXECUTIVE SUMMARY
-----------------
{exec_summary}

ROOT CAUSE ANALYSIS
-------------------
Primary Cause : {primary_root_cause}
Contributing  : {secondary_causes}

Detailed Analysis:
{detailed_analysis}

IMPACT
------
- {query_count} queries identified as performance bottlenecks
- Top query consuming {top_db_time_pct}% of total database time
- Estimated user impact: elevated response times on affected endpoints

RESOLUTION ACTIONS
------------------
{resolution_steps}

PREVENTIVE MEASURES
-------------------
1. Implement automated weekly statistics refresh (ANALYZE TABLE / DBMS_STATS)
2. Add Performance Insights alerts for DB Load > 2x baseline
3. Add slow query log threshold of 1000ms
4. Schedule quarterly query review using DB Perf Agent

LESSONS LEARNED
---------------
{lessons_learned}

Next review scheduled: {next_review_date}

Prepared by: DB Performance Engineering
Tool Used: DB Perf AI Agent (dbperf.aieksops.com)""",
    },
}


def build_mock_comm_templates(state: dict) -> list:
    db_name = state.get("db_name") or "prod-db"
    db_version = state.get("db_version") or "unknown"
    source = state.get("source_format") or "rds_pi"
    severity = state.get("overall_severity") or "HIGH"
    classified = state.get("classified_queries") or []
    session_id = state.get("session_id") or "N/A"
    query_count = len(classified)
    root_causes = state.get("top_root_causes") or []

    from datetime import datetime
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    today = datetime.utcnow().strftime("%Y-%m-%d")

    issue_list = "\n".join(
        f"  {i+1}. Rank {c['query']['rank']}: {c['root_cause'].replace('_',' ').title()} ({c['severity']}) — {c['summary'][:80]}"
        for i, c in enumerate(classified[:5])
    )
    action_list = "\n".join(
        f"  - {a}" for c in classified[:3] for a in c.get("immediate_actions", [])[:2]
    )
    classified_summary = "\n".join(
        f"  Rank {c['query']['rank']} | {c['query']['sql_id']} | {c['root_cause'].replace('_',' ').title()} | {c['severity']} | {c['summary'][:60]}"
        for c in classified[:5]
    )
    primary_cause = root_causes[0].replace("_", " ").title() if root_causes else "Mixed"
    secondary_causes = ", ".join(rc.replace("_", " ").title() for rc in root_causes[1:3]) or "None"

    templates = []
    for ttype, tmpl in COMM_TEMPLATES.items():
        subj = tmpl["subject"].format(
            db_name=db_name, severity=severity, timestamp=now,
            date=today, root_cause=primary_cause,
        )
        body = tmpl["body"].format(
            db_name=db_name, db_version=db_version, severity=severity,
            timestamp=now, query_count=query_count,
            issue_list=issue_list or "  (see session for details)",
            action_list=action_list or "  (see runbooks for details)",
            root_causes=", ".join(root_causes) or "mixed",
            classified_queries_summary=classified_summary,
            source_format=source.upper().replace("_", " "),
            session_id=session_id, date=today, duration="~30 min",
            x="3-10", target_ms="200",
            root_cause_label=primary_cause,
            root_cause_explanation=classified[0]["summary"] if classified else "See session for details.",
            query_details=classified_summary,
            db_time_pct=f"{classified[0]['query']['db_time_pct']:.1f}" if classified else "N/A",
            immediate_actions="\n".join(f"  - {a}" for a in (classified[0].get("immediate_actions", []) if classified else [])),
            primary_root_cause=primary_cause,
            secondary_causes=secondary_causes,
            top_db_time_pct=f"{classified[0]['query']['db_time_pct']:.1f}" if classified else "N/A",
            exec_summary=f"Database performance issue on {db_name} caused by {primary_cause}. {query_count} queries identified.",
            detailed_analysis=issue_list or "(see session for details)",
            resolution_steps=action_list or "(see runbooks for details)",
            lessons_learned=f"1. {primary_cause.replace('_',' ').title()} issues can be caught earlier with automated stats monitoring.\n2. Daily Performance Insights review recommended.",
            next_review_date="Within 7 days",
        )
        templates.append({"template_type": ttype, "subject": subj, "body": body})

    return templates


async def runbook_node(state: dict) -> dict:
    classified = state.get("classified_queries") or []
    if not classified:
        return {"runbooks": {}, "comm_templates": [], "runbook_error": "No classified queries", "completed": True, "status": "completed"}

    source = state.get("source_format") or "rds_pi"
    platform = "oracle" if source == "oracle_awr" else "mysql"

    if state.get("mock_mode") or settings.mock_mode:
        root_causes = list(dict.fromkeys(c["root_cause"] for c in classified))
        runbooks = {}
        for rc in root_causes:
            template = RUNBOOK_TEMPLATES.get(rc, {})
            steps = template.get(platform) or template.get("mysql") or []
            runbooks[rc] = steps

        comm_templates = build_mock_comm_templates(state)
        return {
            "runbooks": runbooks,
            "comm_templates": comm_templates,
            "runbook_error": None,
            "completed": True,
            "status": "completed",
        }

    # Real OpenAI mode
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.openai_api_key)

        root_causes = list(dict.fromkeys(c["root_cause"] for c in classified))
        db_name = state.get("db_name") or "database"

        runbook_system = f"""You are a senior DBA writing diagnostic runbooks for {platform} databases.
For each root cause, return a JSON object:
{{"steps": [{{"step_num": 1, "title": "...", "description": "...", "diagnostic_sql": "...", "expected_output": "..."}}]}}
Include 5-7 steps with real {platform.upper()} SQL. Be specific and executable."""

        async def get_runbook(rc: str) -> tuple:
            prompt = f"Write a runbook for: {rc.replace('_',' ')} on {db_name} ({platform}). Context: {[c['summary'] for c in classified if c['root_cause'] == rc]}"
            for attempt in range(3):
                try:
                    resp = await client.chat.completions.create(
                        model=settings.openai_model,
                        messages=[{"role": "system", "content": runbook_system}, {"role": "user", "content": prompt}],
                        response_format={"type": "json_object"},
                        temperature=0.2,
                        timeout=45,
                    )
                    data = json.loads(resp.choices[0].message.content)
                    return rc, data.get("steps", [])
                except Exception:
                    if attempt == 2:
                        # Fall back to mock
                        tmpl = RUNBOOK_TEMPLATES.get(rc, {})
                        return rc, tmpl.get(platform) or tmpl.get("mysql") or []
                    await asyncio.sleep(2 ** attempt)

        results = await asyncio.gather(*[get_runbook(rc) for rc in root_causes])
        runbooks = {rc: steps for rc, steps in results}

        # Comm templates
        comm_tmpl_prompt = f"""Generate 4 communication templates for a DB incident on {db_name}.
Issues: {[c['summary'] for c in classified[:3]]}
Severity: {state.get('overall_severity')}
Return JSON: {{"templates": [{{"template_type": "incident_notification|dba_escalation|developer_fix_request|post_incident_summary", "subject": "...", "body": "..."}}]}}"""

        try:
            comm_resp = await client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {"role": "system", "content": "You are a technical writer creating professional DB incident communication templates."},
                    {"role": "user", "content": comm_tmpl_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
                timeout=45,
            )
            comm_data = json.loads(comm_resp.choices[0].message.content)
            comm_templates = comm_data.get("templates", [])
        except Exception:
            comm_templates = build_mock_comm_templates(state)

        return {
            "runbooks": runbooks,
            "comm_templates": comm_templates,
            "runbook_error": None,
            "completed": True,
            "status": "completed",
        }

    except Exception as e:
        # Fallback to mock
        root_causes = list(dict.fromkeys(c["root_cause"] for c in classified))
        runbooks = {}
        for rc in root_causes:
            tmpl = RUNBOOK_TEMPLATES.get(rc, {})
            runbooks[rc] = tmpl.get(platform) or tmpl.get("mysql") or []
        return {
            "runbooks": runbooks,
            "comm_templates": build_mock_comm_templates(state),
            "runbook_error": f"AI runbook failed ({e}), using templates",
            "completed": True,
            "status": "completed",
        }
