-- Test FusionPBX VM123 only. Removes the new CDR access without changing
-- any pre-existing direct grants to rvm_reader.
\set ON_ERROR_STOP on
BEGIN;
REVOKE rvm_call_reader FROM rvm_reader;
COMMIT;
SELECT 'RVM call reader membership revoked' AS result;
