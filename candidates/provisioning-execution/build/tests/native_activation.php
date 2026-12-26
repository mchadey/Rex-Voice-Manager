<?php
declare(strict_types=1);
require $argv[1];
function check(bool $test, string $message): void { if (!$test) { throw new LogicException($message); } }
$domain = '00000000-0000-0000-0000-000000000001';
$id = '00000000-0000-0000-0000-000000000002';
$parent = '00000000-0000-0000-0000-000000000003';
$route = '00000000-0000-0000-0000-000000000004';
$mode = 'normal';
$read = function(string $sql, array $params) use (&$mode, $domain, $id, $parent, $route): array {
    check($params['domain'] === $domain, 'Every query must carry tenant scope');
    if (str_contains($sql, 'FROM v_domains')) { return ['domain_name' => $mode === 'injection' ? "alpha.example\nreloadxml" : 'alpha.example']; }
    if (str_contains($sql, 'FROM v_ivr_menu_options')) { return ['ivr_menu_uuid' => $id]; }
    if (str_contains($sql, 'FROM v_ivr_menus')) {
        if ($mode === 'foreign-parent' && $params['id'] === $parent) { return []; }
        return ['dialplan_uuid' => $route, 'ivr_menu_context' => $mode === 'shared' ? 'public' : 'alpha.example',
                'ivr_menu_parent_uuid' => $mode === 'cycle' ? $id : ($params['id'] === $id ? $parent : null)];
    }
    if (str_contains($sql, 'FROM v_dialplans')) { return ['dialplan_context' => 'alpha.example', 'dialplan_xml' => $mode === 'missing-xml' ? '' : '<extension/>']; }
    if (str_contains($sql, 'FROM v_ring_group_destinations')) { return ['ring_group_uuid' => $id]; }
    if (str_contains($sql, 'FROM v_ring_groups')) { return ['dialplan_uuid' => $route, 'ring_group_context' => 'alpha.example']; }
    throw new LogicException('Unexpected query');
};
$worker = new NativeActivation($read);
$request = ['object' => 'ivr_option', 'domain_uuid' => $domain, 'object_uuid' => $id];
$effects = [];
$delete = function(string $key) use (&$effects): bool { $effects[] = $key; return true; };
$reload = function() use (&$effects): bool { $effects[] = 'reloadxml'; return true; };
$result = $worker->activate($request, ['alpha.example'], fn() => true, $delete, $reload);
check($effects === ['dialplan:alpha.example', 'configuration:ivr.conf:'.$id, 'configuration:ivr.conf:'.$parent], 'IVR ancestor cache ordering');
check($result['state'] === 'runtime_refresh_completed' && !$result['call_acceptance_verified'], 'No unsupported call success claim');
foreach (['cycle', 'foreign-parent', 'injection', 'shared', 'missing-xml'] as $mode) {
    $effects = [];
    try { $worker->activate($request, ['alpha.example'], fn() => true, $delete, $reload); throw new LogicException('Unsafe activation accepted'); }
    catch (RuntimeException $error) { check(!$effects, 'Rejected activation must have no effects'); }
}
$mode = 'normal';
foreach ([array_merge($request, ['object' => 'gateway']), array_merge($request, ['object_uuid' => '*']), array_merge($request, ['command' => 'reloadxml'])] as $invalid) {
    try { $worker->plan($invalid, ['alpha.example']); throw new LogicException('Invalid activation accepted'); }
    catch (InvalidArgumentException $error) { }
}
$effects = [];
try { $worker->activate($request, ['other.example'], fn() => true, $delete, $reload); throw new LogicException('Foreign scope accepted'); }
catch (RuntimeException $error) { check(!$effects, 'Scope rejection must have no effects'); }
try { $worker->activate($request, ['alpha.example'], fn() => false, $delete, $reload); throw new LogicException('Unavailable socket accepted'); }
catch (RuntimeException $error) { check(!$effects, 'Unavailable socket must have no effects'); }
$request['object'] = 'ring_group_destination';
$worker->activate($request, ['alpha.example'], fn() => true, $delete, $reload);
check($effects === ['dialplan:alpha.example', 'reloadxml'], 'Ring-group refresh sequence');
try { $worker->activate($request, ['alpha.example'], fn() => true, fn($key) => false, $reload); throw new LogicException('Unverified cache deletion accepted'); }
catch (RuntimeException $error) { }
echo "PASS native activation scope, parents, cycles, missing routes, injection, event availability and ordering\n";
