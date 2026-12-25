-- Test FusionPBX VM123 only. Run as postgres after reviewing this file.
-- No CDR rows are read, and no PBX routing table is changed.
\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE
  missing text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='rvm_reader') THEN
    RAISE EXCEPTION 'rvm_reader role is missing';
  END IF;
  SELECT string_agg(w.name || ' (' || w.kind || ')', ', ' ORDER BY w.name) INTO missing
  FROM (VALUES
    ('xml_cdr_uuid','uuid'),('domain_uuid','uuid'),('start_stamp','timestamp with time zone'),
    ('update_date','timestamp with time zone'),('insert_date','timestamp with time zone'),
    ('direction','text'),('answer_stamp','timestamp with time zone'),
    ('end_stamp','timestamp with time zone'),('missed_call','boolean'),
    ('duration','numeric'),('caller_id_number','text'),('caller_destination','text'),
    ('billsec','numeric'),('hangup_cause','text'),('record_path','text'),
    ('record_name','text'),('bridge_uuid','text'),('originating_leg_uuid','uuid'),
    ('destination_number','text')
  ) AS w(name,kind)
  LEFT JOIN information_schema.columns c ON c.table_schema='public'
    AND c.table_name='v_xml_cdr' AND c.column_name=w.name AND c.data_type=w.kind
  WHERE c.column_name IS NULL;
  IF missing IS NOT NULL THEN
    RAISE EXCEPTION 'CDR schema differs: %', missing;
  END IF;
END $$;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='rvm_call_reader') THEN
    CREATE ROLE rvm_call_reader NOLOGIN;
  END IF;
END $$;
GRANT SELECT (xml_cdr_uuid,domain_uuid,start_stamp,update_date,insert_date,
              direction,answer_stamp,end_stamp,missed_call,duration,
              caller_id_number,caller_destination,billsec,hangup_cause,
              record_path,record_name,bridge_uuid,originating_leg_uuid,
              destination_number)
  ON public.v_xml_cdr TO rvm_call_reader;
GRANT SELECT (domain_uuid,extension,enabled)
  ON public.v_extensions TO rvm_call_reader;
GRANT SELECT (domain_uuid,ivr_menu_extension,ivr_menu_enabled)
  ON public.v_ivr_menus TO rvm_call_reader;
GRANT SELECT (domain_uuid,ring_group_extension,ring_group_enabled)
  ON public.v_ring_groups TO rvm_call_reader;
GRANT SELECT (extension_uuid,domain_uuid,extension,enabled,
              forward_all_enabled,forward_all_destination,
              forward_busy_enabled,forward_busy_destination,
              forward_no_answer_enabled,forward_no_answer_destination,
              forward_user_not_registered_enabled,forward_user_not_registered_destination,
              follow_me_uuid,follow_me_enabled)
  ON public.v_extensions TO rvm_call_reader;
GRANT SELECT (domain_uuid,follow_me_uuid,follow_me_enabled,follow_me_ignore_busy)
  ON public.v_follow_me TO rvm_call_reader;
GRANT SELECT (domain_uuid,follow_me_uuid,follow_me_destination_uuid,
              follow_me_destination,follow_me_delay,follow_me_timeout,follow_me_order)
  ON public.v_follow_me_destinations TO rvm_call_reader;
GRANT SELECT (voicemail_uuid,domain_uuid,voicemail_id,voicemail_description,
              voicemail_enabled,greeting_id)
  ON public.v_voicemails TO rvm_call_reader;
GRANT rvm_call_reader TO rvm_reader;
COMMIT;
SELECT 'RVM read-only call, routing and voicemail metadata granted on test PBX' AS result;
