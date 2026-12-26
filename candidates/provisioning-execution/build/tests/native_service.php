<?php
declare(strict_types=1);
require $argv[1];
function check(bool $condition, string $message): void { if (!$condition) { throw new LogicException($message); } }
$directory = sys_get_temp_dir() . '/rvm-journal-test-' . bin2hex(random_bytes(8));
mkdir($directory, 0700);
$count = 0;
$callback = function(array $payload, array $scope) use (&$count): array {
    $count++;
    return ['state'=>'runtime_refresh_completed', 'call_acceptance_verified'=>false];
};
$service = new ActivationService($directory, $callback);
$request = ['request_id'=>'00000000-0000-0000-0000-000000000001',
            'domain_uuid'=>'00000000-0000-0000-0000-000000000002',
            'object_uuid'=>'00000000-0000-0000-0000-000000000003', 'object'=>'ivr_option'];
$first = $service->run($request, ['alpha.example']);
check($first['state'] === 'runtime_refresh_completed', 'Expected refresh');
check($service->run($request, ['alpha.example']) === $first && $count === 1, 'Retry must use persisted outcome');
$changed = $request; $changed['object'] = 'ring_group_destination';
try { $service->run($changed, ['alpha.example']); throw new LogicException('Reused identifier accepted'); }
catch (RuntimeException $error) { check($count === 1, 'Conflict must not dispatch'); }
$path = $directory . '/' . $request['request_id'] . '.json';
$first['state'] = 'running'; unset($first['result']); file_put_contents($path, json_encode($first));
check($service->run($request, ['alpha.example'])['state'] === 'outcome_unknown' && $count === 1, 'Interrupted attempt must not replay');
$request['request_id'] = '00000000-0000-0000-0000-000000000004';
$service = new ActivationService($directory, function() use (&$count): array { $count++; throw new RuntimeException('private-exception-data'); });
$failed = $service->run($request, ['alpha.example']);
check($failed['state'] === 'outcome_unknown' && !str_contains(json_encode($failed), 'private-exception-data'), 'Error must be sanitized');
check($service->run($request, ['alpha.example']) === $failed && $count === 2, 'Failed attempt must not replay');
$request['request_id'] = '../escape';
try { $service->run($request, ['alpha.example']); throw new LogicException('Invalid path accepted'); }
catch (InvalidArgumentException $error) { }
foreach (glob($directory . '/*') as $file) { unlink($file); } rmdir($directory);
echo "PASS activation journal replay, payload conflict, interrupted worker, failure sanitization and path validation\n";
