<?php
declare(strict_types=1);
// Deliberately synthetic classes: never bootstrap FusionPBX from this test.
require $argv[1];
function check(bool $condition, string $message): void { if (!$condition) { throw new LogicException($message); } }
class cache {
    public static array $keys = [];
    public static bool $retained = false;
    public function __construct(object $settings) {}
    public function delete(string $key): mixed { self::$keys[] = $key; return null; }
    public function get(string $key): mixed { return self::$retained ? 'still cached' : null; }
}
class event_socket {
    public static array $commands = [];
    public static bool $connected = true;
    public static string $response = '+OK Reloading XML';
    public static function create(): object { return new self(); }
    public function is_connected(): bool { return self::$connected; }
    public static function api(string $command): string { self::$commands[] = $command; return self::$response; }
}
$settings = new class {
    public string $method = 'file';
    public function get(string $category, string $name, mixed $default): mixed {
        return $name === 'method' ? $this->method : sys_get_temp_dir();
    }
};
$domain = '00000000-0000-0000-0000-000000000001';
$id = '00000000-0000-0000-0000-000000000002';
$database = new class {
    public function select(string $sql, array $parameters, string $mode): array {
        check($mode === 'row', 'Expected native row reader');
        check(isset($parameters['domain']), 'Expected tenant scope');
        if (str_contains($sql, 'FROM v_domains')) { return ['domain_name' => 'alpha.example']; }
        if (str_contains($sql, 'FROM v_ring_group_destinations')) { return ['ring_group_uuid' => '00000000-0000-0000-0000-000000000002']; }
        if (str_contains($sql, 'FROM v_ring_groups')) { return ['dialplan_uuid' => '00000000-0000-0000-0000-000000000003', 'ring_group_context' => 'alpha.example']; }
        if (str_contains($sql, 'FROM v_dialplans')) { return ['dialplan_context' => 'alpha.example', 'dialplan_xml' => '<extension/>']; }
        throw new LogicException('Unexpected query');
    }
};
$runtime = new FusionPbxRuntime($database, $settings);
$request = ['object' => 'ring_group_destination', 'domain_uuid' => $domain, 'object_uuid' => $id];
$result = $runtime->activate($request, ['alpha.example']);
check($result['state'] === 'runtime_refresh_completed', 'Expected acknowledged runtime refresh');
check(cache::$keys === ['dialplan:alpha.example'], 'Expected only scoped native cache deletion');
check(event_socket::$commands === ['reloadxml'], 'Expected only fixed XML reload command');
foreach (['memcache', 'offline', 'retained', 'reload-error'] as $failure) {
    cache::$keys = []; event_socket::$commands = [];
    $settings->method = $failure === 'memcache' ? 'memcache' : 'file';
    event_socket::$connected = $failure !== 'offline';
    cache::$retained = $failure === 'retained';
    event_socket::$response = $failure === 'reload-error' ? '-ERR failed' : '+OK';
    try { $runtime->activate($request, ['alpha.example']); throw new LogicException('Unverified activation accepted'); }
    catch (RuntimeException $error) {
        if (in_array($failure, ['memcache','offline'], true)) { check(!cache::$keys, 'Preflight failure must have no effects'); }
        if ($failure === 'retained') { check(!event_socket::$commands, 'Retained cache must block reload'); }
    }
}
echo "PASS native host binding, fixed command, file-cache readback and failure handling\n";
