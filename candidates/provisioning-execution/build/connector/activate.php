<?php
declare(strict_types=1);
// Install root-owned outside the web root. Invoked ONLY by an SSH forced
// command as www-data; no URL, shell argument, SQL or PHP path is caller-set.
require_once __DIR__ . '/ActivationService.php';
require_once __DIR__ . '/FusionPbxRuntime.php';
$responded = false;
ob_start(static fn(string $output): string => '');
register_shutdown_function(static function() use (&$responded): void {
    if (!$responded) { fwrite(STDOUT, "{\"state\":\"outcome_unknown\",\"message\":\"Native service interrupted; inspect before retrying.\"}\n"); }
});
try {
    if (PHP_SAPI !== 'cli' || $argc !== 1) { throw new RuntimeException('Unsupported invocation'); }
    $configPath = '/etc/rvm-connector/native.json';
    if (is_link($configPath) || fileowner($configPath) !== 0 || (fileperms($configPath) & 0022)) {
        throw new RuntimeException('Untrusted host configuration');
    }
    $config = json_decode(file_get_contents($configPath), true, 32, JSON_THROW_ON_ERROR);
    if (($config['enabled'] ?? false) !== true || !is_array($config['tenant_domains'] ?? null)) {
        throw new RuntimeException('Native activation is not enabled');
    }
    $input = stream_get_contents(STDIN, 4097);
    if ($input === false || strlen($input) > 4096) { throw new InvalidArgumentException('Activation request too large'); }
    $request = json_decode($input, true, 16, JSON_THROW_ON_ERROR);
    if (!is_array($request)) { throw new InvalidArgumentException('Invalid activation request'); }
    $service = new ActivationService('/var/lib/rvm-connector/activations', static function(array $payload, array $scope): array {
        // Bootstrap only after the durable single-attempt claim is recorded.
        global $domain_uuid, $database, $settings;
        $domain_uuid = $payload['domain_uuid'];
        $_SESSION = ['domain_uuid'=>$domain_uuid];
        $_SERVER['HTTP_HOST'] = 'localhost';
        $_SERVER['SCRIPT_NAME'] = 'rvm-native-activation';
        require '/var/www/fusionpbx/resources/require.php';
        ini_set('display_errors', '0');
        $runtime = new FusionPbxRuntime($database, $settings);
        return $runtime->activate($payload, $scope);
    });
    $result = $service->run($request, $config['tenant_domains']);
    fwrite(STDOUT, json_encode($result, JSON_THROW_ON_ERROR) . "\n");
    $responded = true;
} catch (Throwable $error) {
    fwrite(STDOUT, "{\"state\":\"outcome_unknown\",\"message\":\"Native activation unavailable; inspect before retrying.\"}\n");
    $responded = true;
    exit(1);
}
