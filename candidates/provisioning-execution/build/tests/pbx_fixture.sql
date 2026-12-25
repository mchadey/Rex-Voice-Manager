CREATE TABLE v_domains(domain_uuid uuid primary key, domain_name text, domain_parent_uuid uuid,
 domain_description text, domain_enabled boolean);
INSERT INTO v_domains VALUES ('00000000-0000-0000-0000-000000000001','alpha.invalid',null,null,true),
 ('00000000-0000-0000-0000-000000000002','beta.invalid',null,null,true);
CREATE TABLE v_extensions(domain_uuid uuid, extension_uuid uuid, extension text, number_alias text,
 directory_first_name text, directory_last_name text, description text, enabled boolean,
 effective_caller_id_name text, effective_caller_id_number text, outbound_caller_id_name text,
 outbound_caller_id_number text, forward_all_enabled boolean DEFAULT false,
 forward_all_destination text, forward_busy_enabled boolean DEFAULT false,
 forward_busy_destination text, forward_no_answer_enabled boolean DEFAULT false,
 forward_no_answer_destination text, forward_user_not_registered_enabled boolean DEFAULT false,
 forward_user_not_registered_destination text, follow_me_uuid uuid,
 follow_me_enabled boolean DEFAULT false, password text DEFAULT 'never-return');
INSERT INTO v_extensions(domain_uuid,extension_uuid,extension,enabled)
 SELECT domain_uuid,gen_random_uuid(),'101',true FROM v_domains;
CREATE TABLE v_follow_me(domain_uuid uuid,follow_me_uuid uuid,follow_me_enabled boolean,
 follow_me_ignore_busy boolean,dial_string text);
CREATE TABLE v_follow_me_destinations(domain_uuid uuid,follow_me_uuid uuid,
 follow_me_destination_uuid uuid,follow_me_destination text,follow_me_delay numeric,
 follow_me_timeout numeric,follow_me_order numeric,follow_me_prompt text);
CREATE TABLE v_gateways(domain_uuid uuid,gateway_uuid uuid,gateway text,proxy text,register boolean,
 enabled boolean,description text,register_transport text,profile text,expire_seconds int,retry_seconds int,
 channels int,register_proxy text,outbound_proxy text,password text DEFAULT 'never-return');
INSERT INTO v_gateways(domain_uuid,gateway_uuid,gateway,enabled)
 SELECT domain_uuid,gen_random_uuid(),domain_name,true FROM v_domains;
CREATE TABLE v_ring_groups(domain_uuid uuid,ring_group_uuid uuid,ring_group_name text,ring_group_extension text,
 ring_group_strategy text,ring_group_enabled boolean,ring_group_description text,dialplan_uuid uuid,
 ring_group_call_timeout int,ring_group_timeout_app text,ring_group_timeout_data text,
 ring_group_forward_enabled boolean,ring_group_forward_destination text,
 ring_group_caller_id_name text,ring_group_caller_id_number text,
 ring_group_call_screen_enabled boolean,ring_group_call_forward_enabled boolean,ring_group_follow_me_enabled boolean);
INSERT INTO v_ring_groups(domain_uuid,ring_group_uuid,ring_group_name,ring_group_extension,ring_group_enabled)
 SELECT domain_uuid,gen_random_uuid(),domain_name,'201',true FROM v_domains;
CREATE TABLE v_ring_group_destinations(domain_uuid uuid,ring_group_uuid uuid,ring_group_destination_uuid uuid);
CREATE TABLE v_voicemails(domain_uuid uuid,voicemail_uuid uuid,voicemail_id text,
 voicemail_description text,voicemail_enabled boolean,greeting_id numeric,
 voicemail_password text DEFAULT 'never-return',voicemail_mail_to text DEFAULT 'never-return',
 voicemail_file text DEFAULT 'never-return');
INSERT INTO v_voicemails(domain_uuid,voicemail_uuid,voicemail_id,voicemail_description,voicemail_enabled,greeting_id)
 SELECT domain_uuid,gen_random_uuid(),'500','Support mailbox',true,1 FROM v_domains;
CREATE TABLE v_ivr_menus(domain_uuid uuid,ivr_menu_uuid uuid,ivr_menu_name text,ivr_menu_extension text,
 ivr_menu_parent_uuid uuid,dialplan_uuid uuid,ivr_menu_language text,ivr_menu_dialect text,ivr_menu_voice text,
 ivr_menu_greet_long text,ivr_menu_greet_short text,ivr_menu_invalid_sound text,ivr_menu_exit_sound text,
 ivr_menu_timeout int,ivr_menu_exit_app text,ivr_menu_exit_data text,ivr_menu_inter_digit_timeout int,
 ivr_menu_max_failures int,ivr_menu_max_timeouts int,ivr_menu_digit_len int,ivr_menu_direct_dial boolean,
 ivr_menu_ringback text,ivr_menu_cid_prefix text,ivr_menu_context text,ivr_menu_enabled boolean,ivr_menu_description text);
INSERT INTO v_ivr_menus(domain_uuid,ivr_menu_uuid,ivr_menu_name,ivr_menu_extension,ivr_menu_enabled)
 SELECT domain_uuid,gen_random_uuid(),domain_name,'301',true FROM v_domains;
CREATE TABLE v_ivr_menu_options(domain_uuid uuid,ivr_menu_option_uuid uuid,ivr_menu_uuid uuid,
 ivr_menu_option_digits text,ivr_menu_option_action text,ivr_menu_option_param text,ivr_menu_option_order int,
 ivr_menu_option_description text,ivr_menu_option_enabled boolean);

CREATE TABLE v_dialplans(
 dialplan_uuid uuid primary key, domain_uuid uuid,
 dialplan_context text DEFAULT 'public', dialplan_name text DEFAULT 'Fixture dialplan',
 dialplan_number text, dialplan_destination boolean DEFAULT false,
 dialplan_order numeric DEFAULT 1, dialplan_enabled boolean DEFAULT true,
 dialplan_description text DEFAULT 'fixture'
);
CREATE TABLE v_destinations(destination_uuid uuid primary key default gen_random_uuid(),
 domain_uuid uuid, destination_number text, destination_enabled boolean,
 dialplan_uuid uuid, destination_type text, description text default 'never-return');
INSERT INTO v_dialplans SELECT domain_uuid,domain_uuid FROM v_domains;
INSERT INTO v_destinations(domain_uuid,destination_number,destination_enabled,dialplan_uuid,destination_type)
 SELECT domain_uuid,'100',true,domain_uuid,'inbound' FROM v_domains;
INSERT INTO v_destinations(domain_uuid,destination_number,destination_enabled,dialplan_uuid,destination_type)
 SELECT a.domain_uuid,x.num,false,x.plan,x.kind FROM v_domains a CROSS JOIN v_domains b
 CROSS JOIN LATERAL (VALUES ('100',b.domain_uuid,'inbound'),('200',NULL,'inbound'),
 ('300',a.domain_uuid,'outbound')) x(num,plan,kind)
 WHERE a.domain_name='alpha.invalid' AND b.domain_name='beta.invalid';
