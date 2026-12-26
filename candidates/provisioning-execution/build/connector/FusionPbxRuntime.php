<?php
declare(strict_types=1);
require_once __DIR__ . '/NativeActivation.php';

/** Host binding for the inspected FusionPBX APIs. Not a public endpoint.
 * The authenticated host service must own scope configuration, hold its
 * per-tenant execution lock, and journal activation before invoking this code.
 */
final class FusionPbxRuntime {
    private object $database;
    private object $settings;
    public function __construct(object $database, object $settings) {
        $this->database = $database;
        $this->settings = $settings;
    }
    public function activate(array $request, array $allowedDomains): array {
        // Native memcache delete does not expose an acknowledgment. Do not
        // turn that into a success response without a verified backend adapter.
        if ($this->settings->get('cache', 'method', 'file') !== 'file') {
            throw new RuntimeException('Only verified file-cache activation is supported');
        }
        $location = $this->settings->get('cache', 'location', '/var/cache/fusionpbx');
        if (!is_string($location) || !is_dir($location) || !is_readable($location) || !is_writable($location)) {
            throw new RuntimeException('Native cache directory is not accessible');
        }
        $nativeCache = new cache($this->settings);
        $worker = new NativeActivation(fn(string $sql, array $parameters) =>
            $this->database->select($sql, $parameters, 'row'));
        return $worker->activate($request, $allowedDomains,
            static function(): bool {
                $socket = event_socket::create();
                return is_object($socket) && $socket->is_connected() === true;
            },
            static function(string $key) use ($nativeCache): bool {
                if ($nativeCache->delete($key) === false) { return false; }
                clearstatcache();
                return $nativeCache->get($key) === null;
            },
            static function(): bool {
                $response = event_socket::api('reloadxml');
                return is_string($response) && str_starts_with(trim($response), '+OK');
            });
    }
}
