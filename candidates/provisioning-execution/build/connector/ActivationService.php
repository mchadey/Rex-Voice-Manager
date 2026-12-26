<?php
declare(strict_types=1);
require_once __DIR__ . '/NativeActivation.php';

/** Persistent single-attempt wrapper. Call only from the forced-command host
 * entry point; scope and storage paths must never come from request input. */
final class ActivationService {
    public function __construct(private string $directory, private Closure $activate) {}

    private function save(string $path, array $record): void {
        $temporary = $path . '.' . bin2hex(random_bytes(12));
        $file = fopen($temporary, 'x');
        if ($file === false) { throw new RuntimeException('Cannot persist activation'); }
        try {
            chmod($temporary, 0600);
            $json = json_encode($record, JSON_THROW_ON_ERROR);
            if (fwrite($file, $json) !== strlen($json) || !fflush($file) || !fsync($file)) {
                throw new RuntimeException('Cannot persist activation');
            }
        } finally { fclose($file); }
        if (!rename($temporary, $path)) { throw new RuntimeException('Cannot commit activation record'); }
    }

    public function run(array $request, array $scope): array {
        if (array_diff(array_keys($request), ['request_id','object','domain_uuid','object_uuid'])) {
            throw new InvalidArgumentException('Unsupported activation fields');
        }
        foreach (['request_id','domain_uuid','object_uuid'] as $key) {
            if (!is_string($request[$key] ?? null) || !preg_match('/\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\z/i', $request[$key])) {
                throw new InvalidArgumentException('Invalid activation identifier');
            }
            $request[$key] = strtolower($request[$key]);
        }
        if (!in_array($request['object'] ?? '', ['ivr_option','ring_group_destination'], true)) {
            throw new InvalidArgumentException('Unsupported activation object');
        }
        $payload = ['object'=>$request['object'], 'domain_uuid'=>$request['domain_uuid'], 'object_uuid'=>$request['object_uuid']];
        $fingerprint = hash('sha256', json_encode($payload, JSON_THROW_ON_ERROR));
        $lock = fopen($this->directory . '/tenant-' . $request['domain_uuid'] . '.lock', 'c');
        if ($lock === false) { throw new RuntimeException('Activation journal unavailable'); }
        try {
            if (!flock($lock, LOCK_EX | LOCK_NB)) { throw new RuntimeException('Another tenant activation is in progress'); }
            $path = $this->directory . '/' . $request['request_id'] . '.json';
            if (is_file($path)) {
                $record = json_decode(file_get_contents($path), true, 32, JSON_THROW_ON_ERROR);
                if (($record['fingerprint'] ?? null) !== $fingerprint) {
                    throw new RuntimeException('Activation identifier already belongs to another payload');
                }
                // A previous process may have stopped after dispatch. Never replay.
                if (($record['state'] ?? null) === 'running') {
                    $record['state'] = 'outcome_unknown';
                    $this->save($path, $record);
                }
                return $record;
            }
            $record = ['request_id'=>$request['request_id'], 'fingerprint'=>$fingerprint,
                       'state'=>'running', 'started_at'=>gmdate('c')];
            $this->save($path, $record);
            try {
                $result = ($this->activate)($payload, $scope);
                if (($result['state'] ?? null) !== 'runtime_refresh_completed') {
                    throw new RuntimeException('Unverified runtime result');
                }
                $record['state'] = 'runtime_refresh_completed';
                $record['result'] = $result;
            } catch (Throwable $error) {
                $record['state'] = 'outcome_unknown';
                $record['result'] = ['message'=>'Inspect the PBX outcome before another activation.'];
            }
            $record['finished_at'] = gmdate('c');
            $this->save($path, $record);
            return $record;
        } finally { flock($lock, LOCK_UN); fclose($lock); }
    }
}
